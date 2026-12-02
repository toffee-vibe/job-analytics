import sqlite3
import time

from job_analytics.infrastructure.scrapers.common import fetch

c = sqlite3.connect("data/app.db")
url = c.execute("select url from vacancies where collection_id=38 and source='hh.ru' limit 1").fetchone()[0]
base = url.rstrip("/")
for suffix in ("", "?print=true", "/print", "?hhtmFrom=vacancy"):
    candidate = base + suffix
    start = time.time()
    try:
        html = fetch(candidate)
        blocked = "account/captcha" in html
        print(suffix or "(обычная)", "| размер", len(html), "| капча", blocked,
              "| %.1fс" % (time.time() - start))
    except Exception as exc:  # noqa: BLE001
        print(suffix, "ошибка", str(exc)[:60])
    time.sleep(1)
