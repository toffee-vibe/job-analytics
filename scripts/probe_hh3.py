import re
import urllib.parse

import job_analytics.infrastructure.scrapers.hhlike as m

orig = m.fetch
pages = []


def spy(url, **kw):
    html = orig(url, **kw)
    match = re.search(r"page=(\d+)", url)
    page = int(match.group(1)) if match else -1
    cards = html.split('data-qa="vacancy-serp__vacancy"')[1:]
    titles = len(re.findall(r'data-qa="serp-item__title-text"', html))
    pages.append((page, len(cards), titles))
    print(f"page {page}: cards={len(cards)} titles={titles}")
    return html


m.fetch = spy
items = m.hh.search("fastapi", budget=200, detail_limit=0)
print("итого:", len(items), "страниц:", len(pages))
