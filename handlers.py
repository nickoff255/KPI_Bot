from __future__ import annotations

from datetime import date, datetime
from typing import Any

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from auth import is_admin_user
from database import db
from keyboards import (
    BTN_ADD,
    BTN_CANCEL,
    BTN_DELETE,
    BTN_EDIT,
    BTN_KPI,
    BTN_REPORT,
    BTN_SEARCH,
    BTN_STATS,
    FIELD_LABELS,
    REPORT_ALL,
    REPORT_DATE,
    REPORT_MONTH,
    REPORT_RANGE,
    REPORT_TODAY,
    SEARCH_BY_DATE,
    SEARCH_BY_PROJECT,
    TODAY,
    cancel_menu,
    confirm_keyboard,
    date_input_menu,
    delete_confirm_keyboard,
    edit_fields_keyboard,
    main_menu,
    record_actions_keyboard,
    records_keyboard,
    report_period_menu,
    search_type_menu,
)
from reports import build_stats_text, compact_record, create_excel_report, format_record, month_range
from sheets import sheets_service
from states import AddRecordStates, DeleteRecordStates, EditRecordStates, ReportStates, SearchStates

router = Router(name="user_handlers")


def _today_iso() -> str:
    return date.today().isoformat()


def _parse_date(value: str) -> str | None:
    raw = value.strip()
    if raw.lower() in {"сьогодні", "today"}:
        return _today_iso()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _parse_month(value: str) -> tuple[int, int] | None:
    raw = value.strip()
    for fmt in ("%Y-%m", "%m.%Y", "%m/%Y"):
        try:
            parsed = datetime.strptime(raw, fmt)
            return parsed.year, parsed.month
        except ValueError:
            continue
    return None


def _username_from_message(message: Message) -> str | None:
    if message.from_user is None:
        return None
    return message.from_user.username or message.from_user.full_name


def _current_user_menu(current_user: dict[str, Any]):
    return main_menu(is_admin_user(current_user))


def _record_summary_from_add_data(data: dict[str, Any]) -> str:
    return (
        "Перевірте дані:\n\n"
        f"Дата: {data['work_date']}\n"
        f"Номер проєкту: {data['project_number']}\n"
        f"Кількість панелей: {data['panels_count']}\n"
        f"Тип кріплення: {data['mount_type']}\n"
        f"Працівники: {data['workers']}"
    )


async def _show_records_or_empty(message: Message, records: list[dict[str, Any]], action: str) -> None:
    if not records:
        await message.answer("Записів не знайдено.")
        return
    await message.answer(
        f"Знайдено записів: {len(records)}. Оберіть запис:",
        reply_markup=records_keyboard(records, action),
    )


@router.message(F.text == BTN_CANCEL)
async def cancel_flow(message: Message, state: FSMContext, current_user: dict[str, Any]) -> None:
    await state.clear()
    await message.answer("Дію скасовано.", reply_markup=_current_user_menu(current_user))


@router.message(F.text == "/start")
async def start(message: Message, current_user: dict[str, Any]) -> None:
    await message.answer(
        "Вітаю! Це KPI Bot для обліку монтажних робіт сонячних електростанцій.",
        reply_markup=_current_user_menu(current_user),
    )


@router.message(F.text == BTN_KPI)
async def kpi(message: Message, current_user: dict[str, Any]) -> None:
    today_records = await db.search_records_by_date(_today_iso())
    text = "📋 KPI\n\n" + build_stats_text(today_records)
    await message.answer(text, reply_markup=_current_user_menu(current_user))


@router.message(F.text == BTN_ADD)
async def add_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AddRecordStates.work_date)
    await message.answer(
        "Введіть дату у форматі YYYY-MM-DD, DD.MM.YYYY або натисніть «Сьогодні».",
        reply_markup=date_input_menu(),
    )


@router.message(AddRecordStates.work_date)
async def add_date(message: Message, state: FSMContext) -> None:
    parsed = _parse_date(message.text or "")
    if parsed is None:
        await message.answer("Некоректна дата. Приклад: 2026-06-10 або 10.06.2026.")
        return
    await state.update_data(work_date=parsed)
    await state.set_state(AddRecordStates.project_number)
    await message.answer("Введіть номер проєкту.", reply_markup=cancel_menu())


@router.message(AddRecordStates.project_number)
async def add_project(message: Message, state: FSMContext) -> None:
    value = (message.text or "").strip()
    if not value:
        await message.answer("Номер проєкту не може бути порожнім.")
        return
    await state.update_data(project_number=value)
    await state.set_state(AddRecordStates.panels_count)
    await message.answer("Введіть кількість панелей.")


@router.message(AddRecordStates.panels_count)
async def add_panels(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer("Кількість панелей має бути цілим числом більше 0.")
        return
    await state.update_data(panels_count=int(raw))
    await state.set_state(AddRecordStates.mount_type)
    await message.answer("Введіть тип кріплення.")


@router.message(AddRecordStates.mount_type)
async def add_mount_type(message: Message, state: FSMContext) -> None:
    value = (message.text or "").strip()
    if not value:
        await message.answer("Тип кріплення не може бути порожнім.")
        return
    await state.update_data(mount_type=value)
    await state.set_state(AddRecordStates.workers)
    await message.answer("Введіть працівників. Для кількох працівників використовуйте кому.")


@router.message(AddRecordStates.workers)
async def add_workers(message: Message, state: FSMContext) -> None:
    value = (message.text or "").strip()
    if not value:
        await message.answer("Список працівників не може бути порожнім.")
        return
    await state.update_data(workers=value)
    data = await state.get_data()
    await state.set_state(AddRecordStates.confirm)
    await message.answer(_record_summary_from_add_data(data), reply_markup=confirm_keyboard("add"))


@router.callback_query(AddRecordStates.confirm, F.data == "add:no")
async def add_cancel(callback: CallbackQuery, state: FSMContext, current_user: dict[str, Any]) -> None:
    await state.clear()
    await callback.message.answer("Додавання запису скасовано.", reply_markup=_current_user_menu(current_user))
    await callback.answer()


@router.callback_query(AddRecordStates.confirm, F.data == "add:yes")
async def add_confirm(callback: CallbackQuery, state: FSMContext, current_user: dict[str, Any]) -> None:
    data = await state.get_data()
    telegram_id = callback.from_user.id
    username = callback.from_user.username or callback.from_user.full_name
    record_data = {
        **data,
        "author_telegram_id": telegram_id,
        "author_username": username,
    }
    record_id = await db.insert_record(record_data)
    record = await db.get_record(record_id)
    if record is None:
        await callback.message.answer("Не вдалося зчитати створений запис з локальної бази.")
        await callback.answer()
        return

    sheet_row = await sheets_service.append_record(record)
    await db.set_record_sheet_row(record_id, sheet_row)
    record = await db.get_record(record_id)
    await db.add_log(telegram_id, username, "Створення запису", record_id, None, None, compact_record(record))
    await sheets_service.append_log(db.now_iso(), username, "Створення запису", "", compact_record(record))

    await state.clear()
    await callback.message.answer(f"✅ Запис створено.\n\n{format_record(record)}", reply_markup=_current_user_menu(current_user))
    await callback.answer()


@router.message(F.text.in_({BTN_SEARCH, BTN_EDIT, BTN_DELETE}))
async def search_entry(message: Message, state: FSMContext) -> None:
    await state.clear()
    action = "search"
    next_state = SearchStates.search_type
    if message.text == BTN_EDIT:
        action = "edit"
        next_state = EditRecordStates.search_type
    elif message.text == BTN_DELETE:
        action = "delete"
        next_state = DeleteRecordStates.search_type
    await state.update_data(action=action)
    await state.set_state(next_state)
    await message.answer("Оберіть спосіб пошуку.", reply_markup=search_type_menu())


@router.message(SearchStates.search_type)
@router.message(EditRecordStates.search_type)
@router.message(DeleteRecordStates.search_type)
async def receive_search_type(message: Message, state: FSMContext) -> None:
    value = message.text or ""
    current_state = await state.get_state()
    if value not in {SEARCH_BY_DATE, SEARCH_BY_PROJECT}:
        await message.answer("Оберіть варіант з меню.")
        return
    await state.update_data(search_type=value)
    if current_state == SearchStates.search_type.state:
        await state.set_state(SearchStates.search_value)
    elif current_state == EditRecordStates.search_type.state:
        await state.set_state(EditRecordStates.search_value)
    else:
        await state.set_state(DeleteRecordStates.search_value)

    if value == SEARCH_BY_DATE:
        await message.answer("Введіть дату у форматі YYYY-MM-DD або DD.MM.YYYY.", reply_markup=date_input_menu())
    else:
        await message.answer("Введіть номер проєкту або його частину.", reply_markup=cancel_menu())


@router.message(SearchStates.search_value)
@router.message(EditRecordStates.search_value)
@router.message(DeleteRecordStates.search_value)
async def receive_search_value(message: Message, state: FSMContext, current_user: dict[str, Any]) -> None:
    data = await state.get_data()
    search_type = data.get("search_type")
    action = data.get("action", "search")
    if search_type == SEARCH_BY_DATE:
        parsed = _parse_date(message.text or "")
        if parsed is None:
            await message.answer("Некоректна дата. Приклад: 2026-06-10 або 10.06.2026.")
            return
        records = await db.search_records_by_date(parsed)
    else:
        query = (message.text or "").strip()
        if not query:
            await message.answer("Введіть номер проєкту або його частину.")
            return
        records = await db.search_records_by_project(query)

    await state.clear()
    await message.answer("Повертаю головне меню.", reply_markup=_current_user_menu(current_user))
    await _show_records_or_empty(message, records, action)


@router.callback_query(F.data.startswith("search:record:"))
async def open_search_record(callback: CallbackQuery) -> None:
    record_id = int(callback.data.split(":")[-1])
    record = await db.get_record(record_id)
    if record is None:
        await callback.answer("Запис не знайдено", show_alert=True)
        return
    await callback.message.answer(format_record(record), reply_markup=record_actions_keyboard(record_id))
    await callback.answer()


@router.callback_query(F.data.startswith("edit:record:"))
async def edit_record_choose_field(callback: CallbackQuery) -> None:
    record_id = int(callback.data.split(":")[-1])
    record = await db.get_record(record_id)
    if record is None:
        await callback.answer("Запис не знайдено", show_alert=True)
        return
    await callback.message.answer(
        f"Оберіть поле для редагування:\n\n{format_record(record)}",
        reply_markup=edit_fields_keyboard(record_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("edit:field:"))
async def edit_field_selected(callback: CallbackQuery, state: FSMContext) -> None:
    _, _, record_id_raw, field_name = callback.data.split(":", maxsplit=3)
    record_id = int(record_id_raw)
    record = await db.get_record(record_id)
    if record is None:
        await callback.answer("Запис не знайдено", show_alert=True)
        return
    await state.update_data(record_id=record_id, field_name=field_name, old_value=str(record[field_name]))
    await state.set_state(EditRecordStates.new_value)
    label = FIELD_LABELS.get(field_name, field_name)
    hint = ""
    if field_name == "work_date":
        hint = " Формат: YYYY-MM-DD або DD.MM.YYYY."
    elif field_name == "panels_count":
        hint = " Значення має бути цілим числом більше 0."
    await callback.message.answer(f"Введіть нове значення для поля «{label}».{hint}", reply_markup=cancel_menu())
    await callback.answer()


@router.message(EditRecordStates.new_value)
async def edit_new_value(message: Message, state: FSMContext, current_user: dict[str, Any]) -> None:
    data = await state.get_data()
    record_id = int(data["record_id"])
    field_name = data["field_name"]
    raw_value = (message.text or "").strip()

    if field_name == "work_date":
        parsed = _parse_date(raw_value)
        if parsed is None:
            await message.answer("Некоректна дата. Приклад: 2026-06-10 або 10.06.2026.")
            return
        new_value: Any = parsed
    elif field_name == "panels_count":
        if not raw_value.isdigit() or int(raw_value) <= 0:
            await message.answer("Кількість панелей має бути цілим числом більше 0.")
            return
        new_value = int(raw_value)
    else:
        if not raw_value:
            await message.answer("Значення не може бути порожнім.")
            return
        new_value = raw_value

    old_record = await db.get_record(record_id)
    if old_record is None:
        await state.clear()
        await message.answer("Запис не знайдено.", reply_markup=_current_user_menu(current_user))
        return

    old_value = str(old_record[field_name])
    if old_value == str(new_value):
        await state.clear()
        await message.answer("Значення не змінилося.", reply_markup=_current_user_menu(current_user))
        return

    await db.update_record_field(record_id, field_name, new_value)
    updated = await db.get_record(record_id)
    await sheets_service.update_record(updated)
    username = _username_from_message(message)
    label = FIELD_LABELS.get(field_name, field_name)
    await db.add_log(message.from_user.id, username, "Редагування запису", record_id, label, old_value, str(new_value))
    await sheets_service.append_log(db.now_iso(), username, f"Редагування: {label}", old_value, str(new_value))

    await state.clear()
    await message.answer(f"✅ Запис оновлено.\n\n{format_record(updated)}", reply_markup=_current_user_menu(current_user))


@router.callback_query(F.data.startswith("delete:record:"))
async def delete_record_selected(callback: CallbackQuery) -> None:
    record_id = int(callback.data.split(":")[-1])
    record = await db.get_record(record_id)
    if record is None:
        await callback.answer("Запис не знайдено", show_alert=True)
        return
    await callback.message.answer(
        f"Підтвердьте видалення запису:\n\n{format_record(record)}",
        reply_markup=delete_confirm_keyboard(record_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("delete:cancel:"))
async def delete_cancel(callback: CallbackQuery) -> None:
    await callback.message.answer("Видалення скасовано.")
    await callback.answer()


@router.callback_query(F.data.startswith("delete:confirm:"))
async def delete_confirm(callback: CallbackQuery) -> None:
    record_id = int(callback.data.split(":")[-1])
    record = await db.get_record(record_id)
    if record is None:
        await callback.answer("Запис не знайдено", show_alert=True)
        return
    sheet_row = record.get("sheet_row")
    if sheet_row:
        await sheets_service.delete_record(int(sheet_row))
    await db.delete_record(record_id)
    if sheet_row:
        await db.decrement_sheet_rows_after(int(sheet_row))
    username = callback.from_user.username or callback.from_user.full_name
    old_value = compact_record(record)
    await db.add_log(callback.from_user.id, username, "Видалення запису", record_id, None, old_value, None)
    await sheets_service.append_log(db.now_iso(), username, "Видалення запису", old_value, "")
    await callback.message.answer("✅ Запис видалено.")
    await callback.answer()


@router.message(F.text == BTN_REPORT)
async def report_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(ReportStates.period)
    await message.answer("Оберіть період для Excel-звіту.", reply_markup=report_period_menu())


async def _send_report(message: Message, records: list[dict[str, Any]], title: str, current_user: dict[str, Any]) -> None:
    if not records:
        await message.answer("За вибраний період записів не знайдено.", reply_markup=_current_user_menu(current_user))
        return
    report_path = create_excel_report(records, title)
    await message.answer_document(FSInputFile(report_path), caption=f"📥 Звіт: {title}", reply_markup=_current_user_menu(current_user))


@router.message(ReportStates.period)
async def report_period(message: Message, state: FSMContext, current_user: dict[str, Any]) -> None:
    choice = message.text or ""
    if choice == REPORT_TODAY:
        await state.clear()
        records = await db.search_records_by_date(_today_iso())
        await _send_report(message, records, "сьогодні", current_user)
    elif choice == REPORT_ALL:
        await state.clear()
        records = await db.get_all_records()
        await _send_report(message, records, "усі-записи", current_user)
    elif choice == REPORT_DATE:
        await state.set_state(ReportStates.date_value)
        await message.answer("Введіть дату для звіту.", reply_markup=date_input_menu())
    elif choice == REPORT_RANGE:
        await state.set_state(ReportStates.range_start)
        await message.answer("Введіть початкову дату діапазону.", reply_markup=date_input_menu())
    elif choice == REPORT_MONTH:
        await state.set_state(ReportStates.month_value)
        await message.answer("Введіть місяць у форматі YYYY-MM або MM.YYYY.", reply_markup=cancel_menu())
    else:
        await message.answer("Оберіть період з меню.")


@router.message(ReportStates.date_value)
async def report_date(message: Message, state: FSMContext, current_user: dict[str, Any]) -> None:
    parsed = _parse_date(message.text or "")
    if parsed is None:
        await message.answer("Некоректна дата. Приклад: 2026-06-10 або 10.06.2026.")
        return
    await state.clear()
    records = await db.search_records_by_date(parsed)
    await _send_report(message, records, parsed, current_user)


@router.message(ReportStates.range_start)
async def report_range_start(message: Message, state: FSMContext) -> None:
    parsed = _parse_date(message.text or "")
    if parsed is None:
        await message.answer("Некоректна дата. Приклад: 2026-06-10 або 10.06.2026.")
        return
    await state.update_data(date_from=parsed)
    await state.set_state(ReportStates.range_end)
    await message.answer("Введіть кінцеву дату діапазону.", reply_markup=date_input_menu())


@router.message(ReportStates.range_end)
async def report_range_end(message: Message, state: FSMContext, current_user: dict[str, Any]) -> None:
    parsed = _parse_date(message.text or "")
    if parsed is None:
        await message.answer("Некоректна дата. Приклад: 2026-06-10 або 10.06.2026.")
        return
    data = await state.get_data()
    date_from = data["date_from"]
    date_to = parsed
    if date_to < date_from:
        date_from, date_to = date_to, date_from
    await state.clear()
    records = await db.get_records_between(date_from, date_to)
    await _send_report(message, records, f"{date_from}--{date_to}", current_user)


@router.message(ReportStates.month_value)
async def report_month(message: Message, state: FSMContext, current_user: dict[str, Any]) -> None:
    parsed = _parse_month(message.text or "")
    if parsed is None:
        await message.answer("Некоректний місяць. Приклад: 2026-06 або 06.2026.")
        return
    year, month = parsed
    date_from, date_to = month_range(year, month)
    await state.clear()
    records = await db.get_records_between(date_from, date_to)
    await _send_report(message, records, f"{year}-{month:02d}", current_user)


@router.message(F.text == BTN_STATS)
async def stats(message: Message, current_user: dict[str, Any]) -> None:
    records = await db.get_all_records()
    await message.answer(build_stats_text(records), reply_markup=_current_user_menu(current_user))


@router.message()
async def fallback(message: Message, current_user: dict[str, Any]) -> None:
    await message.answer("Оберіть дію з меню.", reply_markup=_current_user_menu(current_user))
