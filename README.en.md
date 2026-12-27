# FluxAgent

**Build an agent from typed Python functions.**

[中文](README.md) · [Offline example](examples/offline.py) · [DeepSeek example](examples/custom_tool.py) · [MIT license](LICENSE)

FluxAgent is a small, single-agent framework for Python 3.12. It turns function signatures into tool schemas, validates model arguments with Pydantic and returns tool results to the model. Each run gives you a message trace, a status, a step count and token usage when available.

## Install from this repository

Run these commands from the repository root with Python 3.12.x.

**Windows CMD**

```bat
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -c requirements.lock -e .
```

In PowerShell, activate with `.\.venv\Scripts\Activate.ps1`.

**macOS and Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -c requirements.lock -e .
```

## Try the tool loop offline

```shell
python examples/offline.py
```

A scripted model asks for a real Python function call on the first step and reads its result on the second. No API key or network connection is needed after installation.

```text
add(14, 28) = 42
status=completed steps=2
```

## Use DeepSeek

Copy [`.env.example`](.env.example) to `.env` if you do not already have one. Set `DEEPSEEK_API_KEY`. The default model is `deepseek-flash`. Environment variables override the file in your working directory. Only use a trusted `DEEPSEEK_BASE_URL`, as requests carry your API key.

The following examples make billable API calls. The bundled CLI uses Chinese prompts and includes integer addition and multiplication.

```shell
fluxagent -v "Use the tools to add 123 and 456, then double the result."
```

Run `python -m fluxagent` for interactive chat. Use `/reset` to clear the in-memory history and `/exit` to quit.

## Register a tool

```python
from fluxagent import Agent, DeepSeekModel, tool


@tool
def stock(product: str) -> dict:
    """Look up available units by product name."""
    inventory = {"pencil": 12, "eraser": 5}
    return {"product": product, "available": inventory.get(product, 0)}


agent = Agent(
    model=DeepSeekModel.from_env(),
    instructions="Check stock with the tool and answer in English.",
    tools=[stock],
    max_steps=5,
)
result = agent.run("How many pencils are in stock? Use the product name pencil.")
print(result.output if result.status == "completed" else result.error)
```

Use `await agent.arun(...)` inside an event loop. Continue a successful run with `history=result.messages`. The full history and tool results will be sent to the model.

Each model request counts as one step. A single response can request several tools, executed sequentially. If the final allowed step requests more tools, the runner skips those calls and returns `max_steps`. Expected model failures return `error`.

Tools run with your process permissions. Validate business permissions and enforce timeouts inside tools. A timeout cannot forcibly stop a synchronous worker thread. Keep secrets out of prompts and results.

## Development

```shell
python -m pip check
python -m unittest discover -s tests -v
```

The test suite uses mocked responses. For more detail, see the [usage guide](docs/guide.md), [model protocol](docs/architecture.md), [contributing guide](CONTRIBUTING.md) and [security notes](SECURITY.md) in Chinese.

FluxAgent is distributed under the [MIT license](LICENSE).
