import urllib.parse

from app.sources.common import fetch_json, finalize, strip_tags

NAME = "arbeitnow.com"
BASE = "https://www.arbeitnow.com/api/job-board-api"


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=6, detail_limit=0):
    words = [w.lower() for w in query.split() if len(w) > 2]
    items = []
    for page in range(1, max_pages + 1):
        try:
            data = fetch_json(BASE + "?" + urllib.parse.urlencode({"page": page}))
        except Exception:
            break
        jobs = data.get("data") or []
        if not jobs:
            break
        for j in jobs:
            title = strip_tags(j.get("title") or "")
            desc = strip_tags(j.get("description") or "")
            blob = (title + " " + desc + " " + " ".join(j.get("tags") or [])).lower()
            if words and not any(w in blob for w in words):
                continue
            items.append({
                "source": NAME, "url": j.get("url") or "", "title": title,
                "company": j.get("company_name") or "", "salary_min": None,
                "salary_max": None, "currency": "EUR",
                "region": j.get("location") or ("Remote" if j.get("remote") else ""),
                "email": None, "description": desc[:4000],
                "skills": (j.get("tags") or [])[:20],
                "published_at": (j.get("created_at") or "")[:19] or None,
            })
        if on_progress:
            on_progress(len(items), "страница %d" % page)
    return finalize(items, salary_from, exclude_no_salary, region and region.get("name"))
