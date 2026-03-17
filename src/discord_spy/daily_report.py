"""Daily report generation and sending module."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from itertools import groupby

from pydantic import BaseModel, Field
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIModel
from pydantic_ai.providers.openai import OpenAIProvider

from .config import config
from .database import StoredMessage, get_unreported_messages, mark_as_reported
from .feishu_notifier import send_webhook_payload

logger = logging.getLogger(__name__)

UTC_PLUS_8 = timezone(timedelta(hours=8))


# --- Pydantic models for structured report output ---


class ReportItem(BaseModel):
    """A single highlight in the daily report."""

    title: str = Field(description="简短主题，10字以内")
    summary: str = Field(description="核心内容，2-3句话，提炼可执行洞察")
    importance: str = Field(description="high / medium / low")
    source: str = Field(description="来源，格式: server/channel")
    original_url: str = Field(description="最具代表性的一条消息链接")


class ProductSection(BaseModel):
    """A group of highlights for one product/topic."""

    product_name: str = Field(description="产品或主题名称")
    highlights: list[ReportItem]


class DailyReport(BaseModel):
    """Structured daily report produced by the AI model."""

    sections: list[ProductSection] = Field(
        description="按产品/主题分组的信息板块，每个板块内按重要程度排序"
    )
    statistics: str = Field(
        description="统计概要：消息总数、涉及频道数、重要度分布、一句话社区氛围"
    )


# --- Report generation ---

_IMPORTANCE_EMOJI = {"high": "🔴", "medium": "🟡", "low": "🟢"}


def _create_report_agent() -> Agent[None, DailyReport]:
    """Create the pydantic-ai agent for report generation."""
    api_key = config.report_api_key or config.openai_api_key
    base_url = config.report_base_url or config.openai_base_url

    if base_url:
        model = OpenAIModel(
            config.report_model,
            provider=OpenAIProvider(base_url=base_url, api_key=api_key),
        )
    else:
        model = OpenAIModel(
            config.report_model,
            provider=OpenAIProvider(api_key=api_key),
        )

    today = datetime.now(UTC_PLUS_8).strftime("%Y-%m-%d")

    system_prompt = f"""你是一位资深的社区运营分析师，负责生成 **{today} 社区日报**。

你将收到一批经过初筛的 Discord 社区消息（包含摘要、中文翻译和原始链接）。你的职责是将这些零散信息整理成一份**高信息密度**的结构化日报，帮助产品团队快速掌握社区动态并采取行动。

## 分析目标

{config.report_prompt}

## 输出结构

按**产品/主题**分组输出（sections），每个分组内的条目按重要程度排序。
- 从消息的 server 名、channel 名和内容中识别所属产品
- 如果消息明确关联某个产品就归入该产品分组
- 无法明确归类的消息归入"综合动态"分组
- 每个 highlight 必须附带 original_url（消息链接），这是**必填项**

## 重要程度判定标准

- **high**: 影响多个用户的 bug/故障、用户流失信号、安全问题、竞品重大动态、KOL/大用户的关键反馈
- **medium**: 功能请求/建议、体验问题、有价值的社区观点、产品对比
- **low**: 一般性讨论、已知问题的重复反馈、日常问答

## 信息密度要求

- **这是日报，不是消息转发**。必须提炼、归纳、去重，而非逐条罗列
- title 控制在 10 字以内，一眼看懂主题
- summary 用 2-3 句话提炼核心要点，突出「发生了什么 → 影响是什么 → 建议怎么做」
- 多条消息讨论同一话题时，合并为一条 highlight，注明"N位用户反馈"
- 涉及版本号、错误信息、复现步骤等关键技术细节时保留
- source 使用 "server/channel" 格式；合并条目用主要来源
- original_url 选最详细或最早的那条消息链接

## 统计概要

statistics 字段格式：「共 N 条消息，涉及 M 个频道 | 🔴 高 X 条 🟡 中 Y 条 🟢 低 Z 条 | 一句话社区氛围总结」

## 输出语言

全部使用中文。"""

    return Agent(model, output_type=DailyReport, system_prompt=system_prompt)


async def generate_report(messages: list[StoredMessage]) -> DailyReport:
    """Call the AI model to generate a structured daily report."""
    agent = _create_report_agent()

    # Build message list with all context
    lines = []
    for i, msg in enumerate(messages, 1):
        tags_str = ", ".join(msg.tags) if msg.tags else "无"
        lines.append(
            f"[{i}] server: {msg.server_name} | channel: {msg.channel_name} | 标签: {tags_str}\n"
            f"    摘要: {msg.summary}\n"
            f"    翻译: {msg.translation}\n"
            f"    链接: {msg.jump_url}"
        )

    # Compute basic stats for context
    channels = {f"{m.server_name}/{m.channel_name}" for m in messages}

    prompt = (
        f"以下是过去 24 小时收集到的 {len(messages)} 条 Discord 社区消息"
        f"（涉及 {len(channels)} 个频道）：\n\n"
        + "\n\n".join(lines)
        + "\n\n请生成今日社区日报。"
    )

    result = await agent.run(prompt)
    return result.output


# --- Feishu card builder ---


def build_feishu_report_card(report: DailyReport, title: str) -> dict:
    """Build a Feishu interactive card payload for the daily report."""
    today = datetime.now(UTC_PLUS_8).strftime("%Y-%m-%d")
    elements: list[dict] = []

    # Statistics header
    elements.append({"tag": "markdown", "content": f"**📊 {report.statistics}**"})
    elements.append({"tag": "hr"})

    # Product sections
    for section in report.sections:
        # Section header
        elements.append({
            "tag": "markdown",
            "content": f"## 📦 {section.product_name}",
        })

        for item in section.highlights:
            emoji = _IMPORTANCE_EMOJI.get(item.importance, "⚪")
            block = (
                f"{emoji} **{item.title}**\n"
                f"{item.summary}\n"
                f"📍 {item.source}  ｜  [查看原消息]({item.original_url})"
            )
            elements.append({"tag": "markdown", "content": block})

        elements.append({"tag": "hr"})

    # Remove trailing hr
    if elements and elements[-1].get("tag") == "hr":
        elements.pop()

    return {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": "blue",
                "title": {
                    "tag": "plain_text",
                    "content": f"📋 {title} — {today}",
                },
            },
            "elements": elements,
        },
    }


# --- Main daily report flow ---


async def run_daily_report() -> None:
    """Execute the full daily report pipeline."""
    report_tasks: list[tuple[str, bool, list[str]]] = [
        ("Tipsy 社区日报", True, config.feishu_tipsy_webhooks),
        ("Discord 社区日报", False, config.feishu_webhooks),
    ]

    for title, is_tipsy, webhooks in report_tasks:
        if not webhooks:
            logger.info(f"Skipping {title}: no webhooks configured")
            continue

        messages = await get_unreported_messages(is_tipsy)
        if not messages:
            logger.info(f"Skipping {title}: no unreported messages")
            continue

        logger.info(f"Generating {title} with {len(messages)} messages...")

        try:
            report = await generate_report(messages)
        except Exception as e:
            logger.error(f"Failed to generate {title}: {e}", exc_info=True)
            continue

        card = build_feishu_report_card(report, title)

        # Send to all target webhooks
        send_tasks = [send_webhook_payload(webhook, card) for webhook in webhooks]
        await asyncio.gather(*send_tasks, return_exceptions=True)

        # Mark as reported
        ids = [m.id for m in messages]
        await mark_as_reported(ids)
        logger.info(f"{title} sent successfully — {len(ids)} messages marked as reported")
