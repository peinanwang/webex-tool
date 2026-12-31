"""Background housekeeping inside the listener, run by APScheduler (a timer library).

- Retention: delete live messages older than RETENTION_DAYS (default 7) and messages fetched on demand
  from Webex older than FETCHED_TTL_HOURS (default 24), at startup and then every hour.
  (The 23:59 end-of-day summary was removed in D-23: summaries are made when the user asks.)
"""

from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from shared import config, db
from shared.log import log


def _utc(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def prune_old_messages() -> int:
    """Delete live messages older than RETENTION_DAYS and fetched ones older than FETCHED_TTL_HOURS."""
    now = datetime.now(timezone.utc)
    removed = 0
    if config.RETENTION_DAYS > 0:
        removed += db.delete_messages_before(_utc(now - timedelta(days=config.RETENTION_DAYS)))
    if config.FETCHED_TTL_HOURS > 0:
        removed += db.delete_fetched_before(_utc(now - timedelta(hours=config.FETCHED_TTL_HOURS)))
    if removed:
        log(f"[retention] deleted {removed} old messages")
    return removed


def start() -> BackgroundScheduler | None:
    if config.RETENTION_DAYS <= 0 and config.FETCHED_TTL_HOURS <= 0:
        return None
    scheduler = BackgroundScheduler()
    scheduler.add_job(prune_old_messages, id="retention_now")  # once, right away
    scheduler.add_job(prune_old_messages, IntervalTrigger(hours=1), id="retention_hourly", coalesce=True)
    scheduler.start()
    return scheduler
