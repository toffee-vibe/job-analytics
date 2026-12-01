"""Догрузка навыков для вакансий, у которых они не разобраны.

Скиллы берутся со страницы вакансии, поэтому для больших сборов это
отдельный проход: медленно, но не блокирует сбор.
"""
import json
import re
import sys
import time

sys.path.insert(0, ".")

from app import store
from app.sources.common import strip_tags
from app.sources.hhlike import fetch

LIMIT = int(sys.argv[1]) if len(sys.argv) > 1 else 2000


def main():
    rows = store.db().execute(
        "SELECT id, url, source FROM vacancies WHERE (skills IS NULL OR skills='[]') LIMIT ?",
        (LIMIT,)).fetchall()
    done = 0
    for row in rows:
        url = row["url"]
        if "hh.ru" not in url and "zarplata.ru" not in url:
            continue
        try:
            html = fetch(url)
        except Exception:
            time.sleep(0.3)
            continue
        skills = re.findall(r'data-qa="skills-element"[^>]*>(.*?)</li>', html, re.S)
        skills = [strip_tags(s) for s in skills if strip_tags(s)]
        if not skills:
            time.sleep(0.2)
            continue
        with store._lock:
            store.db().execute("UPDATE vacancies SET skills=? WHERE id=?",
                               (json.dumps(skills, ensure_ascii=False), row["id"]))
            store.db().commit()
        done += 1
        if done % 25 == 0:
            print("обогащено", done, flush=True)
        time.sleep(0.2)
    print("готово, обогащено", done, flush=True)


main()
