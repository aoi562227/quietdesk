"""The desk's own files: persona, ledger, inbox, decision log, drafts, outbox.

Nothing here talks to a network. The whole state of the desk is a folder, so a run can be
replayed, inspected, and reset without a database.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .models import DecisionRecord, Event, Ledger, Persona

KST = timezone.utc  # timestamps in the sample data are already written as KST wall time


def _now() -> str:
    return datetime.now(tz=timezone.utc).astimezone().isoformat(timespec="seconds")


@dataclass
class DeskStore:
    root: Path

    # ---------- construction ----------

    @classmethod
    def open(cls, root: str | Path, *, create: bool = False) -> "DeskStore":
        base = Path(root)
        if create:
            for sub in ("inbox", "decisions", "drafts", "outbox", "runs"):
                (base / sub).mkdir(parents=True, exist_ok=True)
        return cls(root=base)

    # ---------- reading ----------

    def persona(self) -> Persona:
        return Persona.model_validate_json((self.root / "persona.json").read_text("utf-8"))

    def ledger(self) -> Ledger:
        return Ledger.model_validate_json((self.root / "ledger.json").read_text("utf-8"))

    def events(self) -> list[Event]:
        events = [parse_event(path) for path in sorted((self.root / "inbox").glob("*.md"))]
        return sorted(events, key=lambda event: (event.received_at, event.id))

    def event(self, event_id: str) -> Event:
        for event in self.events():
            if event.id == event_id:
                return event
        raise KeyError(f"unknown event: {event_id}")

    def decisions(self) -> list[DecisionRecord]:
        records = []
        for path in sorted((self.root / "decisions").glob("*.json")):
            records.append(DecisionRecord.model_validate_json(path.read_text("utf-8")))
        return records

    def decisions_for(self, service: str) -> list[DecisionRecord]:
        target = _norm(service)
        found = []
        for record in self.decisions():
            haystack = _norm(" ".join(filter(None, [record.service, record.event_subject])))
            if target and target in haystack:
                found.append(record)
        return found

    # ---------- writing ----------

    def save_decision(self, record: DecisionRecord, name: str | None = None) -> Path:
        path = self.root / "decisions" / f"{(name or record.event_id)}.json"
        path.write_text(record.model_dump_json(indent=2), "utf-8")
        return path

    def save_draft(self, name: str, body: str) -> Path:
        safe = re.sub(r"[^0-9A-Za-z가-힣._-]+", "-", name).strip("-") or "draft"
        path = self.root / "drafts" / f"{safe}.md"
        path.write_text(body, "utf-8")
        return path

    def queue_outbox(self, to: str, subject: str, body: str) -> Path:
        """Where a real mail adapter would send. The demo writes the message instead."""
        stamp = datetime.now(tz=timezone.utc).astimezone().strftime("%Y%m%dT%H%M%S")
        path = self.root / "outbox" / f"{stamp}-{_slug(subject)}.md"
        path.write_text(
            f"---\nto: {to}\nsubject: {subject}\nqueued_at: {_now()}\nstatus: queued (dry-run adapter)\n---\n\n{body}",
            "utf-8",
        )
        return path


def parse_event(path: Path) -> Event:
    """Parse a markdown notice with a `key: value` header block."""

    raw = path.read_text("utf-8")
    header: dict[str, str] = {}
    body_lines: list[str] = []
    in_header = True
    for line in raw.splitlines():
        if in_header:
            if not line.strip():
                in_header = False
                continue
            if ":" in line:
                key, value = line.split(":", 1)
                header[key.strip().lower()] = value.strip()
                continue
            in_header = False
        body_lines.append(line)
    event_id = header.get("id") or path.stem
    return Event(
        id=event_id,
        filename=path.name,
        received_at=header.get("received_at", ""),
        source=header.get("source", "unknown"),
        subject=header.get("subject", path.stem),
        body="\n".join(body_lines).strip(),
        meta=header,
    )


def _norm(value: str) -> str:
    return value.replace(" ", "").lower()


def _slug(value: str) -> str:
    text = re.sub(r"[^0-9A-Za-z가-힣]+", "-", value).strip("-")
    return text[:40] or "message"


def dump_json(path: Path, payload) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), "utf-8")
    return path
