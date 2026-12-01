import urllib.parse

from .common import fetch_json, finalize, strip_tags

NAME = "jobicy.com"
BASE = "https://jobicy.com/api/v2/remote-jobs"


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=1, detail_limit=0):
    url = BASE + "?" + urllib.parse.urlencode({"count": 50, "geo": "anywhere",
                                               "industry": "engineering"})
    data = fetch_json(url)
    words = [w.lower() for w in query.split() if len(w) > 2]
    items = []
    for j in data.get("jobs", []):
        title = strip_tags(j.get("jobTitle") or "")
        desc = strip_tags(j.get("jobDescription") or "")
        blob = (title + " " + desc + " " + " ".join(j.get("jobTags") or [])).lower()
        if words and not any(w in blob for w in words):
            continue
        lo = j.get("annualSalaryMin")
        hi = j.get("annualSalaryMax")
        items.append({
            "source": NAME, "url": j.get("url") or "", "title": title,
            "company": j.get("companyName") or "",
            "salary_min": int(lo) if lo else None, "salary_max": int(hi) if hi else None,
            "currency": "USD",
            "period": "year", "region": j.get("jobGeo") or "Remote", "email": None,
            "description": desc[:4000], "skills": (j.get("jobTags") or [])[:20],
            "published_at": (j.get("pubDate") or "")[:19] or None,
        })
    if on_progress:
        on_progress(len(items), "найдено %d" % len(items))
    return finalize(items, salary_from, exclude_no_salary, region and region.get("name"))