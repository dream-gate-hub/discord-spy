"""Daily report generation and sending module."""

import asyncio
import json
import logging
import re
from dataclasses import asdict, dataclass
from datetime import date, datetime, time as datetime_time, timedelta, timezone
from pathlib import Path
from time import monotonic

from pydantic import BaseModel, Field, field_validator
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIModel
from pydantic_ai.providers.openai import OpenAIProvider

from .config import config
from .database import StoredMessage, get_messages_for_report, mark_as_reported
from .feishu_notifier import WebhookSendResult, send_webhook_payload

logger = logging.getLogger(__name__)

UTC_PLUS_8 = timezone(timedelta(hours=8))


@dataclass(frozen=True)
class ReportWindow:
    """The 24-hour window covered by one scheduled daily report."""

    report_date: date
    start_local: datetime
    end_local: datetime
    start_utc: datetime
    end_utc: datetime


def build_report_window(report_date: date) -> ReportWindow:
    """Build the scheduled report window ending on report_date at REPORT_HOUR."""
    end_local = datetime.combine(
        report_date,
        datetime_time(hour=config.report_hour),
        tzinfo=UTC_PLUS_8,
    )
    start_local = end_local - timedelta(days=1)
    return ReportWindow(
        report_date=report_date,
        start_local=start_local,
        end_local=end_local,
        start_utc=start_local.astimezone(timezone.utc),
        end_utc=end_local.astimezone(timezone.utc),
    )


def _format_sqlite_utc(value: datetime) -> str:
    """Format an aware datetime the same way SQLite CURRENT_TIMESTAMP stores it."""
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _format_local(value: datetime) -> str:
    """Format a local report-window timestamp for logs."""
    return value.isoformat(timespec="seconds")


def _report_output_dir() -> Path:
    """Return the directory used to persist generated reports and failed deliveries."""
    if config.report_output_dir:
        return Path(config.report_output_dir)
    return Path(config.db_path).expanduser().parent / "reports"


def _safe_slug(value: str) -> str:
    """Build a filesystem-safe name fragment."""
    slug = re.sub(r"[^A-Za-z0-9_.-]+", "-", value).strip("-")
    return slug or "report"


def _payload_size_bytes(payload: dict) -> int:
    """Estimate the JSON payload size sent to Feishu."""
    return len(json.dumps(payload, ensure_ascii=True).encode("utf-8"))


def _report_window_metadata(report_window: ReportWindow | None) -> dict | None:
    if report_window is None:
        return None
    return {
        "report_date": report_window.report_date.isoformat(),
        "start_local": report_window.start_local.isoformat(),
        "end_local": report_window.end_local.isoformat(),
        "start_utc": _format_sqlite_utc(report_window.start_utc),
        "end_utc": _format_sqlite_utc(report_window.end_utc),
    }


@dataclass(frozen=True)
class ReportFiles:
    """Files written for one generated report."""

    json_path: Path
    markdown_path: Path


def _render_report_markdown(
    title: str,
    report: "DailyReport",
    messages: list[StoredMessage],
    report_date: date | None,
    report_window: ReportWindow | None,
) -> str:
    """Render a generated report as a readable local Markdown file."""
    lines = [
        f"# {title}",
        "",
        f"- Report date: {report_date.isoformat() if report_date else 'all-unreported'}",
        f"- Message count: {len(messages)}",
    ]
    if report_window:
        lines.extend([
            f"- Local window: {_format_local(report_window.start_local)} ~ {_format_local(report_window.end_local)}",
            f"- UTC window: {_format_sqlite_utc(report_window.start_utc)} ~ {_format_sqlite_utc(report_window.end_utc)}",
        ])
    lines.extend(["", f"**Statistics:** {report.statistics}", ""])

    for section in report.sections:
        lines.extend([f"## {section.product_name}", ""])
        for item in section.highlights:
            emoji = _IMPORTANCE_EMOJI.get(item.importance, "⚪")
            lines.extend([
                f"### {emoji} {item.title}",
                "",
                item.summary,
                "",
                f"- Importance: {item.importance}",
                f"- Source: {item.source}",
                f"- Original URL: {item.original_url}",
                "",
            ])

    return "\n".join(lines).rstrip() + "\n"


def _persist_report_files(
    *,
    title: str,
    report: "DailyReport",
    card: dict,
    messages: list[StoredMessage],
    report_date: date | None,
    report_window: ReportWindow | None,
    reason: str,
    delivery_results: list[WebhookSendResult] | None = None,
) -> ReportFiles:
    """Persist a generated report and the exact Feishu payload locally."""
    report_day = report_date.isoformat() if report_date else "all-unreported"
    output_dir = _report_output_dir() / report_day
    output_dir.mkdir(parents=True, exist_ok=True)

    saved_at = datetime.now(UTC_PLUS_8).strftime("%Y%m%dT%H%M%S%z")
    stem = f"{saved_at}_{_safe_slug(title)}_{_safe_slug(reason)}"
    json_path = output_dir / f"{stem}.json"
    markdown_path = output_dir / f"{stem}.md"

    payload = {
        "saved_at": datetime.now(UTC_PLUS_8).isoformat(timespec="seconds"),
        "reason": reason,
        "title": title,
        "report_date": report_date.isoformat() if report_date else None,
        "report_window": _report_window_metadata(report_window),
        "message_count": len(messages),
        "message_ids": [message.id for message in messages],
        "messages": [asdict(message) for message in messages],
        "report": report.model_dump(mode="json"),
        "feishu_payload_size_bytes": _payload_size_bytes(card),
        "feishu_payload": card,
        "delivery_results": [
            asdict(result) for result in delivery_results
        ] if delivery_results is not None else None,
    }

    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    markdown_path.write_text(
        _render_report_markdown(title, report, messages, report_date, report_window),
        encoding="utf-8",
    )
    logger.info(
        "Saved %s report files: json=%s markdown=%s",
        title,
        json_path,
        markdown_path,
    )
    return ReportFiles(json_path=json_path, markdown_path=markdown_path)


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

    @field_validator("highlights", mode="before")
    @classmethod
    def _normalize_highlights(cls, value: object) -> object:
        """Accept common model variants such as {"item": [...]}."""
        if isinstance(value, dict):
            for key in ("items", "item", "highlights", "highlight"):
                if key in value:
                    nested = value[key]
                    return nested if isinstance(nested, list) else [nested]
        return value


class DailyReport(BaseModel):
    """Structured daily report produced by the AI model."""

    sections: list[ProductSection] = Field(
        description="按产品/主题分组的信息板块，每个板块内按重要程度排序"
    )
    statistics: str = Field(
        description="统计概要：消息总数、涉及频道数、重要度分布、一句话社区氛围"
    )

    @field_validator("sections", mode="before")
    @classmethod
    def _normalize_sections(cls, value: object) -> object:
        """Accept common model variants such as {"item": [...]}."""
        if isinstance(value, dict):
            for key in ("items", "item", "sections", "section"):
                if key in value:
                    nested = value[key]
                    return nested if isinstance(nested, list) else [nested]
        return value


# --- Report generation ---

_IMPORTANCE_EMOJI = {"high": "🔴", "medium": "🟡", "low": "🟢"}


def _create_report_agent(report_date: date | None = None) -> Agent[None, DailyReport]:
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

    report_day = report_date or datetime.now(UTC_PLUS_8).date()
    today = report_day.strftime("%Y-%m-%d")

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


async def generate_report(
    messages: list[StoredMessage],
    *,
    title: str,
    report_date: date | None = None,
    report_window: ReportWindow | None = None,
) -> DailyReport:
    """Call the AI model to generate a structured daily report."""
    agent = _create_report_agent(report_date)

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
    ids = [m.id for m in messages]
    created_at_values = [m.created_at for m in messages]

    if report_window:
        window_text = (
            f"{_format_local(report_window.start_local)} 至 "
            f"{_format_local(report_window.end_local)}"
        )
        prompt_prefix = (
            f"以下是 {window_text}（UTC+8）日报窗口内收集到的 "
            f"{len(messages)} 条 Discord 社区消息"
        )
    else:
        prompt_prefix = f"以下是过去 24 小时收集到的 {len(messages)} 条 Discord 社区消息"

    prompt = (
        prompt_prefix + f"（涉及 {len(channels)} 个频道）：\n\n"
        + "\n\n".join(lines)
        + "\n\n请生成今日社区日报。"
    )

    logger.info(
        "Calling report model for %s: model=%s messages=%d channels=%d "
        "prompt_chars=%d id_range=%s..%s created_at_range=%s..%s stream=%s",
        title,
        config.report_model,
        len(messages),
        len(channels),
        len(prompt),
        min(ids),
        max(ids),
        min(created_at_values),
        max(created_at_values),
        config.report_stream,
    )

    started = monotonic()
    try:
        if config.report_stream:
            report: DailyReport | None = None
            partial_count = 0
            first_output_seconds: float | None = None
            async with agent.run_stream(prompt) as stream:
                async for partial in stream.stream_output(
                    debounce_by=config.report_stream_debounce,
                ):
                    report = partial
                    partial_count += 1
                    elapsed = monotonic() - started
                    if first_output_seconds is None:
                        first_output_seconds = elapsed
                        logger.info(
                            "Report model stream started for %s after %.1fs",
                            title,
                            elapsed,
                        )
                    elif partial_count % 10 == 0:
                        logger.info(
                            "Report model stream progress for %s: partial_outputs=%d elapsed=%.1fs",
                            title,
                            partial_count,
                            elapsed,
                        )

                if report is None:
                    report = await stream.get_output()

            logger.info(
                "Report model stream finished for %s: partial_outputs=%d first_output=%.1fs",
                title,
                partial_count,
                first_output_seconds if first_output_seconds is not None else -1,
            )
        else:
            result = await agent.run(prompt)
            report = result.output
    except Exception:
        elapsed = monotonic() - started
        logger.exception(
            "Report model failed for %s after %.1fs: model=%s messages=%d",
            title,
            elapsed,
            config.report_model,
            len(messages),
        )
        raise

    elapsed = monotonic() - started
    highlight_count = sum(len(section.highlights) for section in report.sections)
    statistics = report.statistics.replace("\n", " ")
    if len(statistics) > 180:
        statistics = statistics[:177] + "..."
    logger.info(
        "Report model completed for %s in %.1fs: sections=%d highlights=%d statistics=%s",
        title,
        elapsed,
        len(report.sections),
        highlight_count,
        statistics,
    )
    return report


def _message_chunks(
    messages: list[StoredMessage],
    batch_size: int,
) -> list[list[StoredMessage]]:
    """Split messages into stable batches for large report jobs."""
    return [
        messages[index:index + batch_size]
        for index in range(0, len(messages), batch_size)
    ]


def _merge_partial_reports(
    reports: list[DailyReport],
    messages: list[StoredMessage],
) -> DailyReport:
    """Merge batch reports without another model call."""
    sections_by_name: dict[str, ProductSection] = {}
    for report in reports:
        for section in report.sections:
            existing = sections_by_name.get(section.product_name)
            if existing is None:
                sections_by_name[section.product_name] = ProductSection(
                    product_name=section.product_name,
                    highlights=list(section.highlights),
                )
            else:
                existing.highlights.extend(section.highlights)

    sections = list(sections_by_name.values())
    highlight_count = sum(len(section.highlights) for section in sections)
    importance_counts = {"high": 0, "medium": 0, "low": 0}
    for section in sections:
        for item in section.highlights:
            importance = item.importance.casefold()
            if importance in importance_counts:
                importance_counts[importance] += 1

    channels = {f"{message.server_name}/{message.channel_name}" for message in messages}
    statistics = (
        f"共 {len(messages)} 条消息，涉及 {len(channels)} 个频道 | "
        f"分 {len(reports)} 批生成并合并 {highlight_count} 条重点 | "
        f"🔴 高 {importance_counts['high']} 条 "
        f"🟡 中 {importance_counts['medium']} 条 "
        f"🟢 低 {importance_counts['low']} 条"
    )

    return DailyReport(sections=sections, statistics=statistics)


async def generate_report_for_messages(
    messages: list[StoredMessage],
    *,
    title: str,
    report_date: date | None = None,
    report_window: ReportWindow | None = None,
) -> DailyReport:
    """Generate one report, splitting large message sets into model-sized batches."""
    batch_size = config.report_batch_size
    if not batch_size or len(messages) <= batch_size:
        return await generate_report(
            messages,
            title=title,
            report_date=report_date,
            report_window=report_window,
        )

    batches = _message_chunks(messages, batch_size)
    logger.info(
        "%s has %d messages; generating %d partial report batch(es) with batch_size=%d",
        title,
        len(messages),
        len(batches),
        batch_size,
    )

    reports: list[DailyReport] = []
    for index, batch in enumerate(batches, 1):
        batch_title = f"{title} batch {index}/{len(batches)}"
        reports.append(
            await generate_report(
                batch,
                title=batch_title,
                report_date=report_date,
                report_window=report_window,
            )
        )

    merged = _merge_partial_reports(reports, messages)
    logger.info(
        "%s merged %d partial report batch(es): sections=%d highlights=%d",
        title,
        len(reports),
        len(merged.sections),
        sum(len(section.highlights) for section in merged.sections),
    )
    return merged


# --- Feishu card builder ---


def build_feishu_report_card(
    report: DailyReport,
    title: str,
    report_date: date | None = None,
) -> dict:
    """Build a Feishu interactive card payload for the daily report."""
    report_day = report_date or datetime.now(UTC_PLUS_8).date()
    today = report_day.strftime("%Y-%m-%d")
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


def build_feishu_local_file_notice_card(
    *,
    title: str,
    report_date: date | None,
    report_window: ReportWindow | None,
    files: ReportFiles,
    message_count: int,
    payload_size_bytes: int,
    reason: str,
) -> dict:
    """Build a compact card that points operators to a locally saved report."""
    report_day = report_date.isoformat() if report_date else "all-unreported"
    window_line = ""
    if report_window:
        window_line = (
            f"\n**窗口:** {_format_local(report_window.start_local)} ~ "
            f"{_format_local(report_window.end_local)} UTC+8"
        )

    return {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": "yellow",
                "title": {
                    "tag": "plain_text",
                    "content": f"📋 {title} 已保存到本地",
                },
            },
            "elements": [
                {
                    "tag": "markdown",
                    "content": (
                        f"**日期:** {report_day}{window_line}\n"
                        f"**原因:** {reason}\n"
                        f"**消息数:** {message_count}\n"
                        f"**原始卡片大小:** {payload_size_bytes} bytes\n"
                        f"**Markdown:** `{files.markdown_path}`\n"
                        f"**JSON:** `{files.json_path}`"
                    ),
                }
            ],
        },
    }


async def _send_card_to_webhooks(
    *,
    title: str,
    card: dict,
    webhooks: list[str],
) -> list[WebhookSendResult]:
    """Send one card to every configured webhook and log an aggregate summary."""
    logger.info(f"Sending {title} to {len(webhooks)} Feishu webhook(s)...")
    raw_results = await asyncio.gather(
        *(send_webhook_payload(webhook, card) for webhook in webhooks),
        return_exceptions=True,
    )

    results: list[WebhookSendResult] = []
    for result in raw_results:
        if isinstance(result, WebhookSendResult):
            results.append(result)
        elif isinstance(result, Exception):
            logger.error("Unexpected webhook send exception for %s: %s", title, result)
            results.append(
                WebhookSendResult(
                    webhook_preview="unknown",
                    success=False,
                    elapsed_seconds=0.0,
                    error=str(result),
                )
            )

    success_count = sum(1 for result in results if result.success)
    timeout_count = sum(1 for result in results if result.timed_out)
    error_count = len(results) - success_count
    logger.info(
        "Feishu delivery summary for %s: success=%d error=%d timeout=%d",
        title,
        success_count,
        error_count,
        timeout_count,
    )
    return results


def _delivery_has_payload_size_error(results: list[WebhookSendResult]) -> bool:
    """Return True when Feishu likely rejected the card because it is too large."""
    markers = ("too large", "too long", "exceed", "limit", "size", "length")
    for result in results:
        if result.success:
            continue
        if result.status_code == 413:
            return True
        text = f"{result.error} {result.response_text}".casefold()
        if result.status_code == 400 and any(marker in text for marker in markers):
            return True
    return False


async def _deliver_report(
    *,
    title: str,
    report: DailyReport,
    card: dict,
    messages: list[StoredMessage],
    report_date: date | None,
    report_window: ReportWindow | None,
    webhooks: list[str],
) -> bool:
    """Deliver a report, falling back to local files when needed."""
    payload_size = _payload_size_bytes(card)
    files = _persist_report_files(
        title=title,
        report=report,
        card=card,
        messages=messages,
        report_date=report_date,
        report_window=report_window,
        reason="archive",
    )

    max_payload = config.feishu_payload_max_bytes
    if max_payload and payload_size > max_payload:
        reason = f"Feishu payload exceeds configured limit ({payload_size} > {max_payload} bytes)"
        logger.warning(
            "%s payload is too large; full report saved locally and compact notice will be sent: %s",
            title,
            reason,
        )
        notice_card = build_feishu_local_file_notice_card(
            title=title,
            report_date=report_date,
            report_window=report_window,
            files=files,
            message_count=len(messages),
            payload_size_bytes=payload_size,
            reason=reason,
        )
        results = await _send_card_to_webhooks(
            title=f"{title} local-file notice",
            card=notice_card,
            webhooks=webhooks,
        )
        if all(result.success for result in results):
            logger.info(
                "%s delivered as local-file notice; full report is persisted at %s",
                title,
                files.markdown_path,
            )
            return True

        _persist_report_files(
            title=title,
            report=report,
            card=notice_card,
            messages=messages,
            report_date=report_date,
            report_window=report_window,
            reason="local-file-notice-failed",
            delivery_results=results,
        )
        return False

    results = await _send_card_to_webhooks(title=title, card=card, webhooks=webhooks)
    if all(result.success for result in results):
        return True

    if _delivery_has_payload_size_error(results):
        reason = "Feishu rejected the full report payload as too large"
        logger.warning(
            "%s appears too large for Feishu; full report was saved locally and compact notice will be sent",
            title,
        )
        notice_card = build_feishu_local_file_notice_card(
            title=title,
            report_date=report_date,
            report_window=report_window,
            files=files,
            message_count=len(messages),
            payload_size_bytes=payload_size,
            reason=reason,
        )
        notice_results = await _send_card_to_webhooks(
            title=f"{title} local-file notice",
            card=notice_card,
            webhooks=webhooks,
        )
        if all(result.success for result in notice_results):
            logger.info(
                "%s delivered as local-file notice after Feishu size rejection; full report is persisted at %s",
                title,
                files.markdown_path,
            )
            return True

        _persist_report_files(
            title=title,
            report=report,
            card=notice_card,
            messages=messages,
            report_date=report_date,
            report_window=report_window,
            reason="size-rejection-notice-failed",
            delivery_results=notice_results,
        )
        return False

    _persist_report_files(
        title=title,
        report=report,
        card=card,
        messages=messages,
        report_date=report_date,
        report_window=report_window,
        reason="webhook-failed",
        delivery_results=results,
    )
    return False


# --- Main daily report flow ---


async def run_daily_report(
    *,
    report_date: date | None = None,
    include_reported: bool = False,
) -> bool:
    """Execute the full daily report pipeline."""
    if include_reported and report_date is None:
        raise ValueError("include_reported requires report_date to avoid resending all history")

    completed_successfully = True
    report_window = build_report_window(report_date) if report_date else None
    if report_window:
        logger.info(
            "Daily report limited to report_date=%s local_window=%s..%s utc_window=%s..%s "
            "include_reported=%s",
            report_window.report_date.isoformat(),
            _format_local(report_window.start_local),
            _format_local(report_window.end_local),
            _format_sqlite_utc(report_window.start_utc),
            _format_sqlite_utc(report_window.end_utc),
            include_reported,
        )
    else:
        logger.info("Daily report running for all currently unreported messages")

    report_tasks: list[tuple[str, bool, list[str]]] = [
        ("Tipsy 社区日报", True, config.feishu_tipsy_webhooks),
        ("Discord 社区日报", False, config.feishu_webhooks),
    ]

    for title, is_tipsy, webhooks in report_tasks:
        if not webhooks:
            logger.info(f"Skipping {title}: no webhooks configured")
            continue

        messages = await get_messages_for_report(
            is_tipsy,
            created_at_start=report_window.start_utc if report_window else None,
            created_at_end=report_window.end_utc if report_window else None,
            include_reported=include_reported,
        )
        if not messages:
            logger.info(f"Skipping {title}: no messages matched report filters")
            continue

        logger.info(f"Generating {title} with {len(messages)} messages...")

        try:
            report = await generate_report_for_messages(
                messages,
                title=title,
                report_date=report_date,
                report_window=report_window,
            )
        except Exception as e:
            logger.error(f"Failed to generate {title}: {e}", exc_info=True)
            completed_successfully = False
            continue

        card = build_feishu_report_card(report, title, report_date)

        delivered = await _deliver_report(
            title=title,
            report=report,
            card=card,
            messages=messages,
            report_date=report_date,
            report_window=report_window,
            webhooks=webhooks,
        )
        if not delivered:
            logger.error(
                "%s was not delivered to all webhooks; messages remain unreported for retry",
                title,
            )
            completed_successfully = False
            continue

        # Mark as reported
        ids = [m.id for m in messages]
        await mark_as_reported(ids)
        logger.info(f"{title} delivered successfully — {len(ids)} messages marked as reported")

    return completed_successfully
