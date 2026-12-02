import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch
from job_analytics.infrastructure.scrapers.hhlike import total_from


def count(date_from, date_to):
    url = "https://hh.ru/search/vacancy?" + urllib.parse.urlencode(
        {"text": "python", "items_on_page": "20",
         "date_from": date_from, "date_to": date_to})
    return total_from(fetch(url))


print("окно 24—27:", count("24.11.2026", "27.11.2026"))
for a, b in (("24.11.2026", "25.11.2026"), ("25.11.2026", "26.11.2026"),
             ("26.11.2026", "27.11.2026")):
    print(a, "->", b, ":", count(a, b))
print("окно 20—27:", count("20.11.2026", "27.11.2026"))
print("только date_from=24:", count("24.11.2026", ""))
print("только date_to=27:", count("", "27.11.2026"))
