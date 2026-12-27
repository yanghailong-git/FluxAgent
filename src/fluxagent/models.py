"""DeepSeek Chat Completions adapter."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import httpx
from dotenv import dotenv_values
from pydantic import BaseModel, Field, ValidationError

from .types import Message, ModelError, ModelReply, ToolCall


class _Function(BaseModel):
    name: str = Field(min_length=1)
    arguments: str


class _Call(BaseModel):
    id: str = Field(min_length=1)
    function: _Function


class _Assistant(BaseModel):
    role: Literal["assistant"]
    content: str | None = None
    tool_calls: list[_Call] | None = None


class _Choice(BaseModel):
    finish_reason: str
    message: _Assistant


class _Usage(BaseModel):
    total_tokens: int = Field(ge=0)


class _Completion(BaseModel):
    choices: list[_Choice] = Field(min_length=1)
    usage: _Usage | None = None


def _serialize(message: Message) -> dict:
    data = {"role": message.role, "content": message.content}
    if message.tool_call_id:
        data["tool_call_id"] = message.tool_call_id
    if message.tool_calls:
        data["tool_calls"] = [
            {
                "id": c.id,
                "type": "function",
                "function": {"name": c.name, "arguments": c.arguments},
            }
            for c in message.tool_calls
        ]
    return data


@dataclass(frozen=True)
class DeepSeekModel:
    api_key: str = field(repr=False)
    model: str = "deepseek-flash"
    base_url: str = "https://api.deepseek.com"
    timeout: float = 60

    def __post_init__(self):
        if not self.api_key.strip():
            raise ValueError("请在 .env 或系统环境变量中设置 DEEPSEEK_API_KEY")
        if not self.model.strip() or not self.base_url.startswith("https://"):
            raise ValueError("请检查模型名和 HTTPS 接口地址")

    @classmethod
    def from_env(cls, path: str | Path = ".env") -> "DeepSeekModel":
        config = {**dotenv_values(path, encoding="utf-8-sig"), **os.environ}
        return cls(
            api_key=config.get("DEEPSEEK_API_KEY") or "",
            model=config.get("DEEPSEEK_MODEL") or cls.model,
            base_url=config.get("DEEPSEEK_BASE_URL") or cls.base_url,
        )

    async def generate(self, messages: list[Message], tools: list[dict]) -> ModelReply:
        payload = {
            "model": self.model,
            "messages": [_serialize(m) for m in messages],
            "thinking": {"type": "disabled"},
            "stream": False,
        }
        if tools:
            payload["tools"] = tools
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self.base_url.rstrip("/") + "/chat/completions",
                    json=payload,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            hint = {
                401: "请检查 API Key",
                402: "请检查账户余额",
                429: "请求过于频繁，请稍后再试",
            }.get(code, "请检查模型配置或稍后重试")
            raise ModelError(f"DeepSeek HTTP {code}，{hint}") from None
        except httpx.TimeoutException:
            raise ModelError("DeepSeek 请求超时") from None
        except (httpx.HTTPError, httpx.InvalidURL, ValueError):
            raise ModelError("DeepSeek 连接失败，请检查网络和接口地址") from None

        try:
            result = _Completion.model_validate_json(response.content)
        except ValidationError:
            raise ModelError("DeepSeek 响应格式异常") from None
        choice = result.choices[0]
        reply = choice.message
        calls = tuple(
            ToolCall(c.id, c.function.name, c.function.arguments)
            for c in reply.tool_calls or ()
        )
        if choice.finish_reason != ("tool_calls" if calls else "stop"):
            raise ModelError("DeepSeek 未返回完整结果")
        if not calls and not reply.content:
            raise ModelError("DeepSeek 返回空回复")
        return ModelReply(
            Message("assistant", reply.content, calls),
            result.usage.total_tokens if result.usage else 0,
        )
