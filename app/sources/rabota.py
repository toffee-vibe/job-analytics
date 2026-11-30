import json
import re
import time
import urllib.parse

from app.sources.common import EMAIL_RE, finalize, fetch, strip_tags

NAME = "rabota.ru"
BASE = "https://www.rabota.ru"


def jobs_from_jsonld(html):
    out = []
    for blob in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S):
        try:
            data = json.loads(blob)
        except Exception:
            continue
        stack = data if isinstance(data, list) else [data]
        for obj in stack:
            if isinstance(obj, dict) and obj.get("@type") == "JobPosting":
                out.append(obj)
    return out


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=10, detail_limit=0):
    items = []
    for page in range(1, max_pages + 1):
        url = BASE + "/vacancy/?" + urllib.parse.urlencode({"query": query, "page": page})
        try:
            h = fetch(url)
        except Exception as e:
            if not items:
                raise RuntimeError("%s недоступен: %s" % (NAME, e)) from e
            break
        jobs = jobs_from_jsonld(h)
        if not jobs:
            break
        before = len(items)
        for j in jobs:
            title = (j.get("title") or "").strip()
            link = j.get("url") or ""
            if not title or not link:
                continue
            lo = hi = None
            sal = j.get("estimatedSalary") or {}
            if isinstance(sal, list):
                sal = sal[0] if sal else {}
            val = (sal or {}).get("value") or {}
            if isinstance(val, dict):
                lo = val.get("minValue")
                hi = val.get("maxValue")
                if (lo or hi) and ((lo or 0) > 100000 or (hi or 0) > 1000000):
                    pass
                lo = int(lo) if lo else None
                hi = int(hi) if hi else None
                unit = str(val.get("unitText") or "MONTH").upper()
                if unit == "HOUR":
                    lo = lo * 160 if lo else None
                    hi = hi * 160 if hi else None
                elif unit == "DAY":
                    lo = lo * 21 if lo else None
                    hi = hi * 21 if hi else None
            desc = strip_tags(j.get("description") or "")
            org = (j.get("hiringOrganization") or {}).get("name") if isinstance(j.get("hiringOrganization"), dict) else ""
            items.append({
                "source": NAME, "url": link, "title": title, "company": org or "",
                "salary_min": lo, "salary_max": hi,
                "currency": (sal or {}).get("currency") or "RUB",
                "region": None, "email": EMAIL_RE.search(desc).group(0) if EMAIL_RE.search(desc) else None,
                "description": desc[:4000], "skills": [],
                "published_at": (j.get("datePosted") or "")[:19] or None,
            })
        if on_progress:
            on_progress(len(items), "страница %d" % page)
        if len(items) == before:
            break
        time.sleep(0.25)

    items = finalize(items, salary_from, exclude_no_salary, region and region.get("name"))
    if on_progress:
        on_progress(len(items), "подходящих %d" % len(items))
    return items
