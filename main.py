import os
import re
import time
import logging
import threading
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler

from flask import Flask, render_template, request

from schedule_parser import GroupScheduleParser

app = Flask(__name__)

# Создаем папку для логов если ее нет
os.makedirs('logs', exist_ok=True)

# Настройка логирования
logger = logging.getLogger('schedule_app')
logger.setLevel(logging.INFO)
logger.propagate = False

if not logger.handlers:
    log_handler = RotatingFileHandler(
        'logs/app.log',
        maxBytes=1024 * 1024,  # 1MB
        backupCount=10,
        encoding='utf-8'
    )
    log_handler.setFormatter(logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    ))
    log_handler.setLevel(logging.INFO)
    logger.addHandler(log_handler)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(logging.Formatter(
        '%(asctime)s - %(levelname)s - %(message)s'
    ))
    logger.addHandler(console_handler)

SCHEDULE_URL = os.getenv(
    "SCHEDULE_URL",
    "https://mgkct.minskedu.gov.by/personnel/for-students/weekly-timetable"
)
DEFAULT_GROUP = os.getenv("DEFAULT_GROUP", "99")
CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "900"))

parser = GroupScheduleParser(SCHEDULE_URL)

# Потокобезопасный кэш HTML страницы, списка групп и расписания по группам
_cache_lock = threading.Lock()
_cached_html = None
_cached_groups = []
_cached_schedules = {}
_last_update = 0.0


def _refresh_html_if_needed(force: bool = False):
    global _cached_html, _cached_groups, _cached_schedules, _last_update
    now = time.monotonic()
    with _cache_lock:
        if not force and _cached_html is not None and (now - _last_update) < CACHE_TTL_SECONDS:
            return _cached_html, _cached_groups

    html = parser.fetch_schedule()
    groups = parser.extract_available_groups_from_html(html)

    with _cache_lock:
        _cached_html = html
        _cached_groups = groups
        _cached_schedules = {}
        _last_update = time.monotonic()
    logger.info(f"Кэш расписания обновлён. Доступных групп: {len(groups)}")
    return html, groups


def get_schedule_data(group_number: str):
    html, groups = _refresh_html_if_needed()

    with _cache_lock:
        cached = _cached_schedules.get(group_number)
    if cached is not None:
        return cached, groups

    schedule = parser.parse_group_from_html(html, group_number)
    with _cache_lock:
        _cached_schedules[group_number] = schedule
    return schedule, groups


def parse_date(date_str: str):
    """Парсит дату из строки формата DD.MM.YYYY"""
    if not date_str or not date_str.strip():
        return None
    try:
        return datetime.strptime(date_str.strip(), "%d.%m.%Y")
    except (ValueError, AttributeError) as e:
        logger.warning(f"Ошибка парсинга даты '{date_str}': {e}")
        return None


def sort_schedule_days(days):
    """Сортирует дни расписания по дате"""
    return sorted(days, key=lambda d: parse_date(d.date) or datetime.max)


def get_lessons_by_date(schedule, target_date: datetime):
    """Возвращает занятия для указанной даты"""
    if not schedule or not schedule.days:
        return []

    for day in schedule.days:
        day_date = parse_date(day.date)
        if day_date and day_date.date() == target_date.date():
            return day.lessons

    return []


def get_reference_dates():
    """Определяет актуальные даты для сегодня и завтра"""
    today = datetime.now()
    tomorrow = today + timedelta(days=1)
    return today, tomorrow


def sanitize_group_number(raw: str) -> str:
    candidate = (raw or "").strip()
    if re.fullmatch(r"\d{1,3}", candidate):
        return candidate
    return DEFAULT_GROUP


@app.route("/")
def index():
    group_number = sanitize_group_number(request.args.get("group", DEFAULT_GROUP))
    today_date, tomorrow_date = get_reference_dates()
    today_label = f"Пары сегодня ({today_date.strftime('%d.%m.%Y')})"
    tomorrow_label = f"Пары завтра ({tomorrow_date.strftime('%d.%m.%Y')})"

    try:
        schedule, available_groups = get_schedule_data(group_number)

        if not schedule or not schedule.days:
            logger.warning(f"Расписание для группы {group_number} пустое")
            return render_template(
                "index.html",
                schedule=None,
                group_number=group_number,
                available_groups=available_groups,
                current_date=today_date.strftime("%d.%m.%Y"),
                current_day=today_date.strftime("%A"),
                today_lessons=[],
                tomorrow_lessons=[],
                sorted_days=[],
                today_label=today_label,
                tomorrow_label=tomorrow_label,
                error="Расписание временно недоступно или пустое.",
                now=datetime.now,
            )

        sorted_days = sort_schedule_days(schedule.days)
        today_lessons = get_lessons_by_date(schedule, today_date)
        tomorrow_lessons = get_lessons_by_date(schedule, tomorrow_date)

        logger.info(
            f"Группа {group_number}: найдено пар на сегодня — {len(today_lessons)}, "
            f"на завтра — {len(tomorrow_lessons)}"
        )

        return render_template(
            "index.html",
            schedule=schedule,
            group_number=group_number,
            available_groups=available_groups,
            current_date=today_date.strftime("%d.%m.%Y"),
            current_day=today_date.strftime("%A"),
            today_lessons=today_lessons,
            tomorrow_lessons=tomorrow_lessons,
            sorted_days=sorted_days,
            today_label=today_label,
            tomorrow_label=tomorrow_label,
            now=datetime.now,
        )

    except ValueError as e:
        logger.warning(f"Ошибка данных для группы {group_number}: {e}")
        with _cache_lock:
            groups = list(_cached_groups)
        return render_template(
            "index.html",
            schedule=None,
            group_number=group_number,
            available_groups=groups,
            current_date=today_date.strftime("%d.%m.%Y"),
            current_day=today_date.strftime("%A"),
            today_lessons=[],
            tomorrow_lessons=[],
            sorted_days=[],
            today_label=today_label,
            tomorrow_label=tomorrow_label,
            error=f"Не удалось найти расписание для группы {group_number}.",
            now=datetime.now,
        ), 404

    except Exception:
        logger.exception("Критическая ошибка при загрузке расписания")
        with _cache_lock:
            groups = list(_cached_groups)
        return render_template(
            "index.html",
            schedule=None,
            group_number=group_number,
            available_groups=groups,
            current_date=today_date.strftime("%d.%m.%Y"),
            current_day=today_date.strftime("%A"),
            today_lessons=[],
            tomorrow_lessons=[],
            sorted_days=[],
            today_label=today_label,
            tomorrow_label=tomorrow_label,
            error="Не удалось загрузить расписание с сайта колледжа. Попробуйте позже.",
            now=datetime.now,
        ), 502


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(host='0.0.0.0', port=port, debug=debug)
