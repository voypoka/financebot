from __future__ import annotations

from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from .config import Config
from .excel_store import ExcelStore
from .reports import build_daily_summary, build_weekly_summary


def setup_scheduler(config: Config, bot, store: ExcelStore) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=config.tz)

    async def send_daily():
        now = datetime.now(tz=config.tz)
        text = build_daily_summary(store, now, config.tz)
        await bot.send_message(chat_id=config.admin_chat_id, text=f"Дневной отчет:\n{text}")

    async def send_weekly():
        now = datetime.now(tz=config.tz)
        text = build_weekly_summary(store, now, config.tz)
        await bot.send_message(chat_id=config.admin_chat_id, text=f"Недельный отчет:\n{text}")

    scheduler.add_job(
        send_daily,
        trigger="cron",
        hour=config.daily_hour,
        minute=config.daily_minute,
    )

    scheduler.add_job(
        send_weekly,
        trigger="cron",
        day_of_week=config.weekly_day,
        hour=config.weekly_hour,
        minute=config.weekly_minute,
    )

    return scheduler
