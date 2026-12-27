import argparse
import logging
import sys

from .agent import Agent
from .models import DeepSeekModel
from .tools import tool


@tool
def add(a: int, b: int) -> int:
    """计算两个整数的和。"""
    return a + b


@tool
def multiply(a: int, b: int) -> int:
    """计算两个整数的积。"""
    return a * b


def main() -> int:
    parser = argparse.ArgumentParser(prog="fluxagent", description="FluxAgent · DeepSeek Flash 对话助手")
    parser.add_argument("task", nargs="?", help="省略时启动多轮对话")
    parser.add_argument("-v", "--verbose", action="store_true", help="展示步骤和用量")
    args = parser.parse_args()
    if args.verbose:
        logging.basicConfig(format="%(message)s")
        logging.getLogger("fluxagent").setLevel(logging.INFO)
    try:
        model = DeepSeekModel.from_env()
    except ValueError as exc:
        parser.error(str(exc))
    agent = Agent(
        model,
        instructions="你是中文助手。整数加法和乘法请调用对应工具，按需分步计算。",
        tools=[add, multiply],
    )
    history = ()
    if args.task is None:
        print(f"{model.model} 对话模式。/reset 清空历史，/exit 退出。")
    while True:
        try:
            task = args.task if args.task is not None else input("你 > ").strip()
            if task == "/exit":
                return 0
            if task == "/reset":
                history = ()
                print("已清空历史。")
                if args.task is not None:
                    return 0
                continue
            if not task.strip():
                if args.task is not None:
                    parser.error("任务不能为空")
                continue
            result = agent.run(task, history=history)
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if result.status == "completed":
            print(result.output)
            history = result.messages
        else:
            print(result.error, file=sys.stderr)
        if args.verbose:
            print(f"耗时 {result.duration:.2f} 秒", file=sys.stderr)
        if args.task is not None:
            return 0 if result.status == "completed" else 1
