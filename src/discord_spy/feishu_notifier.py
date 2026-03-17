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
    server_name: str,
    channel_name: str,
) -> None:
    """Send notification to all configured Feishu webhooks.

    Args:
        title: Message title (e.g., server/channel name)
        summary: AI-generated summary
        translation: AI-generated translation
        original_text: The original message text
        tags: List of tags associated with the message
        message_url: Discord message jump URL
        server_name: Discord server name
        channel_name: Discord channel name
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

    target_webhooks = _select_webhooks(server_name, channel_name)
    if not target_webhooks:
        logger.warning("No Feishu webhook configured for this message")
        return

    async with httpx.AsyncClient() as client:
        tasks = [_send_webhook(client, webhook, payload) for webhook in target_webhooks]
        await asyncio.gather(*tasks, return_exceptions=True)


def is_tipsy_message(server_name: str, channel_name: str) -> bool:
    """Check if a message belongs to the tipsy product based on server/channel name."""
    target_text = f"{server_name}/{channel_name}".casefold()
    return "tipsy" in target_text


def _select_webhooks(server_name: str, channel_name: str) -> list[str]:
    """Pick webhook targets based on server/channel routing rules."""
    if is_tipsy_message(server_name, channel_name) and config.feishu_tipsy_webhooks:
        logger.info("Routing tipsy message to FEISHU_TIPSY_WEBHOOKS")
        return config.feishu_tipsy_webhooks

    return config.feishu_webhooks


async def send_webhook_payload(webhook_url: str, payload: dict) -> None:
    """Send a pre-built payload to a single Feishu webhook."""
    async with httpx.AsyncClient() as client:
        await _send_webhook(client, webhook_url, payload)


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
