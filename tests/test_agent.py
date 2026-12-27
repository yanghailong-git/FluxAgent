import asyncio
import json
import unittest

from fluxagent import (
    Agent, Message, ModelError, ModelReply, ToolCall, ToolRegistry, tool,
)


class MockModel:
    def __init__(self, *replies):
        self.replies = iter(replies)
        self.requests = []

    async def generate(self, messages, tools):
        self.requests.append((messages, tools))
        reply = next(self.replies)
        if isinstance(reply, ModelError):
            raise reply
        return ModelReply(reply, total_tokens=10)


@tool
def increment(n: int, amount: int = 1) -> int:
    """Increase n by amount."""
    return n + amount


@tool
async def double(n: int) -> int:
    return n * 2


def request(*calls):
    return Message("assistant", None, calls)


class AgentTests(unittest.TestCase):
    def test_history_is_explicit(self):
        model = MockModel(*(Message("assistant", str(i)) for i in range(3)))
        agent = Agent(model)
        first = agent.run("a")
        second = agent.run("b", history=first.messages)
        third = agent.run("c")
        self.assertNotEqual(first.run_id, second.run_id)
        self.assertEqual(len(first.messages), 3)
        self.assertEqual(len(second.messages), 5)
        self.assertEqual(len(third.messages), 3)
        self.assertEqual(model.requests[0][1], [])

    def test_many_calls_and_steps(self):
        model = MockModel(
            request(ToolCall("a", "increment", '{"n":2}'), ToolCall("b", "double", '{"n":4}')),
            request(ToolCall("c", "increment", '{"n":3,"amount":8}')),
            Message("assistant", "11"),
        )
        result = Agent(model, tools=[increment, double]).run("calculate")
        self.assertEqual(result.status, "completed")
        self.assertEqual((result.output, result.steps, result.total_tokens), ("11", 3, 30))
        outputs = [(m.tool_call_id, m.content) for m in model.requests[2][0] if m.role == "tool"]
        self.assertEqual(outputs, [("a", "3"), ("b", "8"), ("c", "11")])
        self.assertEqual(len(model.requests[0][0]), 2)

    def test_limit_skips_last_side_effect(self):
        invoked = []

        @tool
        def record():
            invoked.append(True)

        call = request(ToolCall("a", "record", "{}"))
        result = Agent(MockModel(call, call), tools=[record], max_steps=2).run("go")
        self.assertEqual(result.status, "max_steps")
        self.assertEqual(invoked, [True])

    def test_error_result(self):
        result = Agent(MockModel(ModelError("timeout"))).run("go")
        self.assertEqual((result.status, result.error), ("error", "timeout"))

    def test_schema_and_duplicate(self):
        spec = increment.schema()["function"]
        self.assertEqual(spec["parameters"]["required"], ["n"])
        self.assertFalse(spec["parameters"]["additionalProperties"])
        self.assertEqual(spec["description"], "Increase n by amount.")
        with self.assertRaises(ValueError):
            ToolRegistry([increment, increment])


class AsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_invalid_calls_and_recovery(self):
        calls = [
            ToolCall("a", "missing", "{}"),
            ToolCall("b", "increment", '["a"]'),
            ToolCall("c", "increment", '{"n":"1"}'),
            ToolCall("d", "increment", '{"n":2,"x":0}'),
            ToolCall("e", "increment", "{"),
        ]
        model = MockModel(
            request(*calls),
            request(ToolCall("f", "increment", '{"n":2}')),
            Message("assistant", "3"),
        )
        result = await Agent(model, tools=[increment]).arun("go")
        outputs = [m.content for m in result.messages if m.role == "tool"]
        self.assertEqual(json.loads(outputs[0])["error"], "unknown_tool")
        for content in outputs[1:-1]:
            self.assertEqual(json.loads(content)["error"], "invalid_arguments")
        self.assertEqual(outputs[-1], "3")
        self.assertEqual(result.output, "3")

    async def test_timeout_and_exception(self):
        @tool
        async def slow():
            await asyncio.sleep(10)

        @tool
        def broken():
            raise RuntimeError("sensitive value")

        registry = ToolRegistry([slow, broken])
        timeout = await registry.execute(ToolCall("a", "slow", "{}"), timeout=0.01)
        failed = await registry.execute(ToolCall("b", "broken", "{}"))
        self.assertEqual(json.loads(timeout), {"error": "tool_timeout"})
        self.assertEqual(json.loads(failed), {"error": "tool_failed"})
