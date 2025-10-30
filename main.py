from flask import Flask, render_template, send_from_directory
from datetime import datetime, timedelta
import os
import logging
from logging.handlers import RotatingFileHandler

from schedule_parser import GroupScheduleParser
from models import GroupSchedule

app = Flask(__name__)

# Создаем папку для логов если ее нет
if not os.path.exists('logs'):
    os.makedirs('logs')

# Настройка логирования
log_handler = RotatingFileHandler(
    'logs/app.log', 
    maxBytes=1024 * 1024,  # 1MB
    backupCount=10
)
log_handler.setFormatter(logging.Formatter(
    '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
))
log_handler.setLevel(logging.INFO)

# Настройка логирования для приложения
logger = logging.getLogger()
logger.setLevel(logging.INFO)
logger.addHandler(log_handler)

# Также можно оставить вывод в консоль для разработки
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(logging.Formatter(
    '%(asctime)s - %(levelname)s - %(message)s'
))
logger.addHandler(console_handler)

# Инициализация парсера при запуске
parser = GroupScheduleParser(
    "https://mgkct.minskedu.gov.by/персоналии/учащимся/расписание-занятий-на-неделю"
)
cached_schedule = None
last_update = None

def parse_date(date_str: str):
    """Парсит дату из строки формата DD.MM.YYYY"""
    if not date_str or not date_str.strip():
        return None
    try:
        date = datetime.strptime(date_str.strip(), "%d.%m.%Y")
        logger.debug(f"Успешно распарсена дата: '{date_str}' -> {date.date()}")
        return date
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
    
    target_date_str = target_date.strftime("%d.%m.%Y")
    logger.debug(f"Поиск пар для даты: {target_date_str} ({target_date.date()})")
    
    for day in schedule.days:
        logger.debug(f"Проверяем день: date='{day.date}', lessons_count={len(day.lessons)}")
        day_date = parse_date(day.date)
        if day_date:
            logger.debug(f"Сравниваем: {day_date.date()} == {target_date.date()}?")
            if day_date.date() == target_date.date():
                logger.debug(f"Найдены пары для {target_date_str}: {len(day.lessons)}")
                return day.lessons
    
    logger.debug(f"Пары для {target_date_str} не найдены")
    return []

def get_reference_dates(schedule):
    """Определяет актуальные даты для сегодня и завтра"""
    today = datetime.now()
    tomorrow = today + timedelta(days=1)
    
    logger.debug(f"Текущая дата: {today.date()}")
    logger.debug(f"Завтрашняя дата: {tomorrow.date()}")
    
    return today, tomorrow

@app.route("/")
def index():
    try:
        group_number = "99"
        global cached_schedule
        
        # Обновляем кэш расписания если он пустой или устарел
        if cached_schedule is None:
            logger.info("Загрузка расписания...")
            cached_schedule = parser.get_group_schedule(group_number)
            
            # Детальная отладка расписания
            if cached_schedule and cached_schedule.days:
                logger.info(f"Расписание загружено. Дней: {len(cached_schedule.days)}")
                for i, day in enumerate(cached_schedule.days):
                    logger.info(f"День {i}: date='{day.date}', lessons={len(day.lessons)}")
                    for j, lesson in enumerate(day.lessons):
                        logger.info(f"  Пара {j}: {lesson.time} - {lesson.subject}")
            else:
                logger.warning("Расписание пустое или не загружено")

        schedule = cached_schedule
        
        if not schedule or not schedule.days:
            logger.warning("Расписание пустое или не загружено")
            return render_template("index.html",
                schedule=None,
                group_number=group_number,
                current_date=datetime.now().strftime("%d %B %Y"),
                current_day=datetime.now().strftime("%A"),
                today_lessons=[],
                tomorrow_lessons=[],
                sorted_days=[],
                today_label="Сегодня",
                tomorrow_label="Завтра",
                current_time=datetime.now().strftime("%H:%M"),
                error="Расписание не загружено или пустое",
                now=datetime.now,
                has_lessons=False
            )

        sorted_days = sort_schedule_days(schedule.days)
        
        # Получаем даты для сегодня и завтра
        today_date, tomorrow_date = get_reference_dates(schedule)
        
        # Получаем занятия для сегодня и завтра
        today_lessons = get_lessons_by_date(schedule, today_date)
        tomorrow_lessons = get_lessons_by_date(schedule, tomorrow_date)
        
        logger.info(f"Найдено пар на сегодня: {len(today_lessons)}, на завтра: {len(tomorrow_lessons)}")

        # Формируем подписи для отображения
        today_label = f"Сегодня, {today_date.strftime('%d.%m.%Y')}"
        tomorrow_label = f"Завтра, {tomorrow_date.strftime('%d.%m.%Y')}"

        return render_template("index.html",
            schedule=schedule,
            group_number=group_number,
            current_date=datetime.now().strftime("%d %B %Y"),
            current_day=datetime.now().strftime("%A"),
            today_lessons=today_lessons,
            tomorrow_lessons=tomorrow_lessons,
            sorted_days=sorted_days,
            today_label=today_label,
            tomorrow_label=tomorrow_label,
            current_time=datetime.now().strftime("%H:%M"),
            now=datetime.now,
            has_lessons=bool(today_lessons)
        )
        
    except Exception as e:
        logger.error(f"Критическая ошибка: {str(e)}", exc_info=True)
        return render_template("index.html",
            schedule=None,
            group_number="99",
            current_date=datetime.now().strftime("%d %B %Y"),
            current_day=datetime.now().strftime("%A"),
            today_lessons=[],
            tomorrow_lessons=[],
            sorted_days=[],
            today_label="Сегодня",
            tomorrow_label="Завтра",
            current_time=datetime.now().strftime("%H:%M"),
            error=f"Ошибка загрузки расписания: {str(e)}",
            now=datetime.now,
            has_lessons=False
        )

@app.route('/static/<path:filename>')
def serve_static(filename):
    return send_from_directory('static', filename)

@app.route('/css/<path:filename>')
def serve_css(filename):
    return send_from_directory('static/css', filename)

@app.route('/js/<path:filename>')
def serve_js(filename):
    return send_from_directory('static/js', filename)

if __name__ == "__main__":
    app.run(host='0.0.0.0', port=5000)