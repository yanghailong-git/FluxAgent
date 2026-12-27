# 执行循环与模型扩展

[返回首页](../README.md) · [使用指南](guide.md) · [本地模拟模型](../examples/offline.py)

## 一次请求如何执行

```mermaid
flowchart TD
    A["Agent.run / Agent.arun"] --> B["Runner 创建 RunContext"]
    B --> C["Model.generate 获取下一条消息"]
    C -->|ModelError| E["error"]
    C -->|最终回答| D["completed"]
    C -->|请求工具| F{"还有模型调用次数吗？"}
    F -->|否| G["max_steps"]
    F -->|是| H["ToolRegistry 按顺序校验并执行工具"]
    H --> I["为每个调用追加一条 tool 消息"]
    I --> C
```

例如，用户要求计算 `(123 + 456) × 2`。如果模型决定先相加再相乘，一次运行可能产生以下记录。

| 模型请求 | 新增的 assistant 消息 | 本地执行后追加的 tool 消息 |
| --- | --- | --- |
| 1 | 调用 `add(123, 456)`，ID 为 `a` | `tool_call_id="a"`，内容 `579` |
| 2 | 调用 `multiply(579, 2)`，ID 为 `b` | `tool_call_id="b"`，内容 `1158` |
| 3 | 回复 `1158` | 无 |

同一条 assistant 消息可以请求多个工具。框架逐个执行，全部完成后再请求模型。因此 `steps` 统计模型请求次数，无法单独限制工具调用总数。如果上例设定 `max_steps=2`，第二步的乘法请求会保留在记录中，但不会执行。

## 模块职责

| 模块 | 处理的内容 |
| --- | --- |
| [agent.py](../src/fluxagent/agent.py) | `Agent` 保存模型、工具和配置。每次调用都创建一个 `Runner` 和独立的运行上下文 |
| [types.py](../src/fluxagent/types.py) | `Message`、`ToolCall`、`ModelReply`、`RunResult` 等公共类型 |
| [tools.py](../src/fluxagent/tools.py) | 根据函数签名生成参数模型、注册工具、执行校验与调用 |
| [models.py](../src/fluxagent/models.py) | DeepSeek 请求序列化、响应校验、用量和错误转换 |
| [cli.py](../src/fluxagent/cli.py) | 参数解析、内置工具、交互历史及日志 |

每轮都创建独立的消息列表，模型和已注册的工具对象仍由同一个 Agent 共享。如果工具引用可变状态，并发访问和不同用户之间的隔离由应用负责。

## 接入自己的模型

模型遵循结构化类型协议 `Model`。只要实现异步的 `generate(messages, tools)` 方法，就能传给 `Agent`。下面是一个可以直接运行的最小实现。

```python
from fluxagent import Agent, Message, ModelReply


class EchoModel:
    async def generate(self, messages: list[Message], tools: list[dict]) -> ModelReply:
        text = messages[-1].content or ""
        return ModelReply(Message("assistant", text))


result = Agent(EchoModel()).run("hello")
assert result.output == "hello"
```

实际适配器需要处理以下约定。

1. 按顺序发送消息。模型接口接收当前消息列表的浅拷贝和工具定义列表。不要修改传入的工具定义。
2. 返回 `ModelReply`，其中 `message.role` 为 `assistant`。有最终文本时，将它写入 `content`，让 `tool_calls` 保持为空。
3. 需要工具时，为每个请求提供唯一 ID、已注册的名称和 JSON 字符串形式的参数，例如 `ToolCall("a", "add", '{"a": 2, "b": 3}')`。将这些请求作为元组传给 `Message(..., tool_calls=...)`。
4. 下一轮应保留 assistant 原请求，以及通过 `tool_call_id` 关联的每一项工具结果。仅报告本次请求的 Token 数，Runner 会累计。
5. 将预期内的模型失败转换为可安全展示的 `ModelError`，避免携带认证头和原始响应。其他异常会向调用方传播。

[离线示例](../examples/offline.py)演示了带工具请求和结果回传的实现。[模型测试](../tests/test_models.py)验证了 DeepSeek 的请求格式和异常处理。
