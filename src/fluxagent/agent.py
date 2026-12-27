import asyncio
import logging
from collections.abc import Iterable, Sequence
from time import perf_counter

from .tools import Tool, ToolRegistry
from .types import Message, Model, ModelError, RunContext, RunResult

logger = logging.getLogger(__name__)


class Agent:
    def __init__(
        self,
        model: Model,
        *,
        name: str = "fluxagent",
        instructions: str = "你是一个乐于助人的助手。",
        tools: Iterable[Tool] = (),
        max_steps: int = 10,
        tool_timeout: float = 30,
    ):
        if max_steps < 1 or tool_timeout <= 0:
            raise ValueError("max_steps 和 tool_timeout 必须大于 0")
        self.name = name
        self.instructions = instructions
        self.model = model
        self.tools = ToolRegistry(tools)
        self.max_steps = max_steps
        self.tool_timeout = tool_timeout

    async def arun(self, task: str, *, history: Sequence[Message] = ()) -> RunResult:
        return await Runner(self).run(task, history)

    def run(self, task: str, *, history: Sequence[Message] = ()) -> RunResult:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.arun(task, history=history))
        raise RuntimeError("在事件循环中请使用 await agent.arun(...)")


class Runner:
    def __init__(self, agent: Agent):
        self.agent = agent

    async def run(self, task: str, history: Sequence[Message] = ()) -> RunResult:
        if not task.strip():
            raise ValueError("任务不能为空")
        start = perf_counter()
        agent = self.agent
        messages = [Message("system", agent.instructions)]
        messages.extend(m for m in history if m.role != "system")
        messages.append(Message("user", task))
        context = RunContext(messages)
        schemas = agent.tools.schemas()
        logger.info("agent=%s run=%s", agent.name, context.run_id)

        def finish(status, output="", error=None):
            logger.info("status=%s tokens=%d", status, context.total_tokens)
            return RunResult(
                run_id=context.run_id,
                status=status,
                output=output,
                messages=tuple(messages),
                steps=context.steps,
                total_tokens=context.total_tokens,
                duration=perf_counter() - start,
                error=error,
            )

        for step in range(1, agent.max_steps + 1):
            context.steps = step
            logger.info("step=%d/%d", step, agent.max_steps)
            try:
                reply = await agent.model.generate(messages.copy(), schemas)
            except ModelError as exc:
                return finish("error", error=str(exc))
            context.total_tokens += reply.total_tokens
            assistant = reply.message
            messages.append(assistant)
            if not assistant.tool_calls:
                return finish("completed", output=assistant.content or "")
            if step == agent.max_steps:
                # Avoid executing a tool whose result cannot be returned to the model.
                break
            for call in assistant.tool_calls:
                logger.info("tool=%r", call.name)
                content = await agent.tools.execute(call, agent.tool_timeout)
                messages.append(Message("tool", content, tool_call_id=call.id))

        return finish("max_steps", error="已达到最大模型调用步数")
