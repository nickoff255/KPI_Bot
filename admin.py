from __future__ import annotations

from typing import Any

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from auth import is_admin_user
from config import settings
from database import db
from keyboards import (
    BTN_BACK,
    BTN_LOGS,
    BTN_SETTINGS,
    BTN_USERS,
    USER_ADD,
    USER_ADD_ADMIN,
    USER_BLOCK,
    USER_DELETE,
    USER_LIST,
    USER_MAKE_ADMIN,
    USER_REMOVE_ADMIN,
    USER_UNBLOCK,
    main_menu,
    users_menu,
)
from sheets import sheets_service
from states import AdminUserStates

router = Router(name="admin_handlers")

ADMIN_ACTIONS = {
    USER_ADD: "add_user",
    USER_ADD_ADMIN: "add_admin",
    USER_BLOCK: "block",
    USER_UNBLOCK: "unblock",
    USER_DELETE: "delete",
    USER_MAKE_ADMIN: "make_admin",
    USER_REMOVE_ADMIN: "remove_admin",
}


def _admin_required_text() -> str:
    return "Цей розділ доступний тільки адміністратору."


def _username(message: Message) -> str | None:
    if message.from_user is None:
        return None
    return message.from_user.username or message.from_user.full_name


async def _write_admin_log(message: Message, action: str, old_value: str | None, new_value: str | None) -> None:
    username = _username(message)
    telegram_id = message.from_user.id if message.from_user else 0
    await db.add_log(telegram_id, username, action, None, None, old_value, new_value)
    await sheets_service.append_log(db.now_iso(), username, action, old_value, new_value)


def _format_user(user: dict[str, Any]) -> str:
    flags: list[str] = []
    flags.append("адмін" if user["is_admin"] else "користувач")
    flags.append("дозволено" if user["is_allowed"] else "заблоковано")
    username = f"@{user['username']}" if user.get("username") else "без username"
    full_name = user.get("full_name") or "без імені"
    return f"{user['telegram_id']} | {username} | {full_name} | {', '.join(flags)}"


def _target_id(text: str | None) -> int | None:
    raw = (text or "").strip().replace(" ", "")
    if not raw.isdigit():
        return None
    return int(raw)


@router.message(F.text == BTN_USERS)
async def users_panel(message: Message, current_user: dict[str, Any]) -> None:
    if not is_admin_user(current_user):
        await message.answer(_admin_required_text())
        return
    await message.answer("Керування користувачами.", reply_markup=users_menu())


@router.message(F.text == BTN_BACK)
async def admin_back(message: Message, state: FSMContext, current_user: dict[str, Any]) -> None:
    await state.clear()
    await message.answer("Головне меню.", reply_markup=main_menu(is_admin_user(current_user)))


@router.message(F.text == USER_LIST)
async def list_users(message: Message, current_user: dict[str, Any]) -> None:
    if not is_admin_user(current_user):
        await message.answer(_admin_required_text())
        return
    users = await db.list_users()
    if not users:
        await message.answer("Користувачів немає.")
        return
    lines = ["👥 Користувачі:", ""]
    lines.extend(_format_user(user) for user in users)
    await message.answer("\n".join(lines))


@router.message(F.text.in_(set(ADMIN_ACTIONS.keys())))
async def user_action_start(message: Message, state: FSMContext, current_user: dict[str, Any]) -> None:
    if not is_admin_user(current_user):
        await message.answer(_admin_required_text())
        return
    action = ADMIN_ACTIONS[message.text]
    await state.update_data(admin_action=action)
    await state.set_state(AdminUserStates.waiting_telegram_id)
    await message.answer("Введіть Telegram ID користувача.")


@router.message(AdminUserStates.waiting_telegram_id)
async def user_action_finish(message: Message, state: FSMContext, current_user: dict[str, Any]) -> None:
    if not is_admin_user(current_user):
        await state.clear()
        await message.answer(_admin_required_text())
        return

    target = _target_id(message.text)
    if target is None:
        await message.answer("Telegram ID має бути числом.")
        return

    data = await state.get_data()
    action = data.get("admin_action")
    await state.clear()

    if target == message.from_user.id and action in {"block", "delete", "remove_admin"}:
        await message.answer("Не можна заблокувати, видалити або зняти права адміністратора із себе.")
        return

    target_user = await db.get_user(target)
    if action in {"add_user", "add_admin"}:
        make_admin = action == "add_admin"
        await db.upsert_user(
            telegram_id=target,
            username=None,
            full_name=None,
            is_admin=True if make_admin else None,
            is_allowed=True,
        )
        action_text = "Додавання адміністратора" if make_admin else "Додавання користувача"
        await _write_admin_log(message, action_text, None, str(target))
        await message.answer(f"✅ Доступ надано для Telegram ID {target}.", reply_markup=users_menu())
        return

    if target_user is None:
        await message.answer("Користувача з таким Telegram ID не знайдено.", reply_markup=users_menu())
        return

    if action == "block":
        await db.set_user_allowed(target, False)
        await _write_admin_log(message, "Блокування користувача", _format_user(target_user), str(target))
        await message.answer(f"✅ Користувача {target} заблоковано.", reply_markup=users_menu())
    elif action == "unblock":
        await db.set_user_allowed(target, True)
        await _write_admin_log(message, "Розблокування користувача", _format_user(target_user), str(target))
        await message.answer(f"✅ Користувача {target} розблоковано.", reply_markup=users_menu())
    elif action == "delete":
        await db.delete_user(target)
        await _write_admin_log(message, "Видалення користувача", _format_user(target_user), None)
        await message.answer(f"✅ Користувача {target} видалено.", reply_markup=users_menu())
    elif action == "make_admin":
        await db.set_user_admin(target, True)
        await db.set_user_allowed(target, True)
        await _write_admin_log(message, "Надання прав адміністратора", _format_user(target_user), str(target))
        await message.answer(f"✅ Користувач {target} став адміністратором.", reply_markup=users_menu())
    elif action == "remove_admin":
        await db.set_user_admin(target, False)
        await _write_admin_log(message, "Зняття прав адміністратора", _format_user(target_user), str(target))
        await message.answer(f"✅ Права адміністратора знято з користувача {target}.", reply_markup=users_menu())
    else:
        await message.answer("Невідома дія.", reply_markup=users_menu())


@router.message(F.text == BTN_LOGS)
async def show_logs(message: Message, current_user: dict[str, Any]) -> None:
    if not is_admin_user(current_user):
        await message.answer(_admin_required_text())
        return
    logs = await db.get_last_logs(30)
    if not logs:
        await message.answer("Журнал змін порожній.")
        return
    lines = ["📝 Останні записи журналу:", ""]
    for item in logs:
        username = item.get("username") or item.get("telegram_id")
        field = f" | {item['field_name']}" if item.get("field_name") else ""
        old_new = ""
        if item.get("old_value") or item.get("new_value"):
            old_new = f"\n   Було: {item.get('old_value') or '-'}\n   Стало: {item.get('new_value') or '-'}"
        lines.append(
            f"#{item['id']} | {item['action_date']} | {username} | {item['action']}{field}{old_new}"
        )
    await message.answer("\n".join(lines))


@router.message(F.text == BTN_SETTINGS)
async def settings_panel(message: Message, current_user: dict[str, Any]) -> None:
    if not is_admin_user(current_user):
        await message.answer(_admin_required_text())
        return
    text = (
        "⚙️ Налаштування\n\n"
        f"Google Sheet: {settings.google_sheet_name}\n"
        f"SQLite DB: {settings.db_path}\n"
        f"Reports dir: {settings.reports_dir}\n"
        f"Credentials path: {settings.google_credentials}\n"
        f"Timezone: {settings.timezone_name}\n"
        f"ADMIN_ID: {settings.admin_id}"
    )
    await message.answer(text)
