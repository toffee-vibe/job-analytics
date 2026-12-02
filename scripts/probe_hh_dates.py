import re
import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch, strip_tags
from job_analytics.infrastructure.scrapers.hhlike import total_from


def count(params: dict) -> int | None:
    url = "https://hh.ru/search/vacancy?" + urllib.parse.urlencode(
        {"text": "python", "items_on_page": "20", **params})
    html = fetch(url)
    first = re.search(r'data-qa="serp-item__title-text"[^>]*>(.*?)</span>', html, re.S)
    return total_from(html), (strip_tags(first.group(1))[:40] if first else "-")


for params in ({}, {"date_from": "2026-11-01", "date_to": "2026-11-30"},
               {"date_from": "2026-10-01", "date_to": "2026-10-31"},
               {"search_period": "30"}, {"search_period": "7"}):
    try:
        total, title = count(params)
    except Exception as exc:
        print(params, "ERR", exc)
        continue
    print(params, "->", total, "|", title)
