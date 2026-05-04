from google.oauth2.service_account import Credentials
import gspread

from app.config import (
    GOOGLE_CREDENTIALS_FILE,
    # оставлены для обратной совместимости
    SHEET_KEY,
    WORKSHEET_NAME,
    SHEETS_INFO,
)

def _create_client():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets.readonly",
        "https://www.googleapis.com/auth/drive.readonly",
    ]
    creds = Credentials.from_service_account_file(
        GOOGLE_CREDENTIALS_FILE, scopes=scopes
    )
    return gspread.authorize(creds)


def get_sheets(category: str | None = None):
    """Возвращает итератор (sheet, category) для каждой конфигурации.

    Если передан параметр `category`, фильтрует только по нему (с учётом
    регистра и пробелов).
    Поддерживается как новый режим (SHEETS_INFO), так и старый одинарный
    SHEET_KEY/WORKSHEET_NAME для совместимости.
    """
    client = _create_client()

    def _normalize(s: str) -> str:
        return s.strip().casefold()

    norm_category = _normalize(category) if category else None

    if SHEETS_INFO:
        for info in SHEETS_INFO:
            cat = info.get("category")
            if norm_category and cat and _normalize(cat) != norm_category:
                continue
            try:
                sheet = client.open_by_key(info["key"]).worksheet(info.get("worksheet"))
            except Exception:
                # если что-то упало, пропускаем, но не даём краху
                continue
            yield sheet, cat
    else:
        # старый режим
        if category is None:
            yield client.open_by_key(SHEET_KEY).worksheet(WORKSHEET_NAME), None
        # иначе ничего не возвращаем

import re
from typing import List

# ---------- варианты названий столбцов (рус / каз) ----------
_IIN_COLUMNS = [
    "БИН или ИИН",
    "БСН или ИИН",
    "ИИН или БИН",
    "БИН немесе ЖСН",
    "БСН немесе ЖСН",
    "ЖСН немесе БСН",
]
_PROJECT_COLUMNS = [
    "Название кинопроекта",
    "Название кинопроекта (название сценария)",
    "Киножобаның атауы",
    "Киножобаның атауы (сценарий атауы)",
]
_FILM_TYPE_COLUMNS = [
    "Вид фильма",
    "Фильмнің түрі",
    "Фильмнің категориясы:",
]
_TIMESTAMP_COLUMNS = ["Отметка времени"]


def _normalize_header(value: str) -> str:
    """Нормализует заголовки Google Forms без привязки к пробелам и двоеточию."""
    return " ".join(str(value).strip().rstrip(":").casefold().split())


def _first_match(row: dict, keys: list[str], default: str = "") -> str:
    """Возвращает значение первого найденного ключа из *keys* в *row*."""
    for k in keys:
        val = row.get(k)
        if val not in (None, ""):
            return str(val)

    wanted = {_normalize_header(k) for k in keys}
    for row_key, val in row.items():
        if _normalize_header(row_key) in wanted and val not in (None, ""):
            return str(val)

    return default


def get_categories() -> List[str]:
    """Возвращает упорядоченный список уникальных категорий из конфигурации.
    Пустые категории отброшены; если в списке нет ни одной, возвращается [''].
    """
    cats = []
    for _, cat in get_sheets():
        if cat and cat not in cats:
            cats.append(cat)
    return cats if cats else [""]



def _extract_digits(value: str) -> str:
    """Извлекает только цифры из строки: 'БИН 030640011488' -> '030640011488'"""
    return re.sub(r"\D", "", str(value))


def find_all_by_iin(iin: str):
    """Возвращает список всех записей по IIN/BIN по всем листам/категориям.

    Каждый найденный словарь дополняется ключами:
      _project  — название кинопроекта (авто-определение рус/каз столбца)
      _category — вид фильма из строки таблицы или категория из конфигурации
    """
    found = []
    seen = set()
    for sheet, cat in get_sheets():
        rows = sheet.get_all_records(numericise_ignore=['all'])
        for row in rows:
            # ИИН/БИН — ищем в нескольких возможных столбцах
            iin_value = _first_match(row, _IIN_COLUMNS)
            cell_digits = _extract_digits(iin_value).zfill(12)
            if cell_digits == iin:
                row["_project"] = _first_match(row, _PROJECT_COLUMNS, "—")
                # Вид фильма берём из строки формы, а конфиг используем как запасной вариант.
                row["_category"] = _first_match(row, _FILM_TYPE_COLUMNS) or cat or "—"
                marker = (
                    _first_match(row, _TIMESTAMP_COLUMNS),
                    cell_digits,
                    row["_project"],
                    row["_category"],
                )
                if marker in seen:
                    continue
                seen.add(marker)
                found.append(row)
    return found
