"""Догрузка навыков и даты публикации со страницы вакансии.

Отдельный проход: не блокирует сбор, пишет напрямую в базу через SQLAlchemy.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from selectolax.lexbor import LexborHTMLParser as HTMLParser
from sqlalchemy import delete, select, update

from job_analytics.infrastructure.persistence.sqlalchemy.engine import make_engine
from job_analytics.infrastructure.persistence.sqlalchemy.models import vacancies
from job_analytics.infrastructure.scrapers.common import is_fresh
from job_analytics.infrastructure.scrapers.hhlike import fetch

DEFAULT_DB = "data/app.db"


def main() -> None:
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
    engine = make_engine(os.environ.get("JOB_DB", DEFAULT_DB))

    with engine.connect() as conn:
        rows = conn.execute(
            select(vacancies.c.id, vacancies.c.url)
            .where((vacancies.c.skills.is_(None)) | (vacancies.c.skills == "[]")
                   | (vacancies.c.published_at.is_(None)))
            .where(vacancies.c.url.like("%hh.ru/vacancy/%"))
            .limit(limit)
        ).all()

    done = dropped = 0
    for row in rows:
        try:
            html = fetch(row.url)
        except Exception:
            time.sleep(0.3)
            continue

        tree = HTMLParser(html)
        skills = [node.text(strip=True) for node in tree.css('[data-qa="skills-element"]')]
        skills = [s for s in dict.fromkeys(skills) if s]
        match = re.search(r'"datePosted"\s*:\s*"([^"]+)"', html)
        published = match.group(1)[:19] if match else None

        with engine.begin() as conn:
            if published and not is_fresh(published):
                conn.execute(delete(vacancies).where(vacancies.c.id == row.id))
                dropped += 1
                continue
            values = {}
            if skills:
                values["skills"] = json.dumps(skills, ensure_ascii=False)
            if published:
                values["published_at"] = published
            if values:
                conn.execute(update(vacancies).where(vacancies.c.id == row.id).values(**values))
        done += 1
        if done % 50 == 0:
            print("обработано", done, "удалено старых", dropped, flush=True)
        time.sleep(0.2)
    print("готово: обработано", done, "удалено старых", dropped, flush=True)


if __name__ == "__main__":
    main()
