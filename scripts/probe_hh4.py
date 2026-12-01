import urllib.parse

import job_analytics.infrastructure.scrapers.hhlike as m

orig = m.fetch


def spy(url, **kw):
    html = orig(url, **kw)
    params = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    page = params.get("page", ["?"])[0]
    cards = len(html.split('data-qa="vacancy-serp__vacancy"')) - 1
    print(f"page={page} cards={cards} size={len(html)//1000}k")
    return html


m.fetch = spy
items = m.hh.search("fastapi", budget=200, detail_limit=0)
print("итого:", len(items))
