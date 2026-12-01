import json

from app.sources.common import fetch_json, finalize, strip_tags

NAME = "workingnomads.co"
URL = "https://www.workingnomads.co/api/exposed_jobs/"


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=1, detail_limit=0):
    jobs = fetch_json(URL)
    words = [w.lower() for w in query.split() if len(w) > 2]
    items = []
    for j in jobs:
        title = strip_tags(j.get("title") or "")
        desc = strip_tags(j.get("description") or "")
        blob = (title + " " + desc + " " + " ".join(j.get("tags") or [])).lower()
        if words and not any(w in blob for w in words):
            continue
        items.append({
            "source": NAME, "url": j.get("url") or "", "title": title,
            "company": j.get("company_name") or "", "salary_min": None, "salary_max": None,
            "currency": "USD", "region": j.get("location") or "Remote", "email": None,
            "description": desc[:4000], "skills": (j.get("tags") or [])[:20],
            "published_at": (j.get("pub_date") or "")[:19] or None,
        })
    if on_progress:
        on_progress(len(items), "найдено %d" % len(items))
    return finalize(items, salary_from, exclude_no_salary, region and region.get("name"))
