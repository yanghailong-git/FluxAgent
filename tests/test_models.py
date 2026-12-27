import unittest
from unittest.mock import AsyncMock, patch

import httpx

from fluxagent import DeepSeekModel, Message, ModelError, ToolCall


def response(data, status=200):
    return httpx.Response(status, json=data, request=httpx.Request("POST", "https://test.invalid"))


class ModelTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.model = DeepSeekModel("test-secret")

    @patch("httpx.AsyncClient.post", new_callable=AsyncMock)
    async def test_tool_round_trip(self, post):
        call = {"type": "function", "id": "1", "function": {"name": "hello", "arguments": "{}"}}
        post.return_value = response({
            "choices": [{
                "finish_reason": "tool_calls",
                "message": {"role": "assistant", "content": None, "tool_calls": [call]},
            }],
            "usage": {"total_tokens": 18},
        })
        reply = await self.model.generate([Message("user", "test")], [])
        self.assertNotIn("tools", post.call_args.kwargs["json"])
        self.assertEqual(reply.message.tool_calls, (ToolCall("1", "hello", "{}"),))
        self.assertEqual(reply.total_tokens, 18)
        post.return_value = response({
            "choices": [{
                "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"},
            }],
        })
        await self.model.generate([reply.message, Message("tool", "ok", tool_call_id="1")], [])
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["messages"][0]["tool_calls"], [call])
        self.assertEqual(payload["messages"][1]["tool_call_id"], "1")
        self.assertEqual(payload["model"], "deepseek-flash")

    @patch("httpx.AsyncClient.post", new_callable=AsyncMock)
    async def test_bad_responses(self, post):
        self.assertNotIn("test-secret", repr(self.model))
        for status, data in [(401, {"detail": "test-secret"}), (200, {"choices": []}),
                             (200, {"choices": [{"finish_reason": "length",
                              "message": {"role": "assistant", "content": "part"}}]})]:
            post.return_value = response(data, status)
            with self.assertRaises(ModelError) as error:
                await self.model.generate([], [])
            self.assertNotIn("test-secret", str(error.exception))
