from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import aiosqlite

from config import settings


class Database:
    def __init__(self, db_path: Path):
        self.db_path = db_path

    @asynccontextmanager
    async def _connect(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(self.db_path)
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA foreign_keys = ON")
        await conn.execute("PRAGMA journal_mode = WAL")
        try:
            yield conn
        finally:
            await conn.close()

    async def init(self) -> None:
        async with self._connect() as db:
            await db.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_id INTEGER NOT NULL UNIQUE,
                    username TEXT,
                    full_name TEXT,
                    is_admin INTEGER NOT NULL DEFAULT 0,
                    is_allowed INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sheet_row INTEGER,
                    work_date TEXT NOT NULL,
                    project_number TEXT NOT NULL,
                    panels_count INTEGER NOT NULL,
                    mount_type TEXT NOT NULL,
                    workers TEXT NOT NULL,
                    author_telegram_id INTEGER NOT NULL,
                    author_username TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    action_date TEXT NOT NULL,
                    telegram_id INTEGER NOT NULL,
                    username TEXT,
                    action TEXT NOT NULL,
                    record_id INTEGER,
                    field_name TEXT,
                    old_value TEXT,
                    new_value TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_users_telegram_id ON users(telegram_id);
                CREATE INDEX IF NOT EXISTS idx_records_work_date ON records(work_date);
                CREATE INDEX IF NOT EXISTS idx_records_project_number ON records(project_number);
                CREATE INDEX IF NOT EXISTS idx_records_sheet_row ON records(sheet_row);
                CREATE INDEX IF NOT EXISTS idx_logs_action_date ON logs(action_date);
                """
            )
            await db.commit()

        await self.upsert_user(
            telegram_id=settings.admin_id,
            username=None,
            full_name="Р“РѕР»РѕРІРЅРёР№ Р°РґРјС–РЅС–СЃС‚СЂР°С‚РѕСЂ",
            is_admin=True,
            is_allowed=True,
        )

    @staticmethod
    def now_iso() -> str:
        return datetime.now(settings.timezone).replace(microsecond=0).isoformat()

    @staticmethod
    def _row_to_dict(row: aiosqlite.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return dict(row)

    async def upsert_user(
        self,
        telegram_id: int,
        username: str | None,
        full_name: str | None,
        is_admin: bool | None = None,
        is_allowed: bool | None = None,
    ) -> dict[str, Any]:
        existing = await self.get_user(telegram_id)
        created_at = self.now_iso()
        if existing is None:
            async with self._connect() as db:
                await db.execute(
                    """
                    INSERT INTO users (telegram_id, username, full_name, is_admin, is_allowed, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        telegram_id,
                        username,
                        full_name,
                        int(bool(is_admin)),
                        int(bool(is_allowed)),
                        created_at,
                    ),
                )
                await db.commit()
            return await self.get_user(telegram_id) or {}

        new_admin = existing["is_admin"] if is_admin is None else int(is_admin)
        new_allowed = existing["is_allowed"] if is_allowed is None else int(is_allowed)
        async with self._connect() as db:
            await db.execute(
                """
                UPDATE users
                SET username = COALESCE(?, username),
                    full_name = COALESCE(?, full_name),
                    is_admin = ?,
                    is_allowed = ?
                WHERE telegram_id = ?
                """,
                (username, full_name, new_admin, new_allowed, telegram_id),
            )
            await db.commit()
        return await self.get_user(telegram_id) or {}

    async def get_user(self, telegram_id: int) -> dict[str, Any] | None:
        async with self._connect() as db:
            cursor = await db.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,))
            row = await cursor.fetchone()
            return self._row_to_dict(row)

    async def list_users(self) -> list[dict[str, Any]]:
        async with self._connect() as db:
            cursor = await db.execute("SELECT * FROM users ORDER BY is_admin DESC, is_allowed DESC, id ASC")
            return [dict(row) for row in await cursor.fetchall()]

    async def list_admins(self) -> list[dict[str, Any]]:
        async with self._connect() as db:
            cursor = await db.execute("SELECT * FROM users WHERE is_admin = 1 AND is_allowed = 1 ORDER BY id ASC")
            return [dict(row) for row in await cursor.fetchall()]

    async def set_user_allowed(self, telegram_id: int, allowed: bool) -> bool:
        async with self._connect() as db:
            cursor = await db.execute(
                "UPDATE users SET is_allowed = ? WHERE telegram_id = ?",
                (int(allowed), telegram_id),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def set_user_admin(self, telegram_id: int, is_admin: bool) -> bool:
        async with self._connect() as db:
            cursor = await db.execute(
                "UPDATE users SET is_admin = ? WHERE telegram_id = ?",
                (int(is_admin), telegram_id),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def delete_user(self, telegram_id: int) -> bool:
        async with self._connect() as db:
            cursor = await db.execute("DELETE FROM users WHERE telegram_id = ?", (telegram_id,))
            await db.commit()
            return cursor.rowcount > 0

    async def insert_record(self, data: dict[str, Any]) -> int:
        now = self.now_iso()
        async with self._connect() as db:
            cursor = await db.execute(
                """
                INSERT INTO records (
                    sheet_row, work_date, project_number, panels_count, mount_type, workers,
                    author_telegram_id, author_username, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data.get("sheet_row"),
                    data["work_date"],
                    data["project_number"],
                    int(data["panels_count"]),
                    data["mount_type"],
                    data["workers"],
                    int(data["author_telegram_id"]),
                    data.get("author_username"),
                    now,
                    now,
                ),
            )
            await db.commit()
            return int(cursor.lastrowid)

    async def set_record_sheet_row(self, record_id: int, sheet_row: int) -> None:
        async with self._connect() as db:
            await db.execute(
                "UPDATE records SET sheet_row = ?, updated_at = ? WHERE id = ?",
                (sheet_row, self.now_iso(), record_id),
            )
            await db.commit()

    async def get_record(self, record_id: int) -> dict[str, Any] | None:
        async with self._connect() as db:
            cursor = await db.execute("SELECT * FROM records WHERE id = ?", (record_id,))
            return self._row_to_dict(await cursor.fetchone())

    async def search_records_by_date(self, work_date: str) -> list[dict[str, Any]]:
        async with self._connect() as db:
            cursor = await db.execute(
                "SELECT * FROM records WHERE work_date = ? ORDER BY id DESC",
                (work_date,),
            )
            return [dict(row) for row in await cursor.fetchall()]

    async def search_records_by_project(self, project_number: str) -> list[dict[str, Any]]:
        async with self._connect() as db:
            cursor = await db.execute(
                """
                SELECT * FROM records
                WHERE LOWER(project_number) LIKE LOWER(?)
                ORDER BY work_date DESC, id DESC
                """,
                (f"%{project_number.strip()}%",),
            )
            return [dict(row) for row in await cursor.fetchall()]

    async def get_records_between(self, date_from: str | None, date_to: str | None) -> list[dict[str, Any]]:
        query = "SELECT * FROM records"
        params: list[Any] = []
        filters: list[str] = []
        if date_from is not None:
            filters.append("work_date >= ?")
            params.append(date_from)
        if date_to is not None:
            filters.append("work_date <= ?")
            params.append(date_to)
        if filters:
            query += " WHERE " + " AND ".join(filters)
        query += " ORDER BY work_date ASC, id ASC"
        async with self._connect() as db:
            cursor = await db.execute(query, params)
            return [dict(row) for row in await cursor.fetchall()]

    async def update_record_field(self, record_id: int, field_name: str, new_value: Any) -> bool:
        allowed_fields = {"work_date", "project_number", "panels_count", "mount_type", "workers"}
        if field_name not in allowed_fields:
            raise ValueError("РќРµРґРѕР·РІРѕР»РµРЅРµ РїРѕР»Рµ РґР»СЏ СЂРµРґР°РіСѓРІР°РЅРЅСЏ")
        async with self._connect() as db:
            cursor = await db.execute(
                f"UPDATE records SET {field_name} = ?, updated_at = ? WHERE id = ?",
                (new_value, self.now_iso(), record_id),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def delete_record(self, record_id: int) -> bool:
        async with self._connect() as db:
            cursor = await db.execute("DELETE FROM records WHERE id = ?", (record_id,))
            await db.commit()
            return cursor.rowcount > 0

    async def decrement_sheet_rows_after(self, deleted_sheet_row: int) -> None:
        async with self._connect() as db:
            await db.execute(
                """
                UPDATE records
                SET sheet_row = sheet_row - 1, updated_at = ?
                WHERE sheet_row IS NOT NULL AND sheet_row > ?
                """,
                (self.now_iso(), deleted_sheet_row),
            )
            await db.commit()

    async def add_log(
        self,
        telegram_id: int,
        username: str | None,
        action: str,
        record_id: int | None = None,
        field_name: str | None = None,
        old_value: str | None = None,
        new_value: str | None = None,
    ) -> int:
        async with self._connect() as db:
            cursor = await db.execute(
                """
                INSERT INTO logs (
                    action_date, telegram_id, username, action, record_id,
                    field_name, old_value, new_value
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    self.now_iso(),
                    telegram_id,
                    username,
                    action,
                    record_id,
                    field_name,
                    old_value,
                    new_value,
                ),
            )
            await db.commit()
            return int(cursor.lastrowid)

    async def get_last_logs(self, limit: int = 30) -> list[dict[str, Any]]:
        async with self._connect() as db:
            cursor = await db.execute(
                "SELECT * FROM logs ORDER BY id DESC LIMIT ?",
                (limit,),
            )
            return [dict(row) for row in await cursor.fetchall()]

    async def get_all_records(self) -> list[dict[str, Any]]:
        return await self.get_records_between(None, None)

    @staticmethod
    def build_stats(records: list[dict[str, Any]]) -> dict[str, Any]:
        projects = {record["project_number"] for record in records}
        total_panels = sum(int(record["panels_count"]) for record in records)
        mount_counter = Counter(record["mount_type"].strip() for record in records if record["mount_type"].strip())
        worker_counter: defaultdict[str, int] = defaultdict(int)

        for record in records:
            workers = [part.strip() for part in record["workers"].replace(";", ",").split(",")]
            for worker in workers:
                if worker:
                    worker_counter[worker] += int(record["panels_count"])

        return {
            "projects_count": len(projects),
            "records_count": len(records),
            "total_panels": total_panels,
            "mount_types": dict(mount_counter.most_common()),
            "workers": dict(sorted(worker_counter.items(), key=lambda item: item[1], reverse=True)),
        }


db = Database(settings.db_path)