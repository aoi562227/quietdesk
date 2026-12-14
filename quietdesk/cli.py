"""Command line entry point: python -m quietdesk.cli <command>."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .console import render
from .runner import run_event
from .store import DeskStore

DEFAULT_ROOT = Path("examples")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="quietdesk", description="Quiet Desk — 조용한 정산 데스크")
    parser.add_argument("--root", default=str(DEFAULT_ROOT), help="데스크 폴더")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="이벤트 하나를 판단한다")
    run.add_argument("event_id")
    run.add_argument("--model", default=None, help="예: openai:gpt-5-mini")
    run.add_argument("--approve", choices=["yes", "no", "wait"], default="wait")

    sub.add_parser("list", help="받은편지함과 판단 기록을 보여준다")

    render_cmd = sub.add_parser("render", help="실행 기록을 정적 콘솔 페이지로 만든다")
    render_cmd.add_argument("--out", default="site/index.html")

    args = parser.parse_args(argv)
    store = DeskStore.open(args.root)

    if args.command == "run":
        approve = {"yes": True, "no": False, "wait": None}[args.approve]
        record = run_event(store, args.event_id, model_name=args.model, approve=approve)
        print(f"{record.kind}: {record.reason}")
        return 0

    if args.command == "list":
        for event in store.events():
            print(f"{event.received_at}  {event.id:<34} {event.subject}")
        print()
        for record in store.decisions():
            print(f"{record.kind:<15} {record.event_id:<34} {record.reason[:60]}")
        return 0

    if args.command == "render":
        path = render(store, Path(args.out))
        print(f"console → {path}")
        payload = [record.model_dump() for record in store.decisions()]
        runs = Path("runs/records.json")
        runs.parent.mkdir(parents=True, exist_ok=True)
        runs.write_text(json.dumps(payload, ensure_ascii=False, indent=2), "utf-8")
        print(f"records → {runs}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
