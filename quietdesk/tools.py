"""The desk's tools.

Three kinds, deliberately separated:

* read      — inbox, ledger, past decisions, impact arithmetic. No side effects.
* prepare   — write a draft or an action card inside the desk.
* sideeffect— send a message out. Gated by human approval (see agent.py).

Every read is remembered, so the runner can later check that each quoted line in a
decision really came from a source the agent opened.
"""

from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import BaseTool, tool

from .models import DecisionRecord
from .store import DeskStore


class ReadMemory:
    """What the agent actually opened during this run."""

    def __init__(self) -> None:
        self.sources: dict[str, str] = {}

    def add(self, source: str, text: str) -> None:
        self.sources[source] = text

    def contains(self, quote: str) -> tuple[bool, str | None]:
        needle = _squash(quote)
        if len(needle) < 4:
            return False, None
        for source, text in self.sources.items():
            if needle in _squash(text):
                return True, source
        return False, None


class DeskTools:
    """Builds the tool set bound to one store instance."""

    def __init__(self, store: DeskStore) -> None:
        self.store = store
        self.memory = ReadMemory()

    # ---------- read ----------

    def list_events(self) -> str:
        payload = [
            {"id": event.id, "subject": event.subject, "received_at": event.received_at, "source": event.source}
            for event in self.store.events()
        ]
        return json.dumps(payload, ensure_ascii=False)

    def read_event(self, event_id: str) -> str:
        event = self.store.event(event_id)
        self.memory.add(f"inbox/{event.filename}", event.subject + "\n" + event.body)
        return f"[{event.id}] {event.subject}\n\n{event.body}"

    def read_ledger(self) -> str:
        ledger = self.store.ledger()
        text = json.dumps(ledger.model_dump(), ensure_ascii=False, indent=2)
        self.memory.add("ledger.json", text)
        return text

    def read_decision_log(self, service: str = "") -> str:
        records: list[DecisionRecord]
        if service:
            records = self.store.decisions_for(service)
        else:
            records = self.store.decisions()
        payload = [
            {
                "event_id": record.event_id,
                "service": record.service,
                "kind": record.kind,
                "reason": record.reason,
                "at": record.started_at,
            }
            for record in records
        ]
        text = json.dumps(payload, ensure_ascii=False)
        self.memory.add("decisions/*.json", json.dumps(payload, ensure_ascii=False))
        return text

    def compute_impact(self, service: str, new_monthly_krw: int) -> str:
        ledger = self.store.ledger()
        entry = ledger.find(service)
        current = entry.monthly_krw if entry else 0
        delta = int(new_monthly_krw) - current
        result = {
            "service": entry.service if entry else service,
            "found_in_ledger": entry is not None,
            "current_monthly_krw": current,
            "new_monthly_krw": int(new_monthly_krw),
            "delta_monthly_krw": delta,
            "delta_annual_krw": delta * 12,
            "shared_with": entry.shared_with if entry else None,
            "ledger_monthly_total_krw": ledger.monthly_total(),
            "budget_after_krw": ledger.monthly_total() + delta,
        }
        text = json.dumps(result, ensure_ascii=False, indent=2)
        self.memory.add("ledger.json", text)
        return text

    # ---------- prepare ----------

    def save_draft(self, name: str, body: str) -> str:
        path = self.store.save_draft(name, body)
        return f"draft saved: {path.name} ({len(body)} chars)"

    # ---------- side effect (approval required) ----------

    def send_mail(self, to: str, subject: str, body: str) -> str:
        path = self.store.queue_outbox(to, subject, body)
        return f"queued for delivery: {path.name}"

    # ---------- tool objects ----------

    # ---------- auditor ----------

    def verify_quotes(self, event_id: str, quotes: str) -> str:
        """Check quoted lines against the original notice, character by character."""
        try:
            event = self.store.event(event_id)
        except KeyError:
            return json.dumps({"ok": False, "problems": [f"unknown event {event_id}"]}, ensure_ascii=False)
        haystack = _squash(event.subject + "\n" + event.body + "\n" + json.dumps(self.store.ledger().model_dump(), ensure_ascii=False))
        try:
            items = json.loads(quotes)
            if isinstance(items, str):
                items = [items]
        except json.JSONDecodeError:
            items = [line for line in quotes.splitlines() if line.strip()]
        problems = []
        for item in items:
            text = str(item)
            if len(_squash(text)) < 4 or _squash(text) not in haystack:
                problems.append(f"원문에 없음: {text[:80]}")
        return json.dumps({"ok": not problems, "checked": len(items), "problems": problems}, ensure_ascii=False)

    def build(self) -> list[BaseTool]:
        store = self.store

        @tool
        def list_events() -> str:
            """받은편지함에 들어온 이벤트 목록(아이디·제목·도착시각)을 돌려준다."""
            return self.list_events()

        @tool
        def read_event(event_id: str) -> str:
            """이벤트 원문을 처음부터 끝까지 읽는다. 금액·날짜·조건은 원문에서 확인한다."""
            return self.read_event(event_id)

        @tool
        def read_ledger() -> str:
            """현재 반복 결제 원장(서비스별 월 금액, 공유 여부)을 읽는다."""
            return self.read_ledger()

        @tool
        def read_decision_log(service: str = "") -> str:
            """과거 판단 기록을 읽는다. 같은 건을 두 번 처리하지 않기 위해 반드시 확인한다."""
            return self.read_decision_log(service)

        @tool
        def compute_impact(service: str, new_monthly_krw: int) -> str:
            """원장과 새 금액을 비교해 월·연 차액과 예산 영향을 계산한다."""
            return self.compute_impact(service, new_monthly_krw)

        @tool
        def save_draft(name: str, body: str) -> str:
            """사용자가 바로 보낼 수 있는 메일 초안을 초안함에 저장한다."""
            return self.save_draft(name, body)

        @tool
        def send_mail(to: str, subject: str, body: str) -> str:
            """외부로 메일을 발송한다. 사용자 승인 없이는 실행되지 않는다."""
            return self.send_mail(to, subject, body)

        return [list_events, read_event, read_ledger, read_decision_log, compute_impact, save_draft, send_mail]

    def build_auditor(self) -> list[BaseTool]:
        @tool
        def read_event(event_id: str) -> str:
            """감사할 이벤트 원문을 읽는다."""
            return self.read_event(event_id)

        @tool
        def verify_quotes(event_id: str, quotes: str) -> str:
            """인용문들이 원문에 글자 그대로 있는지 검사한다. quotes는 JSON 배열 문자열."""
            return self.verify_quotes(event_id, quotes)

        return [read_event, verify_quotes]


def _squash(text: str) -> str:
    return "".join(text.split()).replace("·", "").lower()
