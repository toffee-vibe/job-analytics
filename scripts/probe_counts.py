import re
import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch, strip_tags
from job_analytics.infrastructure.scrapers import superjob, zarplata, rabota

targets = [
    ("superjob", "https://russia.superjob.ru/vacancy/search/?" + urllib.parse.urlencode({"keywords": "python"})),
    ("zarplata", "https://zarplata.ru/vacancies?" + urllib.parse.urlencode({"query": "python"})),
    ("rabota", "https://www.rabota.ru/vacancy/?" + urllib.parse.urlencode({"query": "python"})),
]
for name, url in targets:
    try:
        html = fetch(url)
    except Exception as exc:
        print(name, "ERR", exc)
        continue
    text = strip_tags(html)
    found = re.findall(r"(\d[\d\s\u00a0]{1,7})\s*(?:ваканси|вакансий|вакансия|предложени)", text)[:3]
    print(name, "| размер", len(html) // 1000, "k | счётчики:", found)
