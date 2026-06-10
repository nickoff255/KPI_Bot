from aiogram.fsm.state import State, StatesGroup


class AddRecordStates(StatesGroup):
    work_date = State()
    project_number = State()
    panels_count = State()
    mount_type = State()
    workers = State()
    confirm = State()


class SearchStates(StatesGroup):
    search_type = State()
    search_value = State()


class EditRecordStates(StatesGroup):
    search_type = State()
    search_value = State()
    new_value = State()


class DeleteRecordStates(StatesGroup):
    search_type = State()
    search_value = State()


class ReportStates(StatesGroup):
    period = State()
    date_value = State()
    range_start = State()
    range_end = State()
    month_value = State()


class AdminUserStates(StatesGroup):
    waiting_telegram_id = State()
