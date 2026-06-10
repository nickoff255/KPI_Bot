from __future__ import annotations

from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject, User

from config import settings
from database import db

DENIED_TEXT = "У вас немає доступу до цього бота. Зверніться до адміністратора."


async def ensure_known_user(user: User) -> dict[str, Any]:
    full_name = user.full_name
    username = user.username
    is_env_admin = user.id == settings.admin_id
    existing = await db.get_user(user.id)
    if existing is None:
        return await db.upsert_user(
            telegram_id=user.id,
            username=username,
            full_name=full_name,
            is_admin=is_env_admin,
            is_allowed=is_env_admin,
        )

    return await db.upsert_user(
        telegram_id=user.id,
        username=username,
        full_name=full_name,
        is_admin=True if is_env_admin else None,
        is_allowed=True if is_env_admin else None,
    )


class AuthMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        telegram_user: User | None = data.get("event_from_user")
        if telegram_user is None:
            return await handler(event, data)

        user = await ensure_known_user(telegram_user)
        data["current_user"] = user

        if not user.get("is_allowed"):
            if isinstance(event, Message):
                await event.answer(DENIED_TEXT)
            elif isinstance(event, CallbackQuery):
                await event.answer("Немає доступу", show_alert=True)
            return None

        return await handler(event, data)


def is_admin_user(user: dict[str, Any] | None) -> bool:
    return bool(user and user.get("is_admin") and user.get("is_allowed"))
