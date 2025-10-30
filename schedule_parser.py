import requests
from bs4 import BeautifulSoup
import logging
from logging.handlers import RotatingFileHandler
from typing import List, Optional
from models import Lesson, DaySchedule, GroupSchedule
import re
from datetime import datetime, timedelta
import os

# Создаем папку для логов если ее нет
if not os.path.exists('logs'):
    os.makedirs('logs')

# Настройка логирования для парсера
parser_logger = logging.getLogger('schedule_parser')
parser_logger.setLevel(logging.INFO)

# Файловый обработчик
file_handler = RotatingFileHandler(
    'logs/parser.log',
    maxBytes=1024 * 1024,
    backupCount=5
)
file_handler.setFormatter(logging.Formatter(
    '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
))
parser_logger.addHandler(file_handler)

# Консольный обработчик (опционально)
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(logging.Formatter('%(levelname)s - %(message)s'))
parser_logger.addHandler(console_handler)

logger = parser_logger

class GroupScheduleParser:
    def __init__(self, base_url: str):
        self.base_url = base_url
        self.session = requests.Session()

    def fetch_schedule(self) -> str:
        try:
            logger.info(f"Загружаем страницу: {self.base_url}")
            response = self.session.get(self.base_url)
            response.raise_for_status()
            return response.text
        except Exception as e:
            logger.error(f"Ошибка загрузки: {e}")
            raise

    def get_group_schedule(self, group_number: str) -> Optional[GroupSchedule]:
        try:
            html = self.fetch_schedule()
            soup = BeautifulSoup(html, 'html.parser')

            headers = soup.find_all(['h1', 'h2', 'h3', 'h4'])
            target_header = None

            for header in headers:
                text = header.get_text().strip()
                if re.search(rf'Группа\s*[-–]?\s*{group_number}\b', text):
                    target_header = header
                    break

            if not target_header:
                raise Exception(f"Группа {group_number} не найдена")

            table = target_header.find_next('table')
            if not table:
                raise Exception("Таблица с расписанием не найдена")

            return self._parse_table(table, target_header.get_text().strip(), group_number)

        except Exception as e:
            logger.error(f"Ошибка: {e}")
            raise

    def _parse_table(self, table: BeautifulSoup, full_group_name: str, group_number: str) -> GroupSchedule:
        rows = table.find_all('tr')
        if len(rows) < 2:
            raise Exception("Недостаточно строк в таблице")

        # Извлекаем информацию о днях из первой строки с объединенными ячейками
        day_info = self._extract_day_info_from_colspan(rows[0])
        
        logger.info(f"Найдены дни: {day_info}")

        lessons_by_day = {day[0]: [] for day in day_info}

        time_map = {
            "1": "8:00-9:30",
            "2": "9:40-11:10",
            "3": "11:20-12:50",
            "4": "13:30-15:00",
            "5": "15:10-16:40",
            "6": "16:50-18:20",
            "7": "18:30-20:00"
        }

        # Парсим занятия, начиная со второй строки (после заголовка с днями)
        for row in rows[1:]:
            cols = row.find_all(['td', 'th'])
            if len(cols) < 1:
                continue

            lesson_number = cols[0].get_text().strip()
            if not lesson_number.isdigit():
                continue

            # В этой структуре каждая пара дней занимает 2 колонки (предмет + аудитория)
            # Но так как у нас объединенные заголовки, нужно правильно распределить колонки
            total_days = len(day_info)
            cols_per_day = 2
            total_expected_cols = 1 + total_days * cols_per_day

            if len(cols) < total_expected_cols:
                logger.warning(f"Недостаточно колонок в строке: ожидалось {total_expected_cols}, найдено {len(cols)}")
                continue

            for i, (day_name, date_str) in enumerate(day_info):
                subject_col_index = 1 + i * cols_per_day
                room_col_index = 2 + i * cols_per_day

                if subject_col_index >= len(cols):
                    continue

                subject_raw = cols[subject_col_index].get_text().strip()
                
                room_cell = ""
                if room_col_index < len(cols):
                    room_cell = cols[room_col_index].get_text().strip()

                if subject_raw and subject_raw not in ['-', '--', '']:
                    teacher = self._extract_teacher(subject_raw)

                    if "ФЗКиЗ" in subject_raw:
                        subject_clean = subject_raw
                    else:
                        subject_clean = subject_raw.replace(teacher, '').strip() if teacher else subject_raw

                    lesson = Lesson(
                        date=date_str,
                        day_of_week=day_name,
                        time=time_map.get(lesson_number, f"Пара {lesson_number}"),
                        subject=subject_clean,
                        teacher=teacher,
                        classroom=room_cell
                    )
                    lessons_by_day[day_name].append(lesson)

        days_schedule = []
        for day_name, lessons in lessons_by_day.items():
            # Находим дату для этого дня
            date_for_day = ""
            for day_info_name, date_str in day_info:
                if day_info_name == day_name:
                    date_for_day = date_str
                    break
            
            days_schedule.append(DaySchedule(
                date=date_for_day,
                day_of_week=day_name,
                lessons=lessons
            ))

        return GroupSchedule(
            group=full_group_name,
            group_number=group_number,
            week_range="Неделя",
            days=days_schedule
        )

    def _extract_day_info_from_colspan(self, header_row: BeautifulSoup) -> List[tuple]:
        """Извлекает информацию о днях недели и датах из строки с объединенными ячейками"""
        day_info = []
        
        # Ищем все ячейки с colspan (объединенные колонки)
        cells = header_row.find_all(['td', 'th'])
        
        for cell in cells:
            # Пропускаем первую ячейку с №
            if cell.get_text().strip() == '№':
                continue
                
            # Проверяем, есть ли colspan (объединение колонок)
            colspan = cell.get('colspan')
            if colspan and int(colspan) == 2:  # Объединение для дня недели + даты
                cell_text = cell.get_text().strip()
                
                # Парсим день недели и дату из текста
                day_match = re.match(r'^([А-Яа-я]+),\s*(\d{2}\.\d{2}\.\d{4})$', cell_text)
                if day_match:
                    day_name = day_match.group(1)  # Понедельник, Вторник и т.д.
                    date_str = day_match.group(2)  # 27.10.2025
                    day_info.append((day_name, date_str))
                    logger.info(f"Найден день: {day_name}, дата: {date_str}")
                else:
                    logger.warning(f"Не удалось распарсить день и дату из: '{cell_text}'")
        
        return day_info

    def _extract_teacher(self, text: str) -> str:
        patterns = [
            r'([А-Я][а-я]+ [А-Я]\.[А-Я]\.)',
            r'([А-Я][а-я]+ [А-Я]\. [А-Я]\.)',
            r'([А-Я][а-я]+ [А-Я][а-я]+)',
        ]
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(1)
        return ""

    def get_available_groups(self) -> List[str]:
        try:
            html = self.fetch_schedule()
            soup = BeautifulSoup(html, 'html.parser')

            groups = []
            headers = soup.find_all(['h1', 'h2', 'h3', 'h4'])

            for header in headers:
                text = header.get_text().strip()
                match = re.search(r'Группа\s*[-–]?\s*(\d{2,3})', text)
                if match:
                    groups.append(match.group(1))

            return list(set(groups))
        except Exception as e:
            logger.error(f"Ошибка: {e}")
            return []