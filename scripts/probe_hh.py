import re
import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch

seen: set[str] = set()
for page in range(0, 21):
    url = "https://hh.ru/search/vacancy?" + urllib.parse.urlencode(
        {"text": "fastapi", "items_on_page": "20", "page": str(page)})
    try:
        html = fetch(url)
    except Exception as exc:  # noqa: BLE001
        print(page, "ошибка", exc)
        break
    cards = html.split('data-qa="vacancy-serp__vacancy"')[1:]
    ids = set(re.findall(r"/vacancy/(\d+)", html))
    new = len(ids - seen)
    seen |= ids
    print(f"page {page:2d}: карточек {len(cards):2d} | новых id {new:3d} | всего {len(seen)}")
    if not cards:
        break
