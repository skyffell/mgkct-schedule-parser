import os
import re
import logging
from logging.handlers import RotatingFileHandler
from typing import List, Optional

import requests
from bs4 import BeautifulSoup

from models import Lesson, DaySchedule, GroupSchedule

# Создаем папку для логов если ее нет
os.makedirs('logs', exist_ok=True)

# Настройка логирования для парсера
parser_logger = logging.getLogger('schedule_parser')
parser_logger.setLevel(logging.INFO)
parser_logger.propagate = False

if not parser_logger.handlers:
    # Файловый обработчик
    file_handler = RotatingFileHandler(
        'logs/parser.log',
        maxBytes=1024 * 1024,
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setFormatter(logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    ))
    parser_logger.addHandler(file_handler)

    # Консольный обработчик
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(logging.Formatter('%(levelname)s - %(message)s'))
    parser_logger.addHandler(console_handler)

logger = parser_logger


class GroupScheduleParser:
    # Актуальное расписание звонков МГКЦТ
    # (https://mgkct.minskedu.gov.by/personnel/for-teachers/bell-schedule)
    TIME_MAP = {
        "1": "9:00–10:40",
        "2": "10:50–12:40",
        "3": "13:00–14:40",
        "4": "14:50–16:30",
        "5": "16:40–18:20",
        "6": "18:30–20:10",
    }

    TEACHER_PATTERN = re.compile(r'([А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.\s*[А-ЯЁ]\.)')

    def __init__(self, base_url: str, timeout: int = 15):
        self.base_url = base_url
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (compatible; MGKCTScheduleParser/1.0)"
        })

    def fetch_schedule(self) -> str:
        try:
            logger.info(f"Загружаем страницу: {self.base_url}")
            response = self.session.get(self.base_url, timeout=self.timeout)
            response.raise_for_status()
            if not response.encoding or response.encoding.lower() == 'iso-8859-1':
                response.encoding = response.apparent_encoding or 'utf-8'
            return response.text
        except Exception as e:
            logger.error(f"Ошибка загрузки: {e}")
            raise

    def get_group_schedule(self, group_number: str) -> Optional[GroupSchedule]:
        try:
            html = self.fetch_schedule()
            return self.parse_group_from_html(html, group_number)
        except Exception as e:
            logger.error(f"Ошибка: {e}")
            raise

    def parse_group_from_html(self, html: str, group_number: str) -> GroupSchedule:
        soup = BeautifulSoup(html, 'html.parser')

        headers = soup.find_all(['h1', 'h2', 'h3', 'h4'])
        target_header = None
        pattern = re.compile(rf'Группа\s*[-–]?\s*{re.escape(group_number)}\b')

        for header in headers:
            text = header.get_text(strip=True)
            if pattern.search(text):
                target_header = header
                break

        if not target_header:
            raise ValueError(f"Группа {group_number} не найдена")

        table = target_header.find_next('table')
        if not table:
            raise ValueError("Таблица с расписанием не найдена")

        return self._parse_table(table, target_header.get_text(strip=True), group_number)

    def _parse_table(self, table: BeautifulSoup, full_group_name: str, group_number: str) -> GroupSchedule:
        rows = table.find_all('tr')
        if len(rows) < 2:
            raise ValueError("Недостаточно строк в таблице")

        # Извлекаем информацию о днях из первой строки с объединенными ячейками
        day_info = self._extract_day_info_from_colspan(rows[0])
        if not day_info:
            raise ValueError("Не удалось определить дни недели в таблице")

        logger.info(f"Найдены дни: {day_info}")

        lessons_by_day = {day[0]: [] for day in day_info}
        cols_per_day = 2
        total_expected_cols = 1 + len(day_info) * cols_per_day

        # Парсим занятия, начиная со второй строки (подзаголовок отсеивается по isdigit)
        for row in rows[1:]:
            cols = row.find_all(['td', 'th'])
            if not cols:
                continue

            lesson_number = cols[0].get_text(strip=True)
            if not lesson_number.isdigit():
                continue

            if len(cols) < total_expected_cols:
                logger.warning(
                    f"Недостаточно колонок в строке: ожидалось {total_expected_cols}, найдено {len(cols)}"
                )
                continue

            for i, (day_name, date_str) in enumerate(day_info):
                subject_col_index = 1 + i * cols_per_day
                room_col_index = 2 + i * cols_per_day

                subject_raw = self._normalize_cell_text(cols[subject_col_index])
                room_cell = self._normalize_cell_text(cols[room_col_index]) if room_col_index < len(cols) else ""
                if room_cell in ['-', '--']:
                    room_cell = ""

                if subject_raw and subject_raw not in ['-', '--']:
                    teachers = self._extract_teachers(subject_raw)
                    teacher_str = ", ".join(teachers)

                    if "ФЗКиЗ" in subject_raw or len(teachers) != 1:
                        subject_clean = subject_raw
                    else:
                        subject_clean = re.sub(r'\s+', ' ', subject_raw.replace(teachers[0], '')).strip()

                    lesson = Lesson(
                        date=date_str,
                        day_of_week=day_name,
                        time=self.TIME_MAP.get(lesson_number, f"Пара {lesson_number}"),
                        subject=subject_clean,
                        teacher=teacher_str,
                        classroom=room_cell
                    )
                    lessons_by_day[day_name].append(lesson)

        date_map = dict(day_info)
        days_schedule = [
            DaySchedule(
                date=date_map.get(day_name, ""),
                day_of_week=day_name,
                lessons=lessons
            )
            for day_name, lessons in lessons_by_day.items()
        ]

        week_range = (
            f"{day_info[0][1]} — {day_info[-1][1]}"
            if len(day_info) >= 2
            else day_info[0][1]
        )

        return GroupSchedule(
            group=full_group_name,
            group_number=group_number,
            week_range=week_range,
            days=days_schedule
        )

    @staticmethod
    def _normalize_cell_text(cell) -> str:
        text = cell.get_text(separator=' ', strip=True)
        return re.sub(r'\s+', ' ', text).strip()

    def _extract_day_info_from_colspan(self, header_row: BeautifulSoup) -> List[tuple]:
        """Извлекает информацию о днях недели и датах из строки с объединенными ячейками"""
        day_info = []
        cells = header_row.find_all(['td', 'th'])

        for cell in cells:
            if cell.get_text(strip=True) == '№':
                continue

            colspan_raw = cell.get('colspan')
            if not colspan_raw:
                continue

            try:
                colspan = int(colspan_raw)
            except (TypeError, ValueError):
                continue

            if colspan == 2:
                cell_text = self._normalize_cell_text(cell)
                day_match = re.match(r'^([А-Яа-яЁё]+),\s*(\d{2}\.\d{2}\.\d{4})$', cell_text)
                if day_match:
                    day_name = day_match.group(1)
                    date_str = day_match.group(2)
                    day_info.append((day_name, date_str))
                    logger.info(f"Найден день: {day_name}, дата: {date_str}")
                else:
                    logger.warning(f"Не удалось распарсить день и дату из: '{cell_text}'")

        return day_info

    def _extract_teachers(self, text: str) -> List[str]:
        matches = self.TEACHER_PATTERN.findall(text)
        unique: List[str] = []
        for match in matches:
            normalized = re.sub(r'\s+', ' ', match).strip()
            if normalized not in unique:
                unique.append(normalized)
        return unique

    def _extract_teacher(self, text: str) -> str:
        teachers = self._extract_teachers(text)
        return ", ".join(teachers)

    def extract_available_groups_from_html(self, html: str) -> List[str]:
        soup = BeautifulSoup(html, 'html.parser')
        groups = set()
        for header in soup.find_all(['h1', 'h2', 'h3', 'h4']):
            text = header.get_text(strip=True)
            match = re.search(r'Группа\s*[-–]?\s*(\d{2,3})', text)
            if match:
                groups.add(match.group(1))
        return sorted(groups, key=lambda g: int(g))

    def get_available_groups(self) -> List[str]:
        try:
            html = self.fetch_schedule()
            return self.extract_available_groups_from_html(html)
        except Exception as e:
            logger.error(f"Ошибка: {e}")
            return []
