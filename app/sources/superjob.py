import re
import time
import urllib.parse

from app.sources.common import EMAIL_RE, finalize, fetch, parse_salary, strip_tags

NAME = "superjob.ru"
BASE = "https://russia.superjob.ru"


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=12, detail_limit=0):
    items = []
    for page in range(1, max_pages + 1):
        url = BASE + "/vacancy/search/?" + urllib.parse.urlencode({"keywords": query, "page": page})
        try:
            h = fetch(url)
        except Exception as e:
            if not items:
                raise RuntimeError("%s недоступен: %s" % (NAME, e)) from e
            break
        anchors = list(re.finditer(
            r'<a[^>]+href="(/vakansii/[^"]+\.html)"[^>]*>(.*?)</a>', h, re.S))
        if not anchors:
            break
        before = len(items)
        for idx, a in enumerate(anchors):
            href = BASE + a.group(1).split("?")[0]
            title = strip_tags(a.group(2))
            if not title or len(title) < 3:
                continue
            end = anchors[idx + 1].start() if idx + 1 < len(anchors) else min(len(h), a.start() + 6000)
            seg = h[a.end():end]
            sal = re.search(r'f-test-text-company-item-salary[^>]*>(.*?)</span>', seg, re.S)
            lo, hi, cur = parse_salary(strip_tags(sal.group(1)) if sal else "")
            city = re.search(r'f-test-text-company-item-location[^>]*>(.*?)</span>', seg, re.S)
            comp = re.search(r'f-test-text-company-item-employer[^>]*>(.*?)</a>', seg, re.S)
            items.append({
                "source": NAME, "url": href, "title": title,
                "company": strip_tags(comp.group(1)) if comp else "",
                "salary_min": lo, "salary_max": hi, "currency": cur,
                "region": strip_tags(city.group(1)) if city else None,
                "email": None, "description": "", "skills": [], "published_at": None,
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
