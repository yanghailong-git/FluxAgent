# 贡献指南

感谢参与 FluxAgent。请尽量让每个 Pull Request 聚焦一个行为变化，并说明它解决的实际问题。

## 准备环境

按 [README](README.md) 创建并激活 Python 3.12 虚拟环境，在仓库根目录运行以下命令。所有检查都可以使用模拟模型，无需配置 DeepSeek 密钥。

```shell
python -m pip install -c requirements.lock -e .
python -m pip check
python -m unittest discover -s tests -v
python examples/offline.py
python -m fluxagent --help
fluxagent --help
```

`pyproject.toml` 声明允许的依赖范围，`requirements.lock` 固定开发和 CI 使用的运行时依赖版本。修改依赖时在干净环境中核对这两个文件，避免写入本机路径。需要检查构建产物时运行 `python -m pip wheel --no-deps -w dist .`。

## 选择修改入口

- 修改运行循环时，参考 [test_agent.py](tests/test_agent.py) 的模拟模型，覆盖最终状态、调用次数和工具结果顺序。
- 调整 DeepSeek 适配器时，使用 [test_models.py](tests/test_models.py) 的模拟 HTTP 响应。请同时覆盖成功和异常路径。
- 调整命令行参数、退出码或历史记录时，更新 [test_cli.py](tests/test_cli.py) 和中英文 README。
- 新增工具时，说明输入、输出、权限和副作用。优先提供无需凭据的本地示例。

## 提交问题与变更

普通问题请提供操作系统、Python 版本、最小复现步骤、期望结果和实际输出。涉及安全或隐私时，请按[安全说明](SECURITY.md)处理。

提交前运行 `git status --short` 和 `git diff --cached`，确认未包含密钥、私有数据、虚拟环境或构建产物。PR 中请列出验证命令及结果，涉及公共接口时说明兼容性。

[持续集成](.github/workflows/ci.yml) 在推送和 Pull Request 时使用 Python 3.12，在 Windows 和 Linux 上从源码安装并执行离线检查。
