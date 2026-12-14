"""The console page: renders every record, keeps no external dependency."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from quietdesk.console import render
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


@pytest.fixture()
def page(desk: DeskStore, tmp_path: Path) -> str:
    run_event(desk, "evt-2026-12-08-netflix")
    run_event(desk, "evt-2026-12-09-coupang-wow", approve=False)
    run_event(desk, "evt-2026-12-11-musinsa")
    out = render(desk, tmp_path / "site" / "index.html")
    return out.read_text("utf-8")


def test_page_is_self_contained(page: str) -> None:
    assert not re.search(r'(src|href)="https?://', page)
    assert "<link" not in page  # no stylesheet fetched from anywhere
    assert "<style>" in page


def test_records_are_embedded(page: str) -> None:
    data = re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S)
    payload = json.loads(data.group(1))
    assert len(payload["records"]) == 3
    assert payload["persona"]["name"]
    assert payload["ledger"]["entries"]
    assert payload["events"]["evt-2026-12-08-netflix"]["subject"].startswith("[넷플릭스]")


def test_page_carries_the_decision_states(page: str) -> None:
    assert "초안 준비" in page
    assert "침묵" in page
    assert "거절됨" in page
    assert "승인 게이트" in page


def test_page_explains_how_to_run(page: str) -> None:
    assert "scripts/run_demo.py" in page
    assert "openai:gpt-5-mini" in page


def test_page_has_no_cdn_dependency(page: str) -> None:
    for needle in ("cdn.jsdelivr", "unpkg.com", "cdnjs", "googleapis.com"):
        assert needle not in page
