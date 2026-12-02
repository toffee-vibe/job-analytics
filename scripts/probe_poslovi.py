import re
import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch, finalize
from job_analytics.infrastructure.scrapers import serbia

raw = []
for page in (1, 2, 3):
    url = serbia.BASE + "/oglasi-za-posao?" + urllib.parse.urlencode({"q": "python", "page": page})
    html = fetch(url)
    cards = html.split('data-job-id="')[1:]
    print("страница", page, "карточек", len(cards))
    raw.extend(cards)

items = serbia.search("python")
print("после finalize:", len(items))
print("заголовки:", [i["title"][:40] for i in items[:5]])
