import random
import re
import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch, strip_tags

role = "96"
urls = []
for page in (0, 1, 2):
    html = fetch("https://hh.ru/search/vacancy?" + urllib.parse.urlencode(
        {"text": "python", "items_on_page": "20", "professional_role": role, "page": str(page)}))
    urls += re.findall(r'href="(https://hh\.ru/vacancy/\d+)[^"]*"', html)

urls = list(dict.fromkeys(urls))
random.seed(3)
sample = random.sample(urls, min(6, len(urls)))
hits = 0
for url in sample:
    try:
        page = strip_tags(fetch(url)).lower()
    except Exception as exc:
        print("ошибка", url, exc)
        continue
    ok = "python" in page
    hits += ok
    print("да " if ok else "НЕТ", url)
print("упоминают python:", hits, "из", len(sample))
