"""Data models for Quiet Desk.

Every object here is plain data: a persona the desk works for, the recurring-charge
ledger it compares against, an inbox event that arrived, and the decision it reached.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

DecisionKind = Literal["act", "silent", "await_approval", "cancelled"]


class Persona(BaseModel):
    """The one person the desk serves."""

    name: str
    role: str
    goal: str
    monthly_budget_krw: int
    notify_annual_impact_krw: int = Field(
        default=12_000,
        description="연 환산 영향이 이 값보다 작으면 알리지 않는다.",
    )
    # A service that other people also use must not be cancelled behind their back.
    shared_services: list[str] = Field(default_factory=list)
    rules: list[str] = Field(default_factory=list)
    preferred_tone: str = "짧고 단정하게"

    def rule_block(self) -> str:
        lines = [f"- {rule}" for rule in self.rules]
        lines.append(
            f"- 연 환산 영향이 {self.notify_annual_impact_krw:,}원 미만인 변동은 알리지 않는다."
        )
        if self.shared_services:
            lines.append(
                "- 공유 중인 서비스(" + ", ".join(self.shared_services) + ")는 "
                "해지를 제안하지 않고 요금제 조정만 제안한다."
            )
        return "\n".join(lines)


class LedgerEntry(BaseModel):
    service: str
    monthly_krw: int
    cycle: str = "monthly"
    payment_method: str = "개인 카드"
    shared_with: str | None = None
    note: str | None = None


class Ledger(BaseModel):
    as_of: str
    entries: list[LedgerEntry]

    def find(self, service: str) -> LedgerEntry | None:
        target = _norm(service)
        for entry in self.entries:
            if _norm(entry.service) == target or target in _norm(entry.service):
                return entry
        return None

    def monthly_total(self) -> int:
        return sum(entry.monthly_krw for entry in self.entries)


class Event(BaseModel):
    """A file that landed in the inbox: a notice, a receipt, a failure alert."""

    id: str
    filename: str
    received_at: str
    source: str
    subject: str
    body: str
    meta: dict[str, str] = Field(default_factory=dict)

    def header(self, key: str) -> str | None:
        for raw in self.body.splitlines():
            if ":" in raw:
                left, right = raw.split(":", 1)
                if left.strip().lower() == key.lower():
                    return right.strip()
        return None


class Citation(BaseModel):
    """A quoted line from a source the agent actually read."""

    source: str
    quote: str


class Artifact(BaseModel):
    kind: Literal["draft_email", "action_card", "ledger_delta", "note"]
    title: str
    body: str
    destination: str | None = None


class DraftDecision(BaseModel):
    """What the agent returns as its final message (validated by the runner)."""

    decision: Literal["act", "silent"]
    reason: str
    service: str | None = None
    annual_impact_krw: int | None = None
    citations: list[Citation] = Field(default_factory=list)
    artifact: Artifact | None = None
    approval_requested: bool = False


class ToolCallRecord(BaseModel):
    step: int
    name: str
    args: dict[str, Any] = Field(default_factory=dict)
    result: str = ""
    started_at: str
    ms: int = 0


class ModelStep(BaseModel):
    step: int
    text: str = ""
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)


class DecisionRecord(BaseModel):
    """One execution record — the file the judge (or the user) can read afterwards."""

    event_id: str
    event_subject: str
    received_at: str
    kind: DecisionKind
    reason: str
    service: str | None = None
    annual_impact_krw: int | None = None
    citations: list[Citation] = Field(default_factory=list)
    artifact: Artifact | None = None
    approval: dict[str, Any] | None = None
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    model_steps: list[ModelStep] = Field(default_factory=list)
    started_at: str = ""
    ms: int = 0
    persona: str = ""
    model: str = ""
    notes: list[str] = Field(default_factory=list)


def _norm(value: str) -> str:
    return value.replace(" ", "").lower()
