from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from config import settings
from database import Database

REPORT_HEADERS = [
    "ID",
    "Дата",
    "Номер проєкту",
    "Кількість панелей",
    "Тип кріплення",
    "Працівники",
    "Автор",
    "Час створення",
]


def format_record(record: dict[str, Any]) -> str:
    return (
        f"#{record['id']}\n"
        f"Дата: {record['work_date']}\n"
        f"Номер проєкту: {record['project_number']}\n"
        f"Кількість панелей: {record['panels_count']}\n"
        f"Тип кріплення: {record['mount_type']}\n"
        f"Працівники: {record['workers']}\n"
        f"Автор: {record.get('author_username') or record.get('author_telegram_id')}\n"
        f"Створено: {record['created_at']}"
    )


def compact_record(record: dict[str, Any]) -> str:
    return (
        f"#{record['id']} | {record['work_date']} | {record['project_number']} | "
        f"{record['panels_count']} панелей | {record['mount_type']} | {record['workers']}"
    )


def build_stats_text(records: list[dict[str, Any]]) -> str:
    stats = Database.build_stats(records)
    lines = [
        "📊 Статистика",
        f"Кількість записів: {stats['records_count']}",
        f"Кількість проєктів: {stats['projects_count']}",
        f"Кількість встановлених панелей: {stats['total_panels']}",
        "",
        "Типи кріплення:",
    ]

    if stats["mount_types"]:
        lines.extend(f"• {name}: {count}" for name, count in stats["mount_types"].items())
    else:
        lines.append("• Немає даних")

    lines.extend(["", "Працівники:"])
    if stats["workers"]:
        lines.extend(f"• {name}: {panels} панелей" for name, panels in stats["workers"].items())
    else:
        lines.append("• Немає даних")

    return "\n".join(lines)


def _safe_filename_part(value: str) -> str:
    allowed = []
    for char in value:
        if char.isalnum() or char in {"-", "_"}:
            allowed.append(char)
        else:
            allowed.append("-")
    return "".join(allowed).strip("-") or "report"


def _apply_table_style(ws) -> None:
    header_fill = PatternFill(fill_type="solid", fgColor="D9EAF7")
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)

    for column_index, column_cells in enumerate(ws.columns, start=1):
        max_length = 0
        for cell in column_cells:
            value = "" if cell.value is None else str(cell.value)
            max_length = max(max_length, len(value))
        width = min(max(max_length + 2, 12), 45)
        ws.column_dimensions[get_column_letter(column_index)].width = width

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def create_excel_report(records: list[dict[str, Any]], title: str) -> Path:
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    now_part = datetime.now(settings.timezone).strftime("%Y%m%d-%H%M%S")
    file_name = f"kpi-{_safe_filename_part(title)}-{now_part}-{uuid4().hex[:8]}.xlsx"
    output_path = settings.reports_dir / file_name

    wb = Workbook()
    ws = wb.active
    ws.title = "Дані"
    ws.append(REPORT_HEADERS)

    for record in records:
        ws.append(
            [
                record["id"],
                record["work_date"],
                record["project_number"],
                int(record["panels_count"]),
                record["mount_type"],
                record["workers"],
                record.get("author_username") or record.get("author_telegram_id"),
                record["created_at"],
            ]
        )

    _apply_table_style(ws)

    stats = Database.build_stats(records)
    summary = wb.create_sheet("Статистика")
    summary.append(["Показник", "Значення"])
    summary.append(["Кількість записів", stats["records_count"]])
    summary.append(["Кількість проєктів", stats["projects_count"]])
    summary.append(["Кількість панелей", stats["total_panels"]])
    summary.append([])
    summary.append(["Тип кріплення", "Кількість записів"])
    for mount_type, count in stats["mount_types"].items():
        summary.append([mount_type, count])
    summary.append([])
    summary.append(["Працівник", "Кількість панелей"])
    for worker, panels in stats["workers"].items():
        summary.append([worker, panels])

    for row in summary.iter_rows():
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    summary.column_dimensions["A"].width = 32
    summary.column_dimensions["B"].width = 24
    summary["A1"].font = Font(bold=True)
    summary["B1"].font = Font(bold=True)

    meta = wb.create_sheet("Інформація")
    meta.append(["Назва звіту", title])
    meta.append(["Дата формування", datetime.now(settings.timezone).replace(microsecond=0).isoformat()])
    meta.append(["Кількість записів", len(records)])
    meta.column_dimensions["A"].width = 24
    meta.column_dimensions["B"].width = 50

    wb.save(output_path)
    return output_path


def month_range(year: int, month: int) -> tuple[str, str]:
    start = date(year, month, 1)
    if month == 12:
        end = date(year, 12, 31)
    else:
        end = date(year, month + 1, 1).toordinal() - 1
        end = date.fromordinal(end)
    return start.isoformat(), end.isoformat()
