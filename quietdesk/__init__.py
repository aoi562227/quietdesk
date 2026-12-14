"""Quiet Desk — a personal desk agent that speaks only when something really changed."""

from .agent import build_agent
from .console import render
from .models import Artifact, Citation, DecisionRecord, DraftDecision, Event, Ledger, Persona
from .runner import run_event
from .store import DeskStore

__all__ = [
    "Artifact",
    "Citation",
    "DecisionRecord",
    "DeskStore",
    "DraftDecision",
    "Event",
    "Ledger",
    "Persona",
    "build_agent",
    "render",
    "run_event",
]
__version__ = "0.1.0"
