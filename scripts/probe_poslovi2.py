import re
import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch, strip_tags
from job_analytics.infrastructure.scrapers import serbia

html = fetch(serbia.BASE + "/oglasi-za-posao?" + urllib.parse.urlencode({"q": "python"}))
print("размер:", len(html))
links = set(re.findall(r'href="([^"]*oglasi-za-posao[^"]*)"', html))
print("ссылки пагинации:", list(links)[:8])
m = re.search(r"(\d+)\s*(?:oglasa|rezultata|poslova)", strip_tags(html)[:2000])
print("счётчик на странице:", m.group(1) if m else "-")
print("стр.1 id:", re.findall(r'data-job-id="(\d+)"', html)[:3])
html2 = fetch(serbia.BASE + "/oglasi-za-posao?" + urllib.parse.urlencode({"q": "python", "page": "2"}))
print("стр.2 id:", re.findall(r'data-job-id="(\d+)"', html2)[:3])
