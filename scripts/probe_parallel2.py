import concurrent.futures
import sqlite3
import time

from job_analytics.infrastructure.scrapers.common import fetch

c = sqlite3.connect("data/app.db")
urls = [r[0] for r in c.execute(
    "select url from vacancies where collection_id=38 and source='hh.ru' limit 12")]


def grab(url):
    start = time.time()
    try:
        html = fetch(url)
    except Exception as exc:  # noqa: BLE001
        return "ERR " + str(exc)[:40], time.time() - start
    blocked = "account/captcha" in html or "Подтвердите, что вы не робот" in html
    has_desc = 'data-qa="vacancy-description"' in html
    return ("капча" if blocked else ("ок" if has_desc else "без описания")), time.time() - start


started = time.time()
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    results = list(pool.map(grab, urls))
elapsed = time.time() - started
statuses = [r[0] for r in results]
print("12 страниц за %.1f с | темп %.1f стр/с" % (elapsed, len(urls) / elapsed))
print("статусы:", statuses)
