"""Record the demo run: ten inbox events, ten decisions, three sent, four silent."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quietdesk.models import Persona  # noqa: E402
from quietdesk.runner import run_event  # noqa: E402
from quietdesk.store import DeskStore  # noqa: E402

PLAN: list[tuple[str, bool | None]] = [
    ("evt-2026-12-08-netflix", True),
    ("evt-2026-12-09-coupang-wow", False),
    ("evt-2026-12-10-notion-duplicate", True),
    ("evt-2026-12-11-youtube-failed", None),
    ("evt-2026-12-11-musinsa", None),
    ("evt-2026-12-12-netflix-reminder", None),
    ("evt-2026-12-12-spotify-student", None),
    ("evt-2026-12-13-icloud-price", None),
    ("evt-2026-12-13-coupang-reminder", None),
]


def reset(root: Path) -> None:
    for sub in ("decisions", "drafts", "outbox", "runs"):
        path = root / sub
        if path.exists():
            shutil.rmtree(path)
        path.mkdir(parents=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Quiet Desk 데모 실행 기록 생성")
    parser.add_argument("--root", default="examples", help="데스크 폴더 (기본 examples/)")
    parser.add_argument("--out", default="runs/records.json", help="기록 묶음 출력 경로")
    parser.add_argument("--model", default=None, help="예: openai:gpt-5-mini (없으면 결정론적 리플레이)")
    parser.add_argument("--keep", action="store_true", help="기존 기록을 지우지 않는다")
    args = parser.parse_args()

    root = Path(args.root)
    store = DeskStore.open(root)
    if not args.keep:
        reset(root)

    records = []
    for event_id, approve in PLAN:
        record = run_event(store, event_id, model_name=args.model, approve=approve)
        records.append(record)
        print(f"{record.kind:<15} {record.event_id:<34} {record.reason[:70]}")

    # the same Spotify notice, for a person who asked to hear every change
    sensitive = Persona.model_validate_json((root / "persona.json").read_text("utf-8"))
    sensitive.notify_annual_impact_krw = 0
    variant = run_event(
        store,
        "evt-2026-12-12-spotify-student",
        persona=sensitive,
        model_name=args.model,
        approve=None,
        save=False,
        thread_id="variant-spotify-zero-threshold",
    )
    variant.notes.append("개인화 비교: 알림 기준을 0원으로 바꾼 같은 사람")
    store.save_decision(variant, name="variant-spotify-zero-threshold")
    records.append(variant)
    print(f"{variant.kind:<15} {variant.event_id:<34} {variant.reason[:70]}  (variant)")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = [record.model_dump() for record in records]
    import json

    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), "utf-8")
    print(f"\n{len(records)} records → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
