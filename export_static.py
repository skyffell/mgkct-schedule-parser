import json
import os
import shutil
from datetime import datetime, timezone

from schedule_parser import GroupScheduleParser

SCHEDULE_URL = os.getenv(
    "SCHEDULE_URL",
    "https://mgkct.minskedu.gov.by/personnel/for-students/weekly-timetable",
)
OUT_DIR = os.getenv("OUT_DIR", "docs")


def main():
    parser = GroupScheduleParser(SCHEDULE_URL)
    html = parser.fetch_schedule()
    groups = parser.extract_available_groups_from_html(html)

    if not groups:
        raise RuntimeError("Не удалось найти ни одной группы на странице расписания")

    schedules = {}
    for group in groups:
        try:
            sched = parser.parse_group_from_html(html, group)
            schedules[group] = sched.model_dump()
        except Exception as exc:
            print(f"Skipping group {group}: {exc}")

    if not schedules:
        raise RuntimeError("Не удалось распарсить расписание ни для одной группы")

    data_dir = os.path.join(OUT_DIR, "data")
    css_dir = os.path.join(OUT_DIR, "assets", "css")
    os.makedirs(data_dir, exist_ok=True)
    os.makedirs(css_dir, exist_ok=True)

    # Копируем актуальные стили из Flask-приложения
    for filename in ("tokens.css", "main.css"):
        src = os.path.join("static", "css", filename)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(css_dir, filename))

    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "default_group": "99" if "99" in schedules else next(iter(schedules)),
        "groups": list(schedules.keys()),
        "schedules": schedules,
    }

    out_path = os.path.join(data_dir, "schedule.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

    print(f"Exported {len(schedules)} groups to {out_path}")


if __name__ == "__main__":
    main()
