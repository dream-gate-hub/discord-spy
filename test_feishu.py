import asyncio
from discord_spy.ai_filter import FilterResult
from discord_spy.feishu_notifier import send_to_feishu


async def test_feishu():
    title = "Test Server / general"
    summary = "这是一个关于如何使用HTML开发应用角色的讨论。"
    translation = (
        "我们可以使用HTML和CSS来构建前端UI，API可以处理角色状态。有什么建议吗？"
    )
    original_text = "We can use HTML and CSS to build the frontend UI, and the API can handle the character state. Any suggestions?"
    tags = ["coding", "frontend"]
    message_url = "https://discord.com/channels/123/456/789"

    print("Sending test notification to Feishu...")
    await send_to_feishu(
        title=title,
        summary=summary,
        translation=translation,
        original_text=original_text,
        tags=tags,
        message_url=message_url,
    )
    print("Done!")


if __name__ == "__main__":
    asyncio.run(test_feishu())
