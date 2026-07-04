"""Main entry point for Discord Spy."""

import argparse
import asyncio
import logging
import os
import signal
import sys
from datetime import date

from .ai_filter import create_filter_agent, filter_message
from .config import config
from .database import init_db, save_message
from .discord_client import run_client
from .feishu_notifier import is_tipsy_message
from .scheduler import run_scheduler

logger = logging.getLogger(__name__)


def _configure_logging() -> None:
    """Configure process logging once."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )


def _parse_date(value: str) -> date:
    """Parse a YYYY-MM-DD date for a daily report run."""
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("date must use YYYY-MM-DD format") from exc


def _build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser."""
    parser = argparse.ArgumentParser(prog="discord-spy")
    subparsers = parser.add_subparsers(dest="command")

    report_parser = subparsers.add_parser(
        "run-report",
        help="run one daily report job without starting the Discord listener",
    )
    target = report_parser.add_mutually_exclusive_group(required=True)
    target.add_argument(
        "--date",
        type=_parse_date,
        help="UTC+8 report date to run, e.g. 2026-07-04",
    )
    target.add_argument(
        "--all-unreported",
        action="store_true",
        help="run the legacy behavior over every currently unreported message",
    )
    report_parser.add_argument(
        "--include-reported",
        action="store_true",
        help="include already reported messages for the selected --date window",
    )
    report_parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="optional timeout in seconds for the manual report run",
    )

    return parser


async def handle_message(
    content: str,
    author: str,
    channel_name: str,
    server_name: str,
    jump_url: str,
) -> None:
    """Handle an incoming Discord message.

    Args:
        content: Message content
        author: Message author
        channel_name: Channel name
        server_name: Server name
        jump_url: Message URL
    """
    # Create AI filter agent
    agent = create_filter_agent()

    # Filter the message
    try:
        result = await filter_message(
            agent,
            content,
            author,
            channel_name,
            server_name,
        )
    except Exception as e:
        logger.error(f"AI filter error: {e}")
        return

    logger.info(
        f"Filter result: matched={result.matched}, summary={result.summary[:50]}..."
    )

    # Save to database if matched (daily report will send later)
    if result.matched:
        tipsy = is_tipsy_message(server_name, channel_name)
        await save_message(
            server_name=server_name,
            channel_name=channel_name,
            author=author,
            content=content,
            jump_url=jump_url,
            summary=result.summary,
            translation=result.translation,
            tags=result.tags,
            is_tipsy=tipsy,
        )
        logger.info(f"Message from {author} saved to database (is_tipsy={tipsy})")


async def _run_manual_report(args: argparse.Namespace) -> None:
    """Run one report from the CLI."""
    from .daily_report import run_daily_report

    errors = config.validate_report()
    if args.include_reported and args.date is None:
        errors.append("--include-reported requires --date")
    if errors:
        for error in errors:
            logger.error(f"Config error: {error}")
        sys.exit(1)

    os.makedirs(os.path.dirname(config.db_path) or ".", exist_ok=True)
    await init_db(config.db_path)

    if args.date:
        logger.info(
            "Running manual daily report for report_date=%s include_reported=%s",
            args.date.isoformat(),
            args.include_reported,
        )
    else:
        logger.info("Running manual daily report for all currently unreported messages")

    report_coro = run_daily_report(
        report_date=args.date,
        include_reported=args.include_reported,
    )
    try:
        if args.timeout:
            completed_successfully = await asyncio.wait_for(
                report_coro,
                timeout=args.timeout,
            )
        else:
            completed_successfully = await report_coro
    except TimeoutError:
        logger.error("Manual daily report timed out after %.1f seconds", args.timeout)
        sys.exit(1)

    if not completed_successfully:
        logger.error("Manual daily report finished with errors")
        sys.exit(1)


def _run_service() -> None:
    """Run the long-lived Discord listener and scheduler."""
    # Validate configuration
    errors = config.validate_service()
    if errors:
        for error in errors:
            logger.error(f"Config error: {error}")
        sys.exit(1)

    logger.info("Starting Discord Spy...")
    logger.info(f"Watching {len(config.discord_channels)} channel(s)")
    logger.info(f"Using {len(config.discord_tokens)} token(s)")
    logger.info(f"Sending to {len(config.feishu_webhooks)} Feishu webhook(s)")
    if config.feishu_tipsy_webhooks:
        logger.info(
            f"Tipsy routing enabled: {len(config.feishu_tipsy_webhooks)} webhook(s)"
        )
    logger.info(f"Daily report at {config.report_hour:02d}:00 UTC+8")

    # Handle graceful shutdown
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def signal_handler() -> None:
        logger.info("Shutting down...")
        loop.stop()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, signal_handler)

    async def _run() -> None:
        # Ensure data directory exists and init database
        os.makedirs(os.path.dirname(config.db_path) or ".", exist_ok=True)
        await init_db(config.db_path)

        # Run Discord client and scheduler concurrently
        await asyncio.gather(
            run_client(handle_message),
            run_scheduler(),
        )

    try:
        loop.run_until_complete(_run())
    except KeyboardInterrupt:
        logger.info("Interrupted")
    finally:
        loop.close()


def main() -> None:
    """Main entry point."""
    _configure_logging()
    parser = _build_parser()
    args = parser.parse_args()

    if args.command == "run-report":
        asyncio.run(_run_manual_report(args))
        return

    _run_service()


if __name__ == "__main__":
    main()
