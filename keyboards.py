from __future__ import annotations

from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

BTN_KPI = "📋 KPI"
BTN_ADD = "➕ Додати запис"
BTN_EDIT = "✏️ Редагувати запис"
BTN_SEARCH = "🔍 Пошук"
BTN_DELETE = "🗑 Видалити запис"
BTN_REPORT = "📥 Вивантажити звіт"
BTN_STATS = "📊 Статистика"
BTN_USERS = "👥 Користувачі"
BTN_LOGS = "📝 Журнал змін"
BTN_SETTINGS = "⚙️ Налаштування"
BTN_CANCEL = "❌ Скасувати"
BTN_BACK = "⬅️ Назад"

SEARCH_BY_DATE = "📅 За датою"
SEARCH_BY_PROJECT = "🏗 За номером проєкту"
TODAY = "Сьогодні"

USER_LIST = "📋 Список користувачів"
USER_ADD = "➕ Додати користувача"
USER_ADD_ADMIN = "➕ Додати адміністратора"
USER_BLOCK = "🔒 Заблокувати користувача"
USER_UNBLOCK = "🔓 Розблокувати користувача"
USER_DELETE = "🗑 Видалити користувача"
USER_MAKE_ADMIN = "⭐ Зробити адміністратором"
USER_REMOVE_ADMIN = "➖ Зняти права адміністратора"

REPORT_TODAY = "За сьогодні"
REPORT_DATE = "За дату"
REPORT_RANGE = "За діапазон дат"
REPORT_MONTH = "За місяць"
REPORT_ALL = "За всі записи"

FIELD_LABELS = {
    "work_date": "Дата",
    "project_number": "Номер проєкту",
    "panels_count": "Кількість панелей",
    "mount_type": "Тип кріплення",
    "workers": "Працівники",
}


def main_menu(is_admin: bool) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text=BTN_KPI)],
        [KeyboardButton(text=BTN_ADD), KeyboardButton(text=BTN_EDIT)],
        [KeyboardButton(text=BTN_SEARCH), KeyboardButton(text=BTN_DELETE)],
        [KeyboardButton(text=BTN_REPORT), KeyboardButton(text=BTN_STATS)],
    ]
    if is_admin:
        rows.extend(
            [
                [KeyboardButton(text=BTN_USERS), KeyboardButton(text=BTN_LOGS)],
                [KeyboardButton(text=BTN_SETTINGS)],
            ]
        )
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def cancel_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=BTN_CANCEL)]], resize_keyboard=True)


def date_input_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=TODAY)], [KeyboardButton(text=BTN_CANCEL)]], resize_keyboard=True)


def search_type_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=SEARCH_BY_DATE), KeyboardButton(text=SEARCH_BY_PROJECT)], [KeyboardButton(text=BTN_CANCEL)]],
        resize_keyboard=True,
    )


def report_period_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=REPORT_TODAY), KeyboardButton(text=REPORT_DATE)],
            [KeyboardButton(text=REPORT_RANGE), KeyboardButton(text=REPORT_MONTH)],
            [KeyboardButton(text=REPORT_ALL)],
            [KeyboardButton(text=BTN_CANCEL)],
        ],
        resize_keyboard=True,
    )


def users_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=USER_LIST)],
            [KeyboardButton(text=USER_ADD), KeyboardButton(text=USER_ADD_ADMIN)],
            [KeyboardButton(text=USER_BLOCK), KeyboardButton(text=USER_UNBLOCK)],
            [KeyboardButton(text=USER_MAKE_ADMIN), KeyboardButton(text=USER_REMOVE_ADMIN)],
            [KeyboardButton(text=USER_DELETE)],
            [KeyboardButton(text=BTN_BACK)],
        ],
        resize_keyboard=True,
    )


def confirm_keyboard(prefix: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Підтвердити", callback_data=f"{prefix}:yes"),
                InlineKeyboardButton(text="❌ Скасувати", callback_data=f"{prefix}:no"),
            ]
        ]
    )


def records_keyboard(records: list[dict[str, Any]], action: str) -> InlineKeyboardMarkup:
    buttons: list[list[InlineKeyboardButton]] = []
    for record in records[:30]:
        text = f"#{record['id']} | {record['work_date']} | {record['project_number']} | {record['panels_count']} пан."
        buttons.append([InlineKeyboardButton(text=text, callback_data=f"{action}:record:{record['id']}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def record_actions_keyboard(record_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✏️ Редагувати", callback_data=f"edit:record:{record_id}")],
            [InlineKeyboardButton(text="🗑 Видалити", callback_data=f"delete:record:{record_id}")],
        ]
    )


def edit_fields_keyboard(record_id: int) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=label, callback_data=f"edit:field:{record_id}:{field}")]
        for field, label in FIELD_LABELS.items()
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def delete_confirm_keyboard(record_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Видалити", callback_data=f"delete:confirm:{record_id}"),
                InlineKeyboardButton(text="❌ Не видаляти", callback_data=f"delete:cancel:{record_id}"),
            ]
        ]
    )
