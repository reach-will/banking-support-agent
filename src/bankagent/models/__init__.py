"""One interface to chat models, whatever serves them.

Messages use the common chat format:
    {"role": "system" | "user" | "assistant", "content": str}
    {"role": "assistant", "content": str, "tool_calls": [ToolCall, ...]}
    {"role": "tool", "tool_call_id": str, "name": str, "content": str}
Tools are function-calling schemas ({"type": "function", "function": {...}}).
Each backend translates to and from its own API.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class Reply:
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    reasoning: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    # A reply the backend could not turn into valid text or tool calls (e.g. arguments
    # that are not JSON). Kept so the run records it instead of crashing.
    error: str = ""


class ChatModel(Protocol):
    name: str

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> Reply: ...

    def describe(self) -> dict[str, Any]:
        """Model id and settings, recorded with every run."""
        ...
