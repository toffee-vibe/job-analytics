"""Догрузка навыков и даты публикации со страницы вакансии.

Скиллы и дата берутся со страницы вакансии, поэтому для больших сборов это
отдельный проход. Вакансии старше MAX_AGE_DAYS удаляются.
"""
import json
import re
import sys
import time

sys.path.insert(0, ".")

from app import store
from app.sources.common import is_fresh, strip_tags
from app.sources.hhlike import fetch

LIMIT = int(sys.argv[1]) if len(sys.argv) > 1 else 2000


def main():
    rows = store.db().execute(
        "SELECT id, url FROM vacancies"
        " WHERE (skills IS NULL OR skills='[]' OR published_at IS NULL)"
        " AND (url LIKE '%hh.ru/vacancy/%' OR url LIKE '%zarplata.ru/vacancy/%')"
        " LIMIT ?", (LIMIT,)).fetchall()
    done = dropped = 0
    for row in rows:
        try:
            html = fetch(row["url"])
        except Exception:
            time.sleep(0.3)
            continue
        skills = re.findall(r'data-qa="skills-element"[^>]*>(.*?)</li>', html, re.S)
        skills = [strip_tags(s) for s in skills if strip_tags(s)]
        dm = re.search(r'"datePosted"\s*:\s*"([^"]+)"', html)
        published = dm.group(1)[:19] if dm else None
        with store._lock:
            if published and not is_fresh(published):
                store.db().execute("DELETE FROM vacancies WHERE id=?", (row["id"],))
                store.db().commit()
                dropped += 1
                continue
            if skills:
                store.db().execute(
                    "UPDATE vacancies SET skills=?, published_at=COALESCE(?, published_at) WHERE id=?",
                    (json.dumps(skills, ensure_ascii=False), published, row["id"]))
            elif published:
                store.db().execute(
                    "UPDATE vacancies SET published_at=? WHERE id=?", (published, row["id"]))
            store.db().commit()
        done += 1
        if done % 50 == 0:
            print("обработано", done, "удалено старых", dropped, flush=True)
        time.sleep(0.2)
    print("готово: обработано", done, "удалено старых", dropped, flush=True)


main()
