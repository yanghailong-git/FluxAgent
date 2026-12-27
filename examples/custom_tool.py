"""从项目根目录运行此示例，会调用 DeepSeek API。"""

from fluxagent import Agent, DeepSeekModel, tool


@tool
def stock(product: str) -> dict:
    """从示例库存中查询指定商品的可用数量。"""
    inventory = {"铅笔": 12, "橡皮": 5}
    return {"product": product, "available": inventory.get(product, 0)}


def main():
    agent = Agent(
        model=DeepSeekModel.from_env(),
        instructions="请用库存工具查询商品数量，用中文简短回答。",
        tools=[stock],
    )
    result = agent.run("铅笔有多少支？")
    if result.status != "completed":
        raise SystemExit(result.error)
    print(result.output)
    print(f"{result.steps} 步，{result.total_tokens} tokens")


if __name__ == "__main__":
    main()
