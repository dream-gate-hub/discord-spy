"""Simple asyncio-based scheduler for daily reports."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from .config import config

logger = logging.getLogger(__name__)

# UTC+8 timezone
UTC_PLUS_8 = timezone(timedelta(hours=8))


def _seconds_until_next_run() -> float:
    """Calculate seconds until the next scheduled report time (UTC+8)."""
    now = datetime.now(UTC_PLUS_8)
    target = now.replace(hour=config.report_hour, minute=0, second=0, microsecond=0)

    # If we've already passed today's target time, schedule for tomorrow
    if now >= target:
        target += timedelta(days=1)

    delta = (target - now).total_seconds()
    logger.info(
        f"Next daily report scheduled at {target.isoformat()} "
        f"({delta:.0f} seconds from now)"
    )
    return delta


async def run_scheduler() -> None:
    """Run the daily report scheduler loop."""
    from .daily_report import run_daily_report

    logger.info(f"Scheduler started — daily report at {config.report_hour:02d}:00 UTC+8")

    while True:
        delay = _seconds_until_next_run()
        await asyncio.sleep(delay)

        logger.info("Triggering daily report...")
        try:
            report_date = datetime.now(UTC_PLUS_8).date()
            await run_daily_report(report_date=report_date)
        except Exception as e:
            logger.error(f"Daily report failed: {e}", exc_info=True)
