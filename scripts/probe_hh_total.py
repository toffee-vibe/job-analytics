import re
import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch, strip_tags


url = "https://hh.ru/search/vacancy?" + urllib.parse.urlencode(
    {"text": "python", "items_on_page": "20",
     "date_from": "24.11.2026", "date_to": "27.11.2026", "page": "0"})
html = fetch(url)
for m in re.finditer(r"(\d[\d\s\u00a0]{2,})\s*ваканси", html):
    chunk = strip_tags(html[max(0, m.start() - 90):m.end() + 30])
    print(repr(chunk)[:140])
print("карточек:", len(html.split('data-qa="vacancy-serp__vacancy"')) - 1)
