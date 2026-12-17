"""In-process scheduler for daily 7 AM JobPilot pipeline and 15-minute inbox polling."""

from __future__ import annotations

from typing import Callable

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.config import logger


def create_scheduler(
    daily_pipeline_fn: Callable[[], None] | None = None,
    inbox_poll_fn: Callable[[], None] | None = None,
) -> BackgroundScheduler:
    """Create and return a configured APScheduler instance with daily 7 AM job and 15-min inbox poll."""
    scheduler = BackgroundScheduler()

    if daily_pipeline_fn is not None:
        scheduler.add_job(
            daily_pipeline_fn,
            trigger=CronTrigger(hour=7, minute=0),
            id="daily_7am_pipeline",
            replace_existing=True,
        )

    if inbox_poll_fn is not None:
        scheduler.add_job(
            inbox_poll_fn,
            trigger=IntervalTrigger(minutes=15),
            id="inbox_15m_watcher",
            replace_existing=True,
        )

    logger.debug("APScheduler configured with jobs: %s", [j.id for j in scheduler.get_jobs()])
    return scheduler
