"""End-to-end runs through the real Deep Agents graph."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from quietdesk.agent import build_agent
from quietdesk.runner import run_event
from quietdesk.store import DeskStore

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture()
def desk(tmp_path: Path) -> DeskStore:
    root = tmp_path / "desk"
    shutil.copytree(EXAMPLES, root)
    for sub in ("decisions", "drafts", "outbox"):
        path = root / sub
        if path.exists():
            shutil.rmtree(path)
        path.mkdir()
    return DeskStore.open(root)


def outbox(desk: DeskStore) -> list[Path]:
    return sorted((desk.root / "outbox").glob("*.md"))


def test_agent_is_a_deep_agent_graph(desk: DeskStore) -> None:
    from quietdesk.tools import DeskTools

    agent = build_agent(__import__("quietdesk.scripted", fromlist=["ScriptedChatModel"]).ScriptedChatModel(),
                        desk.persona(), DeskTools(desk))
    assert agent.get_graph().nodes  # compiled LangGraph, not a mock
    names = set(agent.get_graph().nodes)
    assert "model" in names or any("model" in name for name in names)


def test_action_without_side_effect_runs_clean(desk: DeskStore) -> None:
    record = run_event(desk, "evt-2026-12-11-youtube-failed")
    assert record.kind == "act"
    assert record.artifact.kind == "action_card"
    assert outbox(desk) == []
    assert any(call.name == "save_draft" for call in record.tool_calls)
    assert not any("인용 검증 실패" in note for note in record.notes)


def test_approval_gate_blocks_delivery_until_approved(desk: DeskStore) -> None:
    pending = run_event(desk, "evt-2026-12-10-notion-duplicate", approve=None, save=False)
    assert pending.kind == "await_approval"
    assert outbox(desk) == []
    assert pending.approval["gated"][0]["tool"] == "send_mail"

    approved = run_event(desk, "evt-2026-12-10-notion-duplicate", approve=True)
    assert approved.kind == "act"
    assert len(outbox(desk)) == 1
    assert "Notion" in outbox(desk)[0].read_text("utf-8")


def test_rejection_is_recorded_and_not_repeated(desk: DeskStore) -> None:
    rejected = run_event(desk, "evt-2026-12-09-coupang-wow", approve=False)
    assert rejected.kind == "cancelled"
    assert outbox(desk) == []

    later = run_event(desk, "evt-2026-12-13-coupang-reminder")
    assert later.kind == "silent"
    assert "거절" in later.reason
    assert later.artifact is None


def test_same_notice_is_not_handled_twice(desk: DeskStore) -> None:
    first = run_event(desk, "evt-2026-12-08-netflix")
    assert first.kind == "act"
    again = run_event(desk, "evt-2026-12-12-netflix-reminder")
    assert again.kind == "silent"
    assert "이미 처리" in again.reason


def test_silent_run_touches_no_writes(desk: DeskStore) -> None:
    record = run_event(desk, "evt-2026-12-11-musinsa")
    assert record.kind == "silent"
    names = [call.name for call in record.tool_calls]
    assert "save_draft" not in names
    assert "send_mail" not in names
    assert list((desk.root / "drafts").glob("*.md")) == []


def test_citations_are_checked_against_the_original(desk: DeskStore) -> None:
    record = run_event(desk, "evt-2026-12-13-icloud-price")
    assert record.kind == "silent"
    assert record.citations
    assert any("인용" in note and "통과" in note for note in record.notes)
    event = desk.event(record.event_id)
    for citation in record.citations:
        assert citation.quote.strip() in event.body or citation.quote.strip() in event.subject


def test_auditor_subagent_runs(desk: DeskStore) -> None:
    record = run_event(desk, "evt-2026-12-08-netflix")
    names = [call.name for call in record.tool_calls]
    assert "task" in names
    assert "verify_quotes" in names  # the auditor's own tool, inside the subagent


def test_record_is_persisted(desk: DeskStore) -> None:
    record = run_event(desk, "evt-2026-12-12-spotify-student")
    saved = desk.root / "decisions" / f"{record.event_id}.json"
    assert saved.exists()
    assert record.ms >= 0
    assert record.model.startswith("reference-policy")
