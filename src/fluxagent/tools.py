"""Expose explicitly registered Python functions to the model."""

import asyncio
import inspect
import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import get_type_hints

from pydantic import BaseModel, ConfigDict, ValidationError, create_model

from .types import ToolCall


@dataclass(frozen=True)
class Tool:
    function: Callable
    parameters: type[BaseModel]

    @property
    def name(self) -> str:
        return self.function.__name__

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": inspect.getdoc(self.function) or self.name,
                "parameters": self.parameters.model_json_schema(),
            },
        }

    async def invoke(self, values: BaseModel):
        kwargs = dict(values)
        if inspect.iscoroutinefunction(self.function):
            return await self.function(**kwargs)
        return await asyncio.to_thread(self.function, **kwargs)


def tool(function: Callable) -> Tool:
    """Generate a strict argument model once, when the function is decorated."""
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", function.__name__):
        raise ValueError("工具名须为 1 到 64 位英文字母、数字、下划线或短横线")
    fields = {}
    hints = get_type_hints(function, include_extras=True)
    for name, param in inspect.signature(function).parameters.items():
        if param.kind not in (param.POSITIONAL_OR_KEYWORD, param.KEYWORD_ONLY):
            raise TypeError(f"工具参数 {name} 必须能通过关键字传入")
        if name not in hints or name.startswith("_"):
            raise TypeError(f"工具参数 {name} 应有类型注解，且不能以下划线开头")
        default = ... if param.default is param.empty else param.default
        fields[name] = (hints[name], default)
    parameters = create_model(
        f"{function.__name__}Args",
        __config__=ConfigDict(extra="forbid", strict=True),
        **fields,
    )
    return Tool(function, parameters)


class ToolRegistry:
    def __init__(self, tools: Iterable[Tool] = ()):
        self._tools = {}
        for item in tools:
            self.register(item)

    def register(self, item: Tool) -> None:
        if item.name in self._tools:
            raise ValueError(f"工具名重复: {item.name}")
        self._tools[item.name] = item

    def schemas(self) -> list[dict]:
        return [item.schema() for item in self._tools.values()]

    async def execute(self, call: ToolCall, timeout: float = 30) -> str:
        item = self._tools.get(call.name)
        if item is None:
            return json.dumps({"error": "unknown_tool"})
        try:
            values = item.parameters.model_validate_json(call.arguments)
        except ValidationError as exc:
            errors = [
                {"field": issue["loc"], "type": issue["type"]}
                for issue in exc.errors(include_input=False)
            ]
            return json.dumps({"error": "invalid_arguments", "details": errors})
        try:
            async with asyncio.timeout(timeout):
                value = await item.invoke(values)
            if isinstance(value, str):
                return value
            return json.dumps(value, ensure_ascii=False, allow_nan=False)
        except TimeoutError:
            return json.dumps({"error": "tool_timeout"})
        except Exception:
            # Exceptions can contain local paths or secrets. Do not send them to the model.
            return json.dumps({"error": "tool_failed"})
