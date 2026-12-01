import json

from .common import fetch_json, finalize, strip_tags

NAME = "remoteok.com"
URL = "https://remoteok.com/api"


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=1, detail_limit=0):
    data = fetch_json(URL)
    words = [w.lower() for w in query.split() if len(w) > 2]
    items = []
    for job in data:
        if not isinstance(job, dict) or not job.get("position"):
            continue
        title = strip_tags(job.get("position") or "")
        blob = " ".join([title, job.get("company") or "", " ".join(job.get("tags") or []),
                         strip_tags(job.get("description") or "")[:2000]]).lower()
        if words and not any(w in blob for w in words):
            continue
        lo = int(job["salary_min"]) if job.get("salary_min") else None
        hi = int(job["salary_max"]) if job.get("salary_max") else None
        desc = strip_tags(job.get("description") or "")
        items.append({
            "source": NAME, "url": job.get("url") or job.get("apply_url") or "",
            "title": title, "company": job.get("company") or "",
            "salary_min": lo, "salary_max": hi, "currency": "USD",
            "period": "year",
            "region": job.get("location") or "Remote", "email": None,
            "description": desc[:4000], "skills": (job.get("tags") or [])[:20],
            "published_at": (job.get("date") or "")[:19] or None,
        })
    if on_progress:
        on_progress(len(items), "найдено %d" % len(items))
    return finalize(items, salary_from, exclude_no_salary, region and region.get("name"))