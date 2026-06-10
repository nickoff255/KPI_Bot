from __future__ import annotations

import logging
from datetime import datetime

from aiogram import Bot
from aiogram.types import FSInputFile
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from config import settings
from database import db
from reports import create_excel_report, month_range

logger = logging.getLogger(__name__)


async def send_monthly_report(bot: Bot) -> None:
    now = datetime.now(settings.timezone)
    date_from, date_to = month_range(now.year, now.month)
    records = await db.get_records_between(date_from, date_to)
    admins = await db.list_admins()

    if not admins:
        logger.warning("Автоматичний звіт не надіслано: немає активних адміністраторів")
        return

    if records:
        report_path = create_excel_report(records, f"monthly-{now.year}-{now.month:02d}")
        for admin in admins:
            await bot.send_document(
                chat_id=int(admin["telegram_id"]),
                document=FSInputFile(report_path),
                caption=f"📊 Автоматичний місячний звіт за {now.year}-{now.month:02d}",
            )
    else:
        for admin in admins:
            await bot.send_message(
                chat_id=int(admin["telegram_id"]),
                text=f"📊 За {now.year}-{now.month:02d} немає записів для місячного звіту.",
            )


def setup_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=settings.timezone)
    scheduler.add_job(
        send_monthly_report,
        CronTrigger(day="last", hour=20, minute=0, timezone=settings.timezone),
        args=[bot],
        id="monthly_report",
        replace_existing=True,
        misfire_grace_time=3600,
    )
    scheduler.start()
    logger.info("Планувальник запущено: місячний звіт в останній день місяця о 20:00")
    return scheduler
