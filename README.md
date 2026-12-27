# FluxAgent

**用带类型注解的 Python 函数，构建能调用工具的智能体。**

[English](README.en.md) · [使用指南](docs/guide.md) · [运行机制与模型扩展](docs/architecture.md) · [贡献指南](CONTRIBUTING.md) · [安全说明](SECURITY.md)

FluxAgent 是一个面向 Python 3.12 的轻量级单智能体框架。你负责定义工具和可用权限，模型选择调用哪些工具，框架校验参数、执行函数并将结果传回模型。每次运行都会返回完整消息、调用步数和 Token 统计。

| 想做什么 | 从这里开始 |
| --- | --- |
| 看一次完整的工具调用，无需 API Key | [离线示例](examples/offline.py) |
| 给 DeepSeek 接入自己的业务函数 | [库存查询示例](examples/custom_tool.py) |
| 实现多轮对话、异步调用或处理错误 | [使用指南](docs/guide.md) |
| 替换模型或了解执行循环 | [架构与模型协议](docs/architecture.md) |

## 从源码安装

下载或克隆本仓库，在项目根目录运行。先确认 `python --version` 为 **3.12.x**。以下命令使用项目内的虚拟环境，开发时修改源码会立即生效。

**Windows CMD**

```bat
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -c requirements.lock -e .
```

在 PowerShell 中，将激活命令换成 `.\.venv\Scripts\Activate.ps1`。如果系统限制脚本执行，可直接用 `.\.venv\Scripts\python.exe` 代替下文的 `python`。

**macOS / Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -c requirements.lock -e .
```

## 先跑一次离线示例

```shell
python examples/offline.py
```

示例用一个本地模拟模型请求调用 `add`，再读取工具返回的结果。它会实际执行 Python 函数，安装完成后无需网络或 API Key。预期输出如下。

```text
add(14, 28) = 42
status=completed steps=2
```

## 接入 DeepSeek

将 [`.env.example`](.env.example) 复制为项目根目录下的 `.env`。已有配置时请保留原文件。填入自己的 `DEEPSEEK_API_KEY`，默认模型为 `deepseek-flash`。以下对话和库存示例会消耗 API 额度。

```shell
python -m fluxagent -v "先用工具计算 123 加 456，再把结果乘以 2"
```

最终结果应为 **1158**。`-v` 显示模型请求步数、工具名、Token 总数和耗时。运行 `fluxagent` 或 `python -m fluxagent` 进入多轮对话，用 `/reset` 清空历史，`/exit` 退出。

## 注册自己的工具

下面的例子让模型查询本地库存。函数名和文档字符串描述工具用途，类型注解用于生成 JSON Schema 和校验参数。

```python
from fluxagent import Agent, DeepSeekModel, tool


@tool
def stock(product: str) -> dict:
    """按商品名称查询可用库存。"""
    inventory = {"铅笔": 12, "橡皮": 5}
    return {"product": product, "available": inventory.get(product, 0)}


agent = Agent(
    model=DeepSeekModel.from_env(),
    instructions="先调用库存工具，再用中文简短回答。",
    tools=[stock],
    max_steps=5,
)
result = agent.run("铅笔有多少支？")
if result.status == "completed":
    print(result.output)
else:
    print(result.error)
```

在已有事件循环中使用 `await agent.arun(...)`。要延续对话，请将上一次成功运行的 `result.messages` 作为 `history` 传入。

## 当前边界

- 内置模型适配器使用 DeepSeek 非流式、非思考模式。可以实现 `Model.generate` 接入其他模型。
- CLI 的历史仅保留在当前进程中。每轮会将历史和工具结果发给模型，请避免传入密钥、个人信息或不必要的数据。
- 工具以当前进程的权限运行。框架提供参数校验和等待超时，未提供进程隔离、人工审批或操作回滚。请先阅读[工具安全说明](SECURITY.md)。

## 本地验证

```shell
python -m pip check
python -m unittest discover -s tests -v
```

测试使用模拟模型和 HTTP 响应，无需配置真实密钥。提交变更前请阅读[贡献指南](CONTRIBUTING.md)。

## 许可证

FluxAgent 采用 [MIT 许可证](LICENSE)。
