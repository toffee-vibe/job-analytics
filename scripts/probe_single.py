import sqlite3
import time

from job_analytics.infrastructure.scrapers.common import fetch

c = sqlite3.connect("data/app.db")
urls = [r[0] for r in c.execute(
    "select url from vacancies where collection_id=37 and source='hh.ru' "
    "and (skills is null or skills='[]') limit 4")]

for url in urls:
    started = time.time()
    try:
        html = fetch(url)
        status = "капча" if ("account/captcha" in html or "Подтвердите" in html) else "ок"
    except Exception as exc:  # noqa: BLE001
        status = "ошибка " + str(exc)[:50]
        html = ""
    print(url, status, "%.1f с" % (time.time() - started), len(html))
    time.sleep(3)
