"""Run one inbox event through the desk and keep the record."""

from __future__ import annotations

import json
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langgraph.types import Command

from .agent import build_agent
from .models import (
    Artifact,
    Citation,
    DecisionRecord,
    DraftDecision,
    ModelStep,
    Persona,
    ToolCallRecord,
)
from .reference import Reference, build_reference, final_json
from .scripted import ScriptedChatModel
from .store import DeskStore
from .tools import DeskTools


def _now() -> str:
    return datetime.now(tz=timezone.utc).astimezone().isoformat(timespec="seconds")


class TraceCollector(BaseCallbackHandler):
    """Turns the run into the tool-call timeline that ends up in the record."""

    def __init__(self) -> None:
        self.tool_calls: list[ToolCallRecord] = []
        self.model_steps: list[ModelStep] = []
        self._open: dict[str, tuple[float, str, dict]] = {}
        self._model_open: dict[str, float] = {}

    # tools
    def on_tool_start(self, serialized: dict, input_str: str, *, run_id, parent_run_id=None, **kwargs: Any) -> None:
        name = (serialized or {}).get("name") or kwargs.get("name") or "tool"
        args = kwargs.get("inputs") or {}
        if not isinstance(args, dict):
            args = {}
        self._open[str(run_id)] = (time.time(), name, args)

    def on_tool_end(self, output: Any, *, run_id, parent_run_id=None, **kwargs: Any) -> None:
        key = str(run_id)
        started, name, args = self._open.pop(key, (time.time(), "tool", {}))
        content = getattr(output, "content", output)
        if not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False, default=str)
        self.tool_calls.append(
            ToolCallRecord(
                step=len(self.tool_calls) + 1,
                name=name,
                args=_trim(args),
                result=content if len(content) <= 1200 else content[:1200] + "…",
                started_at=datetime.fromtimestamp(started, tz=timezone.utc).astimezone().isoformat(timespec="seconds"),
                ms=int((time.time() - started) * 1000),
            )
        )

    def on_tool_error(self, error: BaseException, *, run_id, parent_run_id=None, **kwargs: Any) -> None:
        key = str(run_id)
        started, name, args = self._open.pop(key, (time.time(), "tool", {}))
        self.tool_calls.append(
            ToolCallRecord(
                step=len(self.tool_calls) + 1,
                name=name,
                args=_trim(args),
                result=f"error: {error}",
                started_at=datetime.fromtimestamp(started, tz=timezone.utc).astimezone().isoformat(timespec="seconds"),
                ms=int((time.time() - started) * 1000),
            )
        )

    # model
    def on_chat_model_start(self, serialized: dict, messages: Any, *, run_id, **kwargs: Any) -> None:
        self._model_open[str(run_id)] = time.time()

    def on_chat_model_end(self, response: Any, *, run_id, **kwargs: Any) -> None:
        self._model_open.pop(str(run_id), None)
        message = getattr(getattr(response, "generations", None), "__getitem__", None)
        text = ""
        calls: list[dict] = []
        try:
            generation = response.generations[0][0]
            msg = generation.message
            text = msg.content if isinstance(msg.content, str) else json.dumps(msg.content, ensure_ascii=False)
            calls = [{"name": call.get("name"), "args": _trim(call.get("args") or {})} for call in (msg.tool_calls or [])]
        except Exception:  # noqa: BLE001 - tracing must never break a run
            pass
        self.model_steps.append(ModelStep(step=len(self.model_steps) + 1, text=text[:800], tool_calls=calls))


def _trim(args: dict) -> dict:
    out = {}
    for key, value in (args or {}).items():
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
        out[key] = text if len(text) <= 400 else text[:400] + "…"
    return out


def _auditor_steps(event_id: str, quotes: list[str]) -> list[tuple[str, dict]]:
    return [
        ("read_event", {"event_id": event_id}),
        ("verify_quotes", {"event_id": event_id, "quotes": json.dumps(quotes, ensure_ascii=False)}),
    ]


def parse_decision(text: str) -> DraftDecision:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("no JSON object in final answer")
    return DraftDecision.model_validate(json.loads(text[start : end + 1]))


def run_event(
    store: DeskStore,
    event_id: str,
    *,
    persona: Persona | None = None,
    model_name: str | None = None,
    approve: bool | None = None,
    audit: bool = True,
    save: bool = True,
    thread_id: str | None = None,
) -> DecisionRecord:
    """Run one event. `approve=None` leaves a side effect waiting for the person."""

    persona = persona or store.persona()
    event = store.event(event_id)
    ledger = store.ledger()
    past = store.decisions()

    reference: Reference = build_reference(event, persona, ledger, past)
    started = _now()
    clock = time.time()

    scripted = model_name is None
    if scripted:
        model = ScriptedChatModel(
            steps=[(step.tool, step.args) for step in reference.steps],
            final_text=final_json(reference.final),
        )
        auditor_model = ScriptedChatModel(
            steps=_auditor_steps(event.id, [c["quote"] for c in reference.final["citations"]]) if audit else [],
            final_text=json.dumps({"ok": True, "problems": []}, ensure_ascii=False),
        )
        model_label = "reference-policy (deterministic replay inside Deep Agents)"
    else:
        try:
            from langchain.chat_models import init_chat_model

            model = init_chat_model(model_name)
            auditor_model = init_chat_model(model_name)
        except ImportError as error:
            raise RuntimeError(
                f"모델 공급자 패키지가 없습니다: {error}\n"
                "해당 공급자 패키지를 설치하세요. 예: pip install langchain-openai"
            ) from error
        model_label = model_name

    tools = DeskTools(store)
    agent = build_agent(model, persona, tools, auditor_model=auditor_model, hitl=True)

    tracer = TraceCollector()
    config = {
        "configurable": {"thread_id": thread_id or f"{event.id}-{uuid.uuid4().hex[:6]}"},
        "callbacks": [tracer],
        "recursion_limit": 60,
    }
    trigger = (
        f"받은편지함에 새 이벤트가 도착했다: {event.id}\n"
        "원문을 읽고, 원장·과거 판단과 대조한 뒤 규칙에 따라 판단해라. "
        "최종 답변은 계약된 JSON 하나만 출력한다."
    )

    notes: list[str] = []
    approval: dict[str, Any] | None = None
    result: dict[str, Any] = {}

    try:
        result = agent.invoke({"messages": [{"role": "user", "content": trigger}]}, config)
        interrupt = result.get("__interrupt__")
        if interrupt:
            request = _interrupt_payload(interrupt)
            approval = {"status": "pending", "gated": request.get("gated", []), "allowed": request.get("allowed", [])}
            notes.append("외부 발송이 승인 대기 상태로 멈췄다.")
            if approve is not None:
                decision_payload = {"decisions": [{"type": "approve" if approve else "reject",
                                                   **({} if approve else {"message": "이번엔 보내지 마세요."})}]}
                result = agent.invoke(Command(resume=decision_payload), config)
                approval = {
                    "status": "approved" if approve else "rejected",
                    "gated": request.get("gated", []),
                    "allowed": request.get("allowed", []),
                    "decided_at": _now(),
                    "outbox": approval.get("outbox"),
                }
                notes.append("사용자가 승인해 발송 어댑터로 넘겼다." if approve else "사용자가 거절해 보내지 않았다.")
    except Exception as error:  # noqa: BLE001
        record = DecisionRecord(
            event_id=event.id,
            event_subject=event.subject,
            received_at=event.received_at,
            kind="silent",
            reason=f"실행 실패: {error}",
            started_at=started,
            ms=int((time.time() - clock) * 1000),
            persona=persona.name,
            model=model_label,
            tool_calls=tracer.tool_calls,
            model_steps=tracer.model_steps,
            notes=notes + [f"error: {type(error).__name__}"],
        )
        if save:
            store.save_decision(record)
        return record

    final_text = _last_answer(result)
    try:
        parsed = parse_decision(final_text)
        if not scripted:
            notes.append("실시간 모델 판단")
    except Exception:  # noqa: BLE001 - one repair turn, then degrade honestly
        repair = agent.invoke(
            {"messages": [{"role": "user", "content": "계약한 JSON 객체 하나만 다시 출력해. 설명 문장 없이."}]},
            config,
        )
        result = repair
        parsed = parse_decision(_last_answer(result))
        notes.append("최종 답변을 JSON으로 다시 받았다.")

    # evidence check: every quote must exist in a source the run actually opened
    bad = []
    for citation in parsed.citations:
        ok, _source = tools.memory.contains(citation.quote)
        if not ok:
            bad.append(citation.quote[:60])
    if bad and audit:
        notes.append("인용 검증 실패: " + ", ".join(bad))
    elif parsed.citations:
        notes.append(f"인용 {len(parsed.citations)}건 원문 대조 통과")

    kind = "act" if parsed.decision == "act" else "silent"
    if approval and approval["status"] == "pending":
        kind = "await_approval"
    elif approval and approval["status"] == "rejected":
        kind = "cancelled"

    record = DecisionRecord(
        event_id=event.id,
        event_subject=event.subject,
        received_at=event.received_at,
        kind=kind,
        reason=parsed.reason,
        service=parsed.service,
        annual_impact_krw=parsed.annual_impact_krw,
        citations=[Citation(**c.model_dump()) for c in parsed.citations],
        artifact=parsed.artifact if isinstance(parsed.artifact, Artifact) else None,
        approval=approval,
        tool_calls=tracer.tool_calls,
        model_steps=tracer.model_steps,
        started_at=started,
        ms=int((time.time() - clock) * 1000),
        persona=persona.name,
        model=model_label,
        notes=notes,
    )
    if save:
        store.save_decision(record)
        for call in tracer.tool_calls:
            if call.name == "send_mail" and record.approval:
                path = store.root / "outbox"
                sent = sorted(path.glob("*.md")) if path.exists() else []
                if sent:
                    record.approval["outbox"] = sent[-1].name
                    store.save_decision(record)
    return record


def _interrupt_payload(interrupt: Any) -> dict:
    value = interrupt[0].value if isinstance(interrupt, (list, tuple)) else getattr(interrupt, "value", interrupt)
    if isinstance(value, dict):
        requests = value.get("action_requests") or []
        gates = []
        for request in requests:
            args = request.get("args") or {}
            gates.append({
                "tool": request.get("action") or request.get("name") or request.get("tool"),
                "to": args.get("to"),
                "subject": args.get("subject"),
            })
        return {"gated": gates, "allowed": ["approve", "edit", "reject"]}
    return {"gated": [{"tool": str(value)[:200]}], "allowed": ["approve", "reject"]}


def _last_answer(result: dict[str, Any]) -> str:
    for message in reversed(result.get("messages", [])):
        if type(message).__name__ == "AIMessage" and not getattr(message, "tool_calls", None):
            content = message.content
            if isinstance(content, str) and content.strip():
                return content
            if isinstance(content, list):
                joined = "".join(part.get("text", "") for part in content if isinstance(part, dict))
                if joined.strip():
                    return joined
    return ""
