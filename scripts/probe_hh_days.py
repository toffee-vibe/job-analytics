import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch
from job_analytics.infrastructure.scrapers.hhlike import total_from


def count(date_from: str, date_to: str) -> int:
    url = "https://hh.ru/search/vacancy?" + urllib.parse.urlencode(
        {"text": "python", "items_on_page": "20",
         "date_from": date_from, "date_to": date_to})
    return total_from(fetch(url)) or 0


days = ["24.11.2026", "25.11.2026", "26.11.2026", "27.11.2026",
        "28.11.2026", "29.11.2026", "30.11.2026", "01.12.2026", "02.12.2026"]
total = 0
for day in days:
    nxt = days[days.index(day) + 1] if days.index(day) + 1 < len(days) else "03.12.2026"
    n = count(day, nxt)
    total += n
    print(day, "->", n)
print("сумма за", len(days), "дней:", total)
print("общий счётчик:", count("", "") if False else total_from(fetch("https://hh.ru/search/vacancy?text=python&items_on_page=20")))
