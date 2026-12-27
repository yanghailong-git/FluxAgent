"""Exercise the complete tool loop without an API key or a network connection."""

import json

from fluxagent import Agent, Message, ModelError, ModelReply, ToolCall, tool


@tool
def add(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


class DemoModel:
    """Demonstrate one fixed tool call and read its actual result."""

    async def generate(self, messages: list[Message], tools: list[dict]) -> ModelReply:
        last = messages[-1]
        if last.role == "user":
            if not any(spec["function"]["name"] == "add" for spec in tools):
                raise ModelError("This example requires the add tool.")
            call = ToolCall("demo-1", "add", json.dumps({"a": 14, "b": 28}))
            return ModelReply(Message("assistant", None, (call,)))
        if last.role != "tool" or last.tool_call_id != "demo-1":
            raise ModelError("Expected a result for demo-1.")
        return ModelReply(Message("assistant", f"add(14, 28) = {last.content}"))


def main():
    agent = Agent(DemoModel(), tools=[add], max_steps=2)
    result = agent.run("Add 14 and 28.")
    if result.status != "completed":
        raise SystemExit(result.error)
    print(result.output)
    print(f"status={result.status} steps={result.steps}")


if __name__ == "__main__":
    main()
