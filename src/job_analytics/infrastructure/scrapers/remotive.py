import json
import urllib.parse

from .common import fetch_json, finalize, strip_tags

NAME = "remotive.com"
BASE = "https://remotive.com/api/remote-jobs"


def parse_salary(text):
    """"$60k - $80k" -> (60000, 80000)"""
    import re
    if not text:
        return None, None
    nums = []
    for m in re.finditer(r"\$?\s*(\d+(?:[.,]\d+)?)\s*([kK])?", text):
        v = float(m.group(1).replace(",", "."))
        if m.group(2):
            v *= 1000
        if v >= 1000:
            nums.append(int(v))
    if not nums:
        return None, None
    return (min(nums), max(nums)) if len(nums) > 1 else (nums[0], None)


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=1, detail_limit=0):
    url = BASE + "?" + urllib.parse.urlencode({"search": query, "limit": 100})
    data = fetch_json(url)
    items = []
    for job in data.get("jobs", []):
        lo, hi = parse_salary(job.get("salary") or "")
        desc = strip_tags(job.get("description") or "")
        items.append({
            "source": NAME, "url": job.get("url") or "",
            "title": strip_tags(job.get("title") or ""), "company": job.get("company_name") or "",
            "salary_min": lo, "salary_max": hi, "currency": "USD",
            "period": "year",
            "region": job.get("candidate_required_location") or "Remote", "email": None,
            "description": desc[:4000], "skills": (job.get("tags") or [])[:20],
            "published_at": (job.get("publication_date") or "")[:19] or None,
        })
    # поиск у remotive нестрогий — дофильтровываем сами
    words = [w.lower() for w in query.split() if len(w) > 2]
    if words:
        items = [i for i in items
                 if any(w in (i["title"] + " " + i["description"]).lower() for w in words)]
    if on_progress:
        on_progress(len(items), "найдено %d" % len(items))
    return finalize(items, salary_from, exclude_no_salary, region and region.get("name"))