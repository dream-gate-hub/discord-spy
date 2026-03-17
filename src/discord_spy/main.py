"""Main entry point for Discord Spy."""

import asyncio
import logging
import os
import signal
import sys

from .ai_filter import create_filter_agent, filter_message
from .config import config
from .database import init_db, save_message
from .discord_client import run_client
from .feishu_notifier import is_tipsy_message
from .scheduler import run_scheduler

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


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


def main() -> None:
    """Main entry point."""
    # Validate configuration
    errors = config.validate()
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


if __name__ == "__main__":
    main()
