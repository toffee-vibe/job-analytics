import html as htmllib
import re
import time
import urllib.parse

from app.sources.common import EMAIL_RE, finalize, fetch, parse_salary_intl, strip_tags

NAME = "isbul.net"
BASE = "https://www.isbul.net"


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=10, detail_limit=0):
    items = []
    for page in range(1, max_pages + 1):
        url = BASE + "/is-ilanlari?" + urllib.parse.urlencode({"q": query, "page": page})
        try:
            h = fetch(url)
        except Exception as e:
            if not items:
                raise RuntimeError("%s недоступен: %s" % (NAME, e)) from e
            break
        anchors = list(re.finditer(
            r'<a[^>]+href="(/is-ilani/[^"]+)"[^>]*>(.*?)</a>', h, re.S))
        if not anchors:
            break
        before = len(items)
        for idx, a in enumerate(anchors):
            href = BASE + a.group(1)
            full = a.group(0)
            title_m = re.search(r'title="([^"]+)"', full)
            aria = re.search(r'aria-label="([^"]*)"', full)
            title = htmllib.unescape(title_m.group(1)) if title_m else strip_tags(a.group(2))
            if not title:
                continue
            company, city = "", ""
            if aria:
                parts = [p.strip() for p in htmllib.unescape(aria.group(1)).split(",")]
                if len(parts) > 1:
                    company = parts[1]
                if len(parts) > 2:
                    city = parts[2]
            end = anchors[idx + 1].start() if idx + 1 < len(anchors) else min(len(h), a.end() + 4000)
            seg = strip_tags(h[a.end():end])
            lo, hi, cur = parse_salary_intl(seg)
            items.append({
                "source": NAME, "url": href, "title": title, "company": company,
                "salary_min": lo, "salary_max": hi, "currency": cur,
                "region": city or None, "email": None, "description": "",
                "skills": [], "published_at": None,
            })
        if on_progress:
            on_progress(len(items), "страница %d" % page)
        if len(items) == before:
            break
        time.sleep(0.3)
    items = finalize(items, salary_from, exclude_no_salary, region and region.get("name"))
    # isbul.net игнорирует поисковый запрос и отдаёт общий список,
    # поэтому релевантность проверяем сами
    words = [w.lower() for w in query.split() if len(w) > 2]
    if words:
        items = [i for i in items
                 if any(w in (i["title"] + " " + (i["company"] or "")).lower() for w in words)]
    return items
