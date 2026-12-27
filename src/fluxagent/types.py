"""Shared types for the runner, model adapters and tools."""

from dataclasses import dataclass, field
from typing import Literal, Protocol
from uuid import uuid4


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class Message:
    role: Literal["system", "user", "assistant", "tool"]
    content: str | None
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None


@dataclass(frozen=True)
class ModelReply:
    message: Message
    total_tokens: int = 0


class Model(Protocol):
    async def generate(self, messages: list[Message], tools: list[dict]) -> ModelReply: ...


class ModelError(RuntimeError):
    """A model adapter failure safe to display to the caller."""


@dataclass
class RunContext:
    messages: list[Message]
    run_id: str = field(default_factory=lambda: uuid4().hex)
    steps: int = 0
    total_tokens: int = 0


@dataclass(frozen=True)
class RunResult:
    run_id: str
    status: Literal["completed", "max_steps", "error"]
    output: str
    messages: tuple[Message, ...]
    steps: int
    total_tokens: int
    duration: float
    error: str | None = None
