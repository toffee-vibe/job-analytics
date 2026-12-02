import re
import urllib.parse

from job_analytics.infrastructure.scrapers.common import fetch, fetch_json, strip_tags
from job_analytics.infrastructure.scrapers.hhlike import total_from

data = fetch_json("https://api.hh.ru/professional_roles")
roles = [(r["id"], r["name"]) for c in data["categories"] for r in c["roles"]]
courier = [r for r in roles if "урьер" in r[1]]
print("курьерские роли:", courier)

for role_id, name in courier[:2]:
    url = "https://hh.ru/search/vacancy?" + urllib.parse.urlencode(
        {"text": "python", "items_on_page": "20", "professional_role": str(role_id)})
    html = fetch(url)
    titles = [strip_tags(t)[:40] for t in re.findall(
        r'data-qa="serp-item__title-text"[^>]*>(.*?)</span>', html, re.S)[:4]]
    print(name, "| заявлено:", total_from(html), "|", titles)
