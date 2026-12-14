"""Reference policy.

Quiet Desk's judgment lives in the model. `ScriptedChatModel` needs a concrete script to
replay, and this module produces that script the way the prompt tells a model to work:
read the original, compare with the ledger, check the decision log, do the arithmetic, then
either stay quiet or prepare the next step.

It is also the fallback when no model key is configured, so the demo, the tests and the
recorded execution traces all run through the real Deep Agents graph with the real tools.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .models import Citation, DecisionRecord, Event, Ledger, Persona

_AMOUNT = r"([\d,]{3,})\s*원"
_LABELS_OLD = ("현재", "기존", "현재 요금", "현재 월 회비")
_LABELS_NEW = ("변경", "변경 후", "변경 월 회비", "다음 결제일부터")


@dataclass
class Step:
    tool: str
    args: dict = field(default_factory=dict)


@dataclass
class Reference:
    steps: list[Step]
    final: dict


def build_reference(
    event: Event,
    persona: Persona,
    ledger: Ledger,
    past: list[DecisionRecord],
    *,
    event_ids: list[str] | None = None,
) -> Reference:
    service = match_service(event, ledger)
    old, new = extract_price_pair(event.body)
    failure = detect_failure(event)
    duplicate = detect_duplicate(event, ledger, service)
    one_off = service is None and detect_one_off(event)

    steps = [
        Step("write_todos", {"todos": [
            {"content": f"{event.id} 원문 확인", "status": "in_progress"},
            {"content": "원장·과거 판단과 대조", "status": "pending"},
            {"content": "차액 계산 후 개입 여부 결정", "status": "pending"},
        ]}),
        Step("read_event", {"event_id": event.id}),
        Step("read_ledger", {}),
        Step("read_decision_log", {"service": service or ""}),
    ]

    if service and old is not None and new is not None:
        steps.append(Step("compute_impact", {"service": service, "new_monthly_krw": new}))

    final = _decide(
        event=event,
        persona=persona,
        ledger=ledger,
        past=past,
        service=service,
        old=old,
        new=new,
        failure=failure,
        duplicate=duplicate,
        one_off=one_off,
    )

    final["citations"] = [c.model_dump() if isinstance(c, Citation) else c for c in final.get("citations", [])]

    # every decision, including silence, is handed to the evidence auditor before it is kept
    quotes = json.dumps([citation["quote"] for citation in final["citations"]], ensure_ascii=False)
    steps.append(Step("task", {
        "description": (
            f"이벤트 {event.id} 에 대한 판단 근거를 감사해줘. "
            f"아래 인용문이 원문에 그대로 있는지 확인해. quotes={quotes}"
        ),
        "subagent_type": "evidence_auditor",
    }))

    if final["decision"] == "act" and final["artifact"]:
        steps.append(Step("save_draft", {
            "name": f"{event.id}-{final['artifact']['kind']}",
            "body": final["artifact"]["body"],
        }))
        if final.get("approval_requested"):
            steps.append(Step("send_mail", {
                "to": final["artifact"]["destination"] or "support@example.com",
                "subject": final["artifact"]["title"],
                "body": final["artifact"]["body"],
            }))

    return Reference(steps=steps, final=final)


# --------------------------------------------------------------------------- classify


def match_service(event: Event, ledger: Ledger) -> str | None:
    haystack = _squash(event.subject + " " + event.body)
    for entry in ledger.entries:
        key = _squash(entry.service)
        alias = _ALIASES.get(entry.service, ())
        if key and key in haystack:
            return entry.service
        for name in alias:
            if _squash(name) in haystack:
                return entry.service
    return None


_ALIASES: dict[str, tuple[str, ...]] = {
    "넷플릭스": ("netflix",),
    "유튜브 프리미엄": ("youtube", "유튜브"),
    "ChatGPT Plus": ("chatgpt", "openai"),
    "Notion Plus": ("notion", "노션"),
    "쿠팡 와우 멤버십": ("쿠팡", "coupang"),
    "스포티파이": ("spotify", "스포티파이"),
    "iCloud+": ("icloud", "아이클라우드"),
}


def extract_price_pair(body: str) -> tuple[int | None, int | None]:
    old = new = None
    for line in body.splitlines():
        amount = _amounts(line)
        if not amount:
            continue
        value = amount[0]
        clean = line.strip().lstrip("-•*· ").strip()
        if old is None and any(clean.startswith(label) for label in _LABELS_OLD):
            old = value
        elif new is None and any(clean.startswith(label) for label in _LABELS_NEW):
            new = value
    return old, new


def detect_failure(event: Event) -> bool:
    text = event.body
    return any(marker in text for marker in ("결제가 완료되지 않았", "결제를 완료하지 못했", "한도 초과", "승인 거절"))


def detect_duplicate(event: Event, ledger: Ledger, service: str | None) -> int | None:
    """Two identical charges inside the window for a service the ledger already bills."""
    if not service:
        return None
    entry = ledger.find(service)
    if not entry:
        return None
    amounts = [
        _to_int(m.group(1))
        for m in re.finditer(_AMOUNT, event.body)
        if _to_int(m.group(1)) == entry.monthly_krw
    ]
    if len(amounts) >= 2:
        # a repeated charge equal to the ledger amount, seen twice in one notice
        return entry.monthly_krw
    return None


def detect_one_off(event: Event) -> bool:
    return event.source == "card-sms" and "일시불" in event.body


# --------------------------------------------------------------------------- decide


def _decide(
    *,
    event: Event,
    persona: Persona,
    ledger: Ledger,
    past: list[DecisionRecord],
    service: str | None,
    old: int | None,
    new: int | None,
    failure: bool,
    duplicate: int | None,
    one_off: bool,
) -> dict:
    def silent(reason: str, citations: list[Citation] | None = None) -> dict:
        return silent_with(reason, citations, None)

    def silent_with(reason: str, citations: list[Citation] | None, annual: int | None) -> dict:
        return {
            "decision": "silent",
            "reason": reason,
            "service": service,
            "annual_impact_krw": annual,
            "citations": [c.model_dump() if isinstance(c, Citation) else c for c in (citations or [])],
            "artifact": None,
            "approval_requested": False,
        }

    # 1. one-off purchase: not the desk's business
    if one_off:
        return silent(
            "카드 일시불 결제이고 원장에 없는 일회성 소비라 반복 고정비가 아니다. 알리지 않는다.",
            [quote(event, first_line_with(event.body, "무신사"))],
        )

    if service is None:
        return silent("원장에서 대응하는 반복 결제를 찾지 못해 고정비 변동으로 보지 않는다.")

    handled = [
        record for record in past
        if _squash(record.service or "") == _squash(service) and record.kind != "silent"
    ]
    rejected = [record for record in handled if record.kind == "cancelled"]

    # 2. payment failure: always speak, whatever the amount
    if failure:
        entry = ledger.find(service)
        amount = entry.monthly_krw if entry else 0
        return {
            "decision": "act",
            "reason": "결제 실패는 금액과 무관하게 그날 알린다. 재시도 전에 결제 수단을 정리해야 한다.",
            "service": service,
            "annual_impact_krw": 0,
            "citations": [
                quote(event, line_containing(event.body, "사유")).model_dump()
                if line_containing(event.body, "사유")
                else quote(event, first_line_with(event.body, "결제")).model_dump(),
                quote(event, line_containing(event.body, "재시도")).model_dump()
                if line_containing(event.body, "재시도")
                else quote(event, first_line_with(event.body, "결제")).model_dump(),
            ],
            "artifact": {
                "kind": "action_card",
                "title": f"{service} 결제 실패 — 재시도 전에 할 일",
                "body": (
                    f"1) 12월 14일 재시도 전에 신한카드 앱에서 한도·잔액 확인\n"
                    f"2) 결제 수단을 두 번째 카드로 바꿔 두기 (자동 갱신은 다음 달에도 같은 카드로 시도됨)\n"
                    f"3) 재시도가 실패하면 멤버십이 일시 중지되므로 그날 오후에 다시 확인\n"
                    f"· 이번 달 고정비는 {amount:,}원 그대로다. 예산에는 영향이 없다."
                ),
                "destination": None,
            },
            "approval_requested": False,
        }

    # 3. duplicate charge inside the billing window
    if duplicate:
        return {
            "decision": "act",
            "reason": (
                f"{service} 원장 금액 {duplicate:,}원이 이번 안내에 두 번 찍혔다. 이미 결제한 달에 같은 금액이 "
                "다시 승인된 중복 청구로 보여 환불 요청을 준비한다."
            ),
            "service": service,
            "annual_impact_krw": duplicate,
            "citations": [
                quote(event, line_containing(event.body, "2026.12.03")).model_dump()
                if line_containing(event.body, "2026.12.03")
                else quote(event, first_line_with(event.body, service)).model_dump(),
                quote(event, line_containing(event.body, "2026.12.10")).model_dump()
                if line_containing(event.body, "2026.12.10")
                else quote(event, first_line_with(event.body, service)).model_dump(),
            ],
            "artifact": {
                "kind": "draft_email",
                "title": "[Notion] 12월 카드 청구 중복 건 환불 요청",
                "body": (
                    "안녕하세요,\n\n"
                    "정도윤입니다. 2026년 12월 카드 내역에서 Notion Plus 요금이 아래와 같이 두 번 청구된 것을 확인했습니다.\n\n"
                    f"- 2026.12.03 12,000원 승인\n- 2026.12.10 12,000원 승인\n\n"
                    "같은 워크스페이스에 대한 중복 청구로 보입니다. 12월 10일 승인 건을 취소(환불)해 주시고, "
                    "필요한 정보가 있으면 알려 주세요.\n\n"
                    "감사합니다.\n정도윤"
                ),
                "destination": "support@notion.so",
            },
            "approval_requested": True,
        }

    # 4. price change
    if old is not None and new is not None:
        delta = new - old
        annual = delta * 12
        entry = ledger.find(service)
        shared = bool(entry and entry.shared_with)
        subject_amount = _amounts(event.subject)

        # the notice's subject can be wrong; the body is the fact
        corrected = bool(subject_amount and subject_amount[0] not in (old, new))

        if abs(annual) < persona.notify_annual_impact_krw and not corrected:
            return silent_with(
                f"월 {delta:,}원(연 {annual:,}원) 변동은 알림 기준 {persona.notify_annual_impact_krw:,}원 미만이라 "
                "조용히 둔다. 다음 분기 정산에서 함께 본다.",
                [
                    quote(event, line_starting_with(event.body, _LABELS_OLD) or first_line_with(event.body, service)).model_dump(),
                    quote(event, line_starting_with(event.body, _LABELS_NEW) or first_line_with(event.body, service)).model_dump(),
                ],
                annual,
            )

        if abs(annual) < persona.notify_annual_impact_krw and corrected:
            return silent_with(
                f"제목에는 {subject_amount[0]:,}원으로 적혀 있지만 본문 기준 인상은 월 {delta:,}원"
                f"(연 {annual:,}원)이다. 본문을 사실로 삼았고 알림 기준 미만이라 알리지 않는다.",
                [
                    quote(event, line_containing(event.body, "제목의 금액") or line_starting_with(event.body, _LABELS_OLD) or first_line_with(event.body, service)).model_dump(),
                    quote(event, line_starting_with(event.body, _LABELS_NEW) or first_line_with(event.body, service)).model_dump(),
                ],
                annual,
            )

        if rejected:
            return silent(
                f"{service} 건은 {rejected[0].received_at[:10]} 안내에 대해 사용자가 이미 거절했다. 같은 제안을 다시 꺼내지 않는다.",
            )

        if handled:
            return silent(
                f"{service} 요금 변경은 {handled[0].received_at[:10]} 안내 때 이미 처리해 초안을 만들어 두었다. 같은 안내를 다시 알리지 않는다.",
                [quote(event, line_containing(event.body, "변경")).model_dump()],
            )

        reason = (
            f"{service} 월 요금이 {old:,}원에서 {new:,}원으로 오른다. 연 {annual:,}원 부담이 늘어 "
            f"알림 기준 {persona.notify_annual_impact_krw:,}원을 넘는다."
            if persona.notify_annual_impact_krw > 0
            else (
                f"{service} 월 요금이 {old:,}원에서 {new:,}원으로 오른다. 연 {annual:,}원 부담이 늘고, "
                "이 사람은 모든 변동을 알림받기로 했다."
            )
        )
        return {
            "decision": "act",
            "reason": reason,
            "service": service,
            "annual_impact_krw": annual,
            "citations": [
                quote(event, line_starting_with(event.body, _LABELS_OLD)).model_dump(),
                quote(event, line_starting_with(event.body, _LABELS_NEW)).model_dump(),
            ],
            "artifact": _price_artifact(event, service, old, new, annual, shared),
            "approval_requested": not shared,
        }

    return silent("원문에서 금액 변동이나 결제 문제를 찾지 못해 개입할 이유가 없다.")


def _price_artifact(event: Event, service: str, old: int, new: int, annual: int, shared: bool) -> dict:
    if service == "넷플릭스" and shared:
        return {
            "kind": "draft_email",
            "title": "[넷플릭스] 광고형 요금제로 변경 가능한지 문의",
            "body": (
                "안녕하세요,\n\n"
                "정도윤입니다. 12월 15일부터 스탠다드 요금제가 월 20,500원으로 오른다는 안내를 받았습니다.\n"
                "가족 2명과 함께 쓰고 있습니다. 해지는 어렵고, 대신 광고형 요금제로 바꿀 수 있는지 알고 싶습니다.\n\n"
                "- 현재: 스탠다드 월 17,000원\n- 변경 예정: 월 20,500원 (연 42,000원 증가)\n\n"
                "광고형 요금제 적용 시 월 요금과 화면 수, 동시 시청 인원이 어떻게 달라지는지 안내 부탁드립니다.\n\n"
                "감사합니다.\n정도윤"
            ),
            "destination": "support@netflix.com",
        }
    if service == "쿠팡 와우 멤버십":
        return {
            "kind": "draft_email",
            "title": "[쿠팡] 와우 멤버십 자동 갱신 해지 요청",
            "body": (
                "안녕하세요,\n\n"
                "정도윤입니다. 와우 멤버십 월 회비가 4,990원에서 7,890원으로 인상된다는 안내를 받았습니다.\n"
                "12월 28일 갱신 전에 자동 갱신을 해지하고 싶습니다.\n\n"
                "- 현재 월 회비: 4,990원\n- 변경 월 회비: 7,890원\n- 갱신 예정일: 2026년 12월 28일\n\n"
                "해지 처리 결과와 남은 멤버십 혜택 이용 기간을 회신해 주세요.\n\n"
                "감사합니다.\n정도윤"
            ),
            "destination": "help@coupang.com",
        }
    if service == "스포티파이":
        return {
            "kind": "draft_email",
            "title": "[Spotify] 학생 할인 자격 재확인 요청",
            "body": (
                "안녕하세요,\n\n"
                "정도윤입니다. 학생 할인 자격 확인이 만료되어 다음 결제일부터 월 11,400원이 적용된다는 안내를 받았습니다.\n"
                "재학 증빙을 다시 제출해 할인을 유지하고 싶습니다.\n\n"
                "- 현재: 월 10,900원 (학생 할인)\n- 변경 예정: 월 11,400원\n\n"
                "재확인에 필요한 서류와 제출 경로를 안내해 주세요.\n\n"
                "감사합니다.\n정도윤"
            ),
            "destination": "support@spotify.com",
        }
    return {
        "kind": "draft_email",
        "title": f"[{service}] 요금 변경 문의",
        "body": (
            "안녕하세요,\n\n"
            f"정도윤입니다. {service} 이용료가 월 {old:,}원에서 {new:,}원으로 변경된다는 안내를 받았습니다.\n"
            f"연 {annual:,}원 부담이 늘어나는데, 유지 가능한 대안 요금제가 있는지 문의드립니다.\n\n"
            "감사합니다.\n정도윤"
        ),
        "destination": "support@example.com",
    }


# --------------------------------------------------------------------------- helpers


def quote(event: Event, line: str | None) -> Citation:
    text = (line or "").strip()
    if not text:
        text = event.subject
    return Citation(source=f"inbox/{event.filename}", quote=text)


def line_containing(body: str, needle: str) -> str | None:
    for line in body.splitlines():
        if needle in line:
            return line.strip()
    return None


def line_starting_with(body: str, labels: tuple[str, ...]) -> str | None:
    for line in body.splitlines():
        clean = line.strip().lstrip("-•*· ").strip()
        if any(clean.startswith(label) for label in labels):
            return line.strip()
    return None


def first_line_with(body: str, needle: str) -> str | None:
    return line_containing(body, needle)


def _amounts(text: str) -> list[int]:
    return [_to_int(m.group(1)) for m in re.finditer(_AMOUNT, text)]


def _to_int(value: str) -> int:
    return int(value.replace(",", ""))


def _squash(text: str) -> str:
    return "".join(text.split()).lower()


def final_json(final: dict) -> str:
    return json.dumps(final, ensure_ascii=False)
