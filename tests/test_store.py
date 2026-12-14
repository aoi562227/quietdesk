"""Unit tests for the desk's own files."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from quietdesk.models import DecisionRecord, Ledger, Persona
from quietdesk.store import DeskStore, parse_event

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


def test_persona_and_ledger_load(desk: DeskStore) -> None:
    persona = desk.persona()
    ledger = desk.ledger()
    assert isinstance(persona, Persona)
    assert isinstance(ledger, Ledger)
    assert ledger.monthly_total() == 92_090
    assert ledger.find("넷플릭스").shared_with


def test_event_header_parsing(desk: DeskStore) -> None:
    event = desk.event("evt-2026-12-08-netflix")
    assert event.source == "mail"
    assert event.received_at == "2026-12-08T09:12"
    assert "20,500원" in event.body
    assert not event.body.startswith("id:")  # header block is not part of the notice


def test_events_are_time_ordered(desk: DeskStore) -> None:
    events = desk.events()
    assert len(events) == 9
    assert [e.received_at for e in events] == sorted(e.received_at for e in events)


def test_decision_roundtrip(desk: DeskStore) -> None:
    record = DecisionRecord(
        event_id="evt-test",
        event_subject="제목",
        received_at="2026-12-14T09:00",
        kind="silent",
        reason="이유",
        service="넷플릭스",
        started_at="2026-12-14T09:01",
    )
    desk.save_decision(record)
    loaded = desk.decisions()
    assert loaded[0].event_id == "evt-test"
    assert desk.decisions_for("넷플릭스")[0].kind == "silent"


def test_outbox_and_draft_paths(desk: DeskStore) -> None:
    draft = desk.save_draft("초안 이름/위험", "본문")
    assert draft.parent.name == "drafts"
    assert "/" not in draft.name
    queued = desk.queue_outbox("a@b.c", "제목", "본문")
    assert queued.parent.name == "outbox"
    assert "status: queued" in queued.read_text("utf-8")


def test_parse_event_keeps_body_when_no_header(tmp_path: Path) -> None:
    path = tmp_path / "plain.md"
    path.write_text("그냥 본문입니다.\n둘째 줄", "utf-8")
    event = parse_event(path)
    assert event.id == "plain"
    assert "그냥 본문" in event.body


def test_persona_json_is_valid(desk: DeskStore) -> None:
    payload = json.loads((desk.root / "persona.json").read_text("utf-8"))
    assert payload["notify_annual_impact_krw"] == 12_000
