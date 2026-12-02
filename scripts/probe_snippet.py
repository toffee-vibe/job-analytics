import re
import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch

url = "https://hh.ru/search/vacancy?" + urllib.parse.urlencode(
    {"text": "python", "items_on_page": "20", "professional_role": "58"})
html = fetch(url)
block = html.split('data-qa="vacancy-serp__vacancy"')[1]
snips = re.findall(r'data-qa="([^"]*snippet[^"]*)"', block)
print("сниппеты в карточке:", sorted(set(snips)))
m = re.search(r'data-qa="vacancy-serp__vacancy_snippet_responsibility"[^>]*>(.*?)</div>', block, re.S)
print("пример:", m.group(1)[:200] if m else "-")
print("всего сниппетов на странице:", len(re.findall(r'data-qa="[^"]*snippet[^"]*"', html)))
