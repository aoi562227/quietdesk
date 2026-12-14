"""Graph assembly: one desk agent, one evidence auditor, one approval gate."""

from __future__ import annotations

from typing import Any

from deepagents import SubAgent, create_deep_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langgraph.checkpoint.memory import InMemorySaver

from .models import Persona
from .prompt import auditor_prompt, desk_prompt
from .tools import DeskTools

APPROVAL_GATED_TOOLS = ("send_mail",)


def build_agent(
    model: BaseChatModel,
    persona: Persona,
    tools: DeskTools,
    auditor_model: BaseChatModel | None = None,
    *,
    checkpointer: Any | None = None,
    hitl: bool = True,
):
    subagents: list[SubAgent] = [
        {
            "name": "evidence_auditor",
            "description": (
                "판단에 쓰인 인용문이 원문에 실제로 있는지 감사한다. "
                "각 판단을 기록하기 전에 이 서브에이전트에게 한 번 넘긴다."
            ),
            "system_prompt": auditor_prompt(),
            "tools": tools.build_auditor(),
            "model": auditor_model or model,
        }
    ]

    return create_deep_agent(
        model=model,
        tools=tools.build(),
        system_prompt=desk_prompt(persona),
        subagents=subagents,
        interrupt_on={name: True for name in APPROVAL_GATED_TOOLS} if hitl else None,
        checkpointer=checkpointer or InMemorySaver(),
        name="quiet_desk",
    )


def describe_graph() -> dict:
    """Static description used by the console and the docs."""

    return {
        "nodes": [
            {"name": "quiet_desk", "role": "판단·초안 작성", "tools": 7},
            {"name": "evidence_auditor", "role": "인용 검증", "tools": 2},
        ],
        "gates": ["send_mail → 사용자 승인"],
        "builtins": ["write_todos", "read_file", "write_file", "task"],
    }


def tool_names(tools: DeskTools) -> list[BaseTool]:
    return tools.build()
