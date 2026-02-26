"""Feishu webhook notification module."""

import asyncio
import logging

import httpx

from .config import config

logger = logging.getLogger(__name__)


async def send_to_feishu(
    title: str,
    summary: str,
    message_url: str,
) -> None:
    """Send notification to all configured Feishu webhooks.

    Args:
        title: Message title (e.g., server/channel name)
        summary: AI-generated summary
        message_url: Discord message jump URL
    """
    payload = {
        "msg_type": "post",
        "content": {
            "post": {
                "zh_cn": {
                    "title": f"🔔 {title}",
                    "content": [
                        [{"tag": "text", "text": f"【概述】{summary}"}],
                        [{"tag": "a", "text": "📎 查看原消息", "href": message_url}],
                    ],
                }
            }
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
