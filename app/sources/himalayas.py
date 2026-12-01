import json
import urllib.parse

from app.sources.common import fetch_json, finalize, strip_tags

NAME = "himalayas.app"
BASE = "https://himalayas.app/jobs/api"


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=1, detail_limit=0):
    jobs = []
    for offset in (0, 100, 200):
        url = BASE + "?" + urllib.parse.urlencode({"limit": 100, "offset": offset})
        try:
            data = fetch_json(url)
        except Exception:
            break
        page = data.get("jobs") or []
        if not page:
            break
        jobs.extend(page)
    words = [w.lower() for w in query.split() if len(w) > 2]
    items = []
    for j in jobs:
        title = strip_tags(j.get("title") or "")
        desc = strip_tags(j.get("excerpt") or "")
        blob = (title + " " + desc).lower()
        if words and not any(w in blob for w in words):
            continue
        items.append({
            "source": NAME,
            "url": j.get("applicationLink") or j.get("guid") or "",
            "title": title, "company": j.get("companyName") or "",
            "salary_min": j.get("minSalary"), "salary_max": j.get("maxSalary"),
            "currency": "USD",
            "region": ", ".join(j.get("locationRestrictions") or []) or "Remote",
            "email": None, "description": desc[:4000],
            "skills": [], "published_at": None,
        })
    if on_progress:
        on_progress(len(items), "найдено %d" % len(items))
    return finalize(items, salary_from, exclude_no_salary, region and region.get("name"))
