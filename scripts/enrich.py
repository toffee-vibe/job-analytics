"""Догрузка навыков и даты публикации со страницы вакансии.

Скиллы и дата берутся со страницы вакансии — это отдельный проход,
он не блокирует сбор и не входит в домен: только обогащение данных.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from job_analytics.infrastructure.persistence.sqlite.repository import SqliteDatabase
from job_analytics.infrastructure.scrapers.common import is_fresh, strip_tags
from job_analytics.infrastructure.scrapers.hhlike import fetch

DEFAULT_DB = "data/app.db"


def main() -> None:
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
    db = SqliteDatabase(os.environ.get("JOB_DB", DEFAULT_DB)).connection()
    rows = db.execute(
        "SELECT id, url FROM vacancies"
        " WHERE (skills IS NULL OR skills='[]' OR published_at IS NULL)"
        " AND (url LIKE '%hh.ru/vacancy/%' OR url LIKE '%zarplata.ru/vacancy/%')"
        " LIMIT ?", (limit,)).fetchall()
    done = dropped = 0
    for row in rows:
        try:
            html = fetch(row["url"])
        except Exception:
            time.sleep(0.3)
            continue
        skills = re.findall(r'data-qa="skills-element"[^>]*>(.*?)</li>', html, re.S)
        skills = [strip_tags(s) for s in skills if strip_tags(s)]
        match = re.search(r'"datePosted"\s*:\s*"([^"]+)"', html)
        published = match.group(1)[:19] if match else None

        if published and not is_fresh(published):
            db.execute("DELETE FROM vacancies WHERE id=?", (row["id"],))
            db.commit()
            dropped += 1
            continue
        if skills:
            db.execute(
                "UPDATE vacancies SET skills=?, published_at=COALESCE(?, published_at) WHERE id=?",
                (json.dumps(skills, ensure_ascii=False), published, row["id"]))
        elif published:
            db.execute("UPDATE vacancies SET published_at=? WHERE id=?", (published, row["id"]))
        db.commit()
        done += 1
        if done % 50 == 0:
            print("обработано", done, "удалено старых", dropped, flush=True)
        time.sleep(0.2)
    print("готово: обработано", done, "удалено старых", dropped, flush=True)


if __name__ == "__main__":
    main()
