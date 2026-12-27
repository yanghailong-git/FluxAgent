# FluxAgent 使用指南

[返回首页](../README.md) · [执行循环与模型协议](architecture.md) · [安全说明](../SECURITY.md)

## 选择运行方式

| 需求 | 命令 | 是否请求 DeepSeek |
| --- | --- | --- |
| 检查安装和命令参数 | `fluxagent --help` | 否 |
| 验证从模型请求到本地函数再到答案的完整流程 | `python examples/offline.py` | 否 |
| 多轮聊天 | `python -m fluxagent` | 发送消息时请求 |
| 查看工具调用过程 | `fluxagent -v "计算 17 乘以 23"` | 是 |
| 运行自定义库存工具 | `python examples/custom_tool.py` | 是 |

请先按 [README](../README.md) 从源码安装，并在仓库根目录运行示例。CLI 内置整数加法和乘法。Python 库只暴露你显式注册的工具。

## 配置模型

初次配置时在当前目录创建 `.env`。下列命令会保留已有文件。

| 终端 | 命令 |
| --- | --- |
| Windows CMD | `if not exist .env copy .env.example .env` |
| PowerShell | `if (-not (Test-Path .env)) { Copy-Item .env.example .env }` |
| macOS / Linux | `test -f .env \|\| cp .env.example .env` |

用编辑器填写配置，不要把密钥写入命令历史或代码。

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | 无 | 连接 DeepSeek 时必填 |
| `DEEPSEEK_MODEL` | `deepseek-flash` | 模型标识 |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | 可信 HTTPS 根地址，适配器会追加 `/chat/completions` |

`DeepSeekModel.from_env()` 从**进程当前目录**读取 `.env`。可以传入明确的文件路径，例如 `DeepSeekModel.from_env("config/local.env")`，注意自行忽略额外的配置文件。系统环境变量优先，包括已设置为空值的变量。接入方式见 [DeepSeek 接口说明](https://api-docs.deepseek.com/zh-cn/)和[工具调用说明](https://api-docs.deepseek.com/zh-cn/guides/tool_calls/)。

## 多轮对话和异步执行

CLI 输入 `/reset` 可以开始一段新会话，`/exit` 退出。只有成功的轮次会加入历史。每轮请求会包含之前的完整消息和工具结果，长对话的 Token 用量会增加。

Python 调用默认不共享历史。下面的脚本显式传入上一轮结果。两次调用均会使用真实 API。

```python
import asyncio

from fluxagent import Agent, DeepSeekModel


async def main():
    agent = Agent(DeepSeekModel.from_env(), instructions="请用中文简短回答。")
    first = await agent.arun("记住这张订单的编号是 A17。")
    if first.status != "completed":
        raise SystemExit(first.error)
    second = await agent.arun("订单编号是多少？", history=first.messages)
    print(second.output if second.status == "completed" else second.error)


if __name__ == "__main__":
    asyncio.run(main())
```

在 Notebook 或异步 Web 服务的事件循环中直接使用 `await agent.arun(...)`。普通脚本可用 `agent.run(...)`。不同用户应分别保存历史。框架会移除历史中的系统消息，并使用当前 Agent 的 `instructions`。

## 定义工具

```python
from typing import Annotated

from pydantic import Field

from fluxagent import tool


@tool
def quote(quantity: Annotated[int, Field(ge=1, le=100)], rush: bool = False) -> dict:
    """按件数计算报价，金额以分为单位。"""
    return {"total_cents": quantity * 250 + (500 if rush else 0)}


print(quote.schema())
```

把 `quote` 放入 `Agent(..., tools=[quote])`，或用 `agent.tools.register(quote)` 在下一次运行前注册。装饰器返回 `Tool` 对象。需要单独测试原函数时，可调用 `quote.function(quantity=2)`，此时不会经过注册表的校验和超时控制。

- 用普通函数或 `async def` 定义工具，每个参数都应可按名称传入且有类型标注。避免仅限位置的参数、可变参数和以下划线开头的参数。
- 函数名须符合 `[a-zA-Z0-9_-]{1,64}`，同一注册表不能重名。文档字符串将作为描述发送给模型。
- Pydantic 严格校验 JSON 参数，拒绝额外字段。上例的 `quantity` 需要整数，字符串 `"2"` 无效。
- 返回字符串时原样传递，其他结果需可用标准 JSON 表示。不要返回密钥、数据库连接或文件句柄。

## 读懂运行结果

`RunResult` 包含本轮的 `run_id`、`status`、`output`、`error`、`steps`、`total_tokens`、`duration`（秒）以及完整 `messages`。步数按模型请求计数。Token 数来自模型返回的用量，缺失时按 0 计入。

| status | 含义 | 建议 |
| --- | --- | --- |
| `completed` | 模型已给出最终文本 | 读取 `output`。关键业务操作还应检查工具结果 |
| `max_steps` | 最后一次请求仍要求调用工具 | 最后这批工具未执行。检查重复请求和参数，避免直接复用未完成历史 |
| `error` | 适配器抛出了 `ModelError` | 查看 `error`，先确认之前的工具是否已产生副作用 |

`max_steps` 默认 10，`tool_timeout` 默认每个工具 30 秒，DeepSeek 的 HTTPX 超时默认 60 秒。它们不构成整次任务的总时限。空任务、非法配置等会直接抛出异常。

工具失败时会向模型返回带 `error` 的 JSON，模型可以继续修正。常见值包括 `unknown_tool`、`invalid_arguments`、`tool_timeout` 和 `tool_failed`。详细限制见[安全说明](../SECURITY.md)。

## 排查问题

| 现象 | 检查方法 |
| --- | --- |
| 找不到命令或模块 | 用 `python -c "import sys; print(sys.executable)"` 确认解释器，在项目根目录重新执行 `python -m pip install -c requirements.lock -e .` |
| 提示缺少密钥 | 检查当前工作目录、文件名是否为 `.env.txt` 以及系统环境变量是否覆盖配置 |
| HTTP 401 / 402 / 429 | 分别检查密钥有效性、账户余额和调用频率 |
| 明明注册了工具却没执行 | 用 `-v` 或查看 `result.messages`，确认模型请求、工具描述和剩余步数 |
| 同步工具超时后程序仍在等待 | 线程可能还在运行。为工具内部的网络请求或子进程设置独立超时 |
