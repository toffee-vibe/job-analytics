import re
import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch
from job_analytics.infrastructure.scrapers.hhlike import total_from


def count(params: dict, text: str = "python"):
    url = "https://hh.ru/search/vacancy?" + urllib.parse.urlencode(
        {"text": text, "items_on_page": "20", **params})
    return total_from(fetch(url))


cases = [
    {"date_from": "2026-12-01", "date_to": "2026-12-02"},
    {"date_from": "2026-12-01T00:00:00", "date_to": "2026-12-02T00:00:00"},
    {"date_from": "01.12.2026", "date_to": "02.12.2026"},
    {"order_by": "publication_time", "date_from": "2026-12-01", "date_to": "2026-12-02"},
    {"search_period": "1"},
    {"professional_role": "96"},
    {"professional_role": "104"},
    {"professional_role": "165"},
]
for case in cases:
    try:
        print(case, "->", count(case))
    except Exception as exc:
        print(case, "ERR", exc)
