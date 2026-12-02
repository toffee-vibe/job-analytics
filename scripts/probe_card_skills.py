import re
import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch

url = "https://hh.ru/search/vacancy?" + urllib.parse.urlencode(
    {"text": "python", "items_on_page": "20", "page": "0"})
html = fetch(url)
block = html.split('data-qa="vacancy-serp__vacancy"')[1]
for needle in ("skills-element", "Ключевые навыки", "keySkills", "skill", "Требования"):
    print(needle, "->", block.lower().count(needle.lower()))
print("размер карточки:", len(block))
