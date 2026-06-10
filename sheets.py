from __future__ import annotations

import asyncio
import logging
from typing import Any

import gspread
from gspread.exceptions import SpreadsheetNotFound, WorksheetNotFound

from config import settings

logger = logging.getLogger(__name__)

DATA_WORKSHEET = "Дані"
LOGS_WORKSHEET = "Журнал"

DATA_HEADERS = [
    "Дата",
    "Номер проєкту",
    "Кількість панелей",
    "Тип кріплення",
    "Працівники",
    "Автор",
    "Час створення",
]

LOG_HEADERS = ["Дата", "Користувач", "Дія", "Старе значення", "Нове значення"]


class GoogleSheetsService:
    def __init__(self) -> None:
        self._spreadsheet: Any | None = None
        self._data_ws: Any | None = None
        self._logs_ws: Any | None = None
        self._lock = asyncio.Lock()

    def _connect_sync(self) -> None:
        client = gspread.service_account(filename=str(settings.google_credentials))
        try:
            spreadsheet = client.open(settings.google_sheet_name)
        except SpreadsheetNotFound:
            spreadsheet = client.create(settings.google_sheet_name)
            logger.info("Створено Google Sheet з назвою %s", settings.google_sheet_name)

        self._spreadsheet = spreadsheet
        self._data_ws = self._get_or_create_worksheet(spreadsheet, DATA_WORKSHEET, DATA_HEADERS, rows=1000, cols=10)
        self._logs_ws = self._get_or_create_worksheet(spreadsheet, LOGS_WORKSHEET, LOG_HEADERS, rows=1000, cols=8)

    @staticmethod
    def _get_or_create_worksheet(spreadsheet: Any, title: str, headers: list[str], rows: int, cols: int) -> Any:
        try:
            worksheet = spreadsheet.worksheet(title)
        except WorksheetNotFound:
            worksheet = spreadsheet.add_worksheet(title=title, rows=rows, cols=cols)

        first_row = worksheet.row_values(1)
        if first_row != headers:
            worksheet.update("A1", [headers])
            worksheet.freeze(rows=1)
        return worksheet

    async def ensure_ready(self) -> None:
        async with self._lock:
            await asyncio.to_thread(self._connect_sync)

    async def _ensure_cached(self) -> None:
        if self._spreadsheet is None or self._data_ws is None or self._logs_ws is None:
            await self.ensure_ready()

    @staticmethod
    def _record_to_row(record: dict[str, Any]) -> list[Any]:
        author = record.get("author_username") or str(record.get("author_telegram_id", ""))
        return [
            record["work_date"],
            record["project_number"],
            int(record["panels_count"]),
            record["mount_type"],
            record["workers"],
            author,
            record["created_at"],
        ]

    async def append_record(self, record: dict[str, Any]) -> int:
        await self._ensure_cached()

        def _append() -> int:
            values = self._data_ws.get_all_values()
            next_row = len(values) + 1
            self._data_ws.append_row(self._record_to_row(record), value_input_option="USER_ENTERED")
            return next_row

        return await asyncio.to_thread(_append)

    async def update_record(self, record: dict[str, Any]) -> None:
        await self._ensure_cached()
        sheet_row = record.get("sheet_row")
        if not sheet_row:
            raise RuntimeError("Для запису не знайдено номер рядка Google Sheets")

        def _update() -> None:
            self._data_ws.update(f"A{sheet_row}:G{sheet_row}", [self._record_to_row(record)])

        await asyncio.to_thread(_update)

    async def delete_record(self, sheet_row: int) -> None:
        await self._ensure_cached()

        def _delete() -> None:
            self._data_ws.delete_rows(sheet_row)

        await asyncio.to_thread(_delete)

    async def append_log(
        self,
        action_date: str,
        username: str | None,
        action: str,
        old_value: str | None,
        new_value: str | None,
    ) -> None:
        await self._ensure_cached()
        user_label = username or ""
        row = [action_date, user_label, action, old_value or "", new_value or ""]

        def _append() -> None:
            self._logs_ws.append_row(row, value_input_option="USER_ENTERED")

        await asyncio.to_thread(_append)


sheets_service = GoogleSheetsService()
