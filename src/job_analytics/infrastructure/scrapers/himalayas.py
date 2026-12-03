import urllib.parse

from .common import fetch_json, finalize, strip_tags

NAME = "himalayas.app"


def _unix_date(value):
    """API отдаёт дату числом секунд; строку оставляем как есть."""
    if value is None:
        return None
    try:
        if isinstance(value, (int, float)) or str(value).isdigit():
            from datetime import datetime, timezone
            return datetime.fromtimestamp(int(value), timezone.utc).isoformat()
    except (TypeError, ValueError, OSError):
        return None
    return str(value)[:19] or None
BASE = "https://himalayas.app/jobs/api"


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=1, detail_limit=0):
    jobs = []
    offset = 0
    for _ in range(10):  # API режет страницу до 20 вакансий, offset — в вакансиях
        url = BASE + "?" + urllib.parse.urlencode({"limit": 100, "offset": offset})
        try:
            data = fetch_json(url)
        except Exception as exc:  # noqa: BLE001
            if not jobs:
                raise RuntimeError("%s недоступен: %s" % (NAME, exc)) from exc
            break
        page = data.get("jobs") or []
        if not page:
            break
        jobs.extend(page)
        offset += len(page)
    words = [w.lower() for w in query.split() if len(w) > 2]
    items = []
    for j in jobs:
        title = strip_tags(j.get("title") or "")
        desc = strip_tags(j.get("excerpt") or "")
        blob = (title + " " + desc).lower()
        if words and not any(w in blob for w in words):
            continue
        period = "year" if str(j.get("salaryPeriod") or "").lower().startswith("annual") \
            else "month"
        items.append({
            "source": NAME,
            "url": j.get("applicationLink") or j.get("guid") or "",
            "title": title, "company": j.get("companyName") or "",
            "salary_min": j.get("minSalary"), "salary_max": j.get("maxSalary"),
            "currency": j.get("currency") or "USD",
            "period": period,
            "region": ", ".join(j.get("locationRestrictions") or []) or "Remote",
            "email": None, "description": desc[:4000],
            "skills": [], "published_at": _unix_date(j.get("pubDate")),
        })
    if on_progress:
        on_progress(len(items), "найдено %d" % len(items))
    return finalize(items, salary_from, exclude_no_salary, region and region.get("name"))
