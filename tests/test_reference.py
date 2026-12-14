"""The judgment rules: silence is the default, and preferences change the answer."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from quietdesk.models import Persona
from quietdesk.reference import build_reference, extract_price_pair, match_service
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


def reference(desk: DeskStore, event_id: str, persona: Persona | None = None):
    event = desk.event(event_id)
    return build_reference(event, persona or desk.persona(), desk.ledger(), desk.decisions())


def test_service_matching_uses_aliases(desk: DeskStore) -> None:
    assert match_service(desk.event("evt-2026-12-08-netflix"), desk.ledger()) == "넷플릭스"
    assert match_service(desk.event("evt-2026-12-12-spotify-student"), desk.ledger()) == "스포티파이"
    assert match_service(desk.event("evt-2026-12-13-icloud-price"), desk.ledger()) == "iCloud+"
    assert match_service(desk.event("evt-2026-12-11-musinsa"), desk.ledger()) is None


def test_price_pair_reads_bullet_lines(desk: DeskStore) -> None:
    event = desk.event("evt-2026-12-13-icloud-price")
    assert extract_price_pair(event.body) == (3300, 3900)


def test_price_increase_above_threshold_acts(desk: DeskStore) -> None:
    ref = reference(desk, "evt-2026-12-08-netflix")
    assert ref.final["decision"] == "act"
    assert ref.final["annual_impact_krw"] == 42_000
    assert ref.final["artifact"]["kind"] == "draft_email"


def test_shared_service_is_not_cancelled(desk: DeskStore) -> None:
    ref = reference(desk, "evt-2026-12-08-netflix")
    body = ref.final["artifact"]["body"]
    assert "해지" not in body.split("안녕하세요")[0]
    assert ref.final["approval_requested"] is False  # nothing is sent out for a shared plan


def test_small_change_stays_quiet(desk: DeskStore) -> None:
    ref = reference(desk, "evt-2026-12-12-spotify-student")
    assert ref.final["decision"] == "silent"
    assert ref.final["annual_impact_krw"] == 6_000
    assert ref.final["artifact"] is None


def test_same_event_with_zero_threshold_acts(desk: DeskStore) -> None:
    persona = desk.persona()
    persona.notify_annual_impact_krw = 0
    ref = reference(desk, "evt-2026-12-12-spotify-student", persona)
    assert ref.final["decision"] == "act"
    assert ref.final["annual_impact_krw"] == 6_000
    assert ref.final["approval_requested"] is True


def test_subject_amount_is_corrected_by_body(desk: DeskStore) -> None:
    ref = reference(desk, "evt-2026-12-13-icloud-price")
    assert ref.final["decision"] == "silent"
    assert "본문" in ref.final["reason"]
    assert "9,900" in ref.final["reason"]
    quotes = [c["quote"] for c in ref.final["citations"]]
    assert any("3,900" in quote for quote in quotes)


def test_one_off_purchase_is_ignored(desk: DeskStore) -> None:
    ref = reference(desk, "evt-2026-12-11-musinsa")
    assert ref.final["decision"] == "silent"
    assert "일회성" in ref.final["reason"]


def test_payment_failure_always_speaks(desk: DeskStore) -> None:
    ref = reference(desk, "evt-2026-12-11-youtube-failed")
    assert ref.final["decision"] == "act"
    assert ref.final["artifact"]["kind"] == "action_card"
    assert ref.final["approval_requested"] is False


def test_duplicate_charge_prepares_a_refund_request(desk: DeskStore) -> None:
    ref = reference(desk, "evt-2026-12-10-notion-duplicate")
    assert ref.final["decision"] == "act"
    assert "중복" in ref.final["reason"]
    assert ref.final["approval_requested"] is True


def test_every_decision_goes_through_the_auditor(desk: DeskStore) -> None:
    for event_id in ("evt-2026-12-08-netflix", "evt-2026-12-11-musinsa"):
        ref = reference(desk, event_id)
        assert any(step.tool == "task" for step in ref.steps)
        task = next(step for step in ref.steps if step.tool == "task")
        assert task.args["subagent_type"] == "evidence_auditor"


def test_reads_happen_before_the_decision(desk: DeskStore) -> None:
    ref = reference(desk, "evt-2026-12-10-notion-duplicate")
    tools = [step.tool for step in ref.steps]
    assert tools[:4] == ["write_todos", "read_event", "read_ledger", "read_decision_log"]
