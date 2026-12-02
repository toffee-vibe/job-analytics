import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch, fetch_json
from job_analytics.infrastructure.scrapers.hhlike import total_from

roles = [str(r["id"]) for c in fetch_json("https://api.hh.ru/professional_roles").get("categories", [])
         for r in c.get("roles", [])]


def count(role):
    url = "https://hh.ru/search/vacancy?" + urllib.parse.urlencode(
        {"text": "python", "items_on_page": "20", "professional_role": role})
    return total_from(fetch(url)) or 0


sample = roles[:25]
total = 0
for role in sample:
    n = count(role)
    total += n
    print(role, n)
print("сумма по 25 ролям:", total, "| всего ролей:", len(roles))
