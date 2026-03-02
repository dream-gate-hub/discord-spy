"""Feishu webhook notification module."""

import asyncio
import logging

import httpx

from .config import config

logger = logging.getLogger(__name__)


async def send_to_feishu(
    title: str,
    summary: str,
    translation: str,
    original_text: str,
    tags: list[str],
    message_url: str,
) -> None:
    """Send notification to all configured Feishu webhooks.

    Args:
        title: Message title (e.g., server/channel name)
        summary: AI-generated summary
        translation: AI-generated translation
        original_text: The original message text
        tags: List of tags associated with the message
        message_url: Discord message jump URL
    """
    tags_str = ", ".join(tags) if tags else "none"

    payload = {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": "blue",
                "title": {"tag": "plain_text", "content": f"🔔 {title}"},
            },
            "elements": [
                {"tag": "markdown", "content": f"**🏷️ 标签:** {tags_str}"},
                {"tag": "hr"},
                {"tag": "markdown", "content": f"**📝 简要概括:**\n{summary}"},
                {"tag": "hr"},
                {"tag": "markdown", "content": f"**🌐 中文翻译:**\n{translation}"},
                {"tag": "hr"},
                {"tag": "markdown", "content": f"**📄 原文:**\n{original_text}"},
                {
                    "tag": "action",
                    "actions": [
                        {
                            "tag": "button",
                            "text": {"tag": "plain_text", "content": "📎 查看原消息"},
                            "type": "primary",
                            "url": message_url,
                        }
                    ],
                },
            ],
        },
    }

    async with httpx.AsyncClient() as client:
        tasks = [
            _send_webhook(client, webhook, payload)
            for webhook in config.feishu_webhooks
        ]
        await asyncio.gather(*tasks, return_exceptions=True)


async def _send_webhook(
    client: httpx.AsyncClient,
    webhook_url: str,
    payload: dict,
) -> None:
    """Send payload to a single Feishu webhook.

    Args:
        client: HTTP client
        webhook_url: Feishu webhook URL
        payload: Message payload
    """
    try:
        response = await client.post(
            webhook_url,
            json=payload,
            headers={"Content-Type": "application/json; charset=utf-8"},
            timeout=10.0,
        )
        response.raise_for_status()
        logger.info(f"Sent notification to Feishu: {webhook_url[:50]}...")
    except httpx.HTTPError as e:
        logger.error(f"Failed to send to Feishu webhook {webhook_url[:50]}...: {e}")
