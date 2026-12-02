import concurrent.futures
import time

from job_analytics.infrastructure.scrapers.common import fetch

urls = ["https://hh.ru/vacancy/%d" % (139000000 + i * 7) for i in range(16)]


def grab(url):
    start = time.time()
    try:
        html = fetch(url)
    except Exception as exc:  # noqa: BLE001
        return url, "ERR " + str(exc)[:40], 0
    return url, ("КАПЧА" if "account/captcha" in html or "Подтвердите" in html else "ок"), time.time() - start


started = time.time()
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    results = list(pool.map(grab, urls))
elapsed = time.time() - started
captcha = sum(1 for _, status, _ in results if status == "КАПЧА")
errors = sum(1 for _, status, _ in results if status.startswith("ERR"))
print("16 страниц за %.1f с | капча %d | ошибок %d | темп %.1f стр/с"
      % (elapsed, captcha, errors, 16 / elapsed))
print([r[1] for r in results[:6]])
