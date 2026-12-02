import re
import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch

BASE = "https://poslovi.infostud.com"


def ids(url: str):
    html = fetch(url)
    total = re.search(r'"totalPrimaryItems":(\d+)', html)
    return (total.group(1) if total else "?"), re.findall(r'data-job-id="(\d+)"', html)[:2]


variants = [
    BASE + "/oglasi-za-posao?q=programer",
    BASE + "/oglasi-za-posao?q=programer&page=2",
    BASE + "/oglasi-za-posao?q=programer&p=2",
    BASE + "/oglasi-za-posao?q=programer&offset=9",
    BASE + "/oglasi-za-posao?q=programer&start=9",
    BASE + "/oglasi-za-posao-programer",
    BASE + "/oglasi-za-posao-programer?page=2",
]
for url in variants:
    try:
        print(url.replace(BASE, ""), "->", ids(url))
    except Exception as exc:
        print(url.replace(BASE, ""), "ERR", exc)
