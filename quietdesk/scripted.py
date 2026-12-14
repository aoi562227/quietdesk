"""A deterministic chat model used to replay the reference policy inside the real graph.

It is not a mock of the agent: the graph, middleware, tools, subagent handoff and approval
interrupt all run for real. Only the token-level decision of "what to do next" is replayed,
so a demo run produces the same trace every time. Pass `--model provider:name` to swap in a
real model; every other part of Quiet Desk stays identical.
"""

from __future__ import annotations

from typing import Any, Sequence

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import BaseTool


class ScriptedChatModel(BaseChatModel):
    steps: list[tuple[str, dict[str, Any]]] = []
    final_text: str = "{}"

    @property
    def _llm_type(self) -> str:
        return "quietdesk-scripted"

    def bind_tools(self, tools: Sequence[BaseTool | dict[str, Any] | type | Any], **kwargs: Any):  # noqa: ARG002
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,  # noqa: ARG002
        run_manager: Any = None,  # noqa: ARG002
        **kwargs: Any,  # noqa: ARG002
    ) -> ChatResult:
        done = sum(1 for message in messages if isinstance(message, AIMessage) and message.tool_calls)
        if done < len(self.steps):
            name, args = self.steps[done]
            message = AIMessage(
                content="",
                tool_calls=[{"name": name, "args": args, "id": f"call_{done}_{name}", "type": "tool_call"}],
            )
        else:
            message = AIMessage(content=self.final_text)
        return ChatResult(generations=[ChatGeneration(message=message)])


def from_steps(steps: list[tuple[str, dict[str, Any]]], final_text: str) -> ScriptedChatModel:
    return ScriptedChatModel(steps=steps, final_text=final_text)
