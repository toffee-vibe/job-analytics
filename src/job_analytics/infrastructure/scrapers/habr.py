import re
import time
import urllib.parse

from .common import EMAIL_RE, finalize, fetch, parse_salary, strip_tags

NAME = "career.habr.com"
BASE = "https://career.habr.com"


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=40, detail_limit=200):
    items = []
    for page in range(1, max_pages + 1):
        url = BASE + "/vacancies?" + urllib.parse.urlencode({"q": query, "page": page, "type": "all"})
        try:
            h = fetch(url)
        except Exception as e:
            if not items:
                raise RuntimeError("%s недоступен: %s" % (NAME, e)) from e
            break
        # на одной странице два варианта класса: «vacancy-card» и
        # «vacancy-card vacancy-card--bp». Раньше второй терялся целиком.
        cards = re.split(r'<div class="vacancy-card\b', h)[1:]
        if not cards:
            break
        before = len(items)
        for card in cards:
            m = re.search(r'vacancy-card__title-link"\s+href="([^"]+)"[^>]*>(.*?)</a>', card, re.S)
            if not m:
                continue
            href = m.group(1)
            if href.startswith("/"):
                href = BASE + href
            title = strip_tags(m.group(2))
            comp = re.search(r'vacancy-card__company[^>]*>.*?<a[^>]*>(.*?)</a>', card, re.S)
            sal = re.search(r'basic-salary">(.*?)</div>', card, re.S)
            lo, hi, cur = parse_salary(strip_tags(sal.group(1)) if sal else "")
            skills = re.findall(r'vacancy-card__skills-chip[^>]*>(.*?)</(?:a|span|div)>', card, re.S)
            items.append({
                "source": NAME, "url": href, "title": title,
                "company": strip_tags(comp.group(1)) if comp else "",
                "salary_min": lo, "salary_max": hi, "currency": cur,
                "region": None, "email": None, "description": "",
                "skills": list(dict.fromkeys(strip_tags(s) for s in skills if strip_tags(s)))[:20],
                "published_at": None,
            })
        if on_progress:
            on_progress(len(items), "страница %d" % page)
        if len(items) == before:
            break
        time.sleep(0.25)

    items = finalize(items, salary_from, exclude_no_salary, region and region.get("name"))
    if on_progress:
        on_progress(len(items), "подходящих %d" % len(items))

    for i, it in enumerate(items[:detail_limit]):
        try:
            d = fetch(it["url"])
        except Exception:
            continue
        dm = re.search(r'class="vacancy-description__text"[^>]*>(.*?)</div>', d, re.S)
        if not dm:
            dm = re.search(r'id="vacancy-description"[^>]*>(.*?)</div>', d, re.S)
        desc = strip_tags(dm.group(1)) if dm else ""
        it["description"] = desc[:4000]
        em = EMAIL_RE.search(desc)
        if em:
            it["email"] = em.group(0)
        if on_progress and i % 10 == 0:
            on_progress(len(items), "детали %d/%d" % (i + 1, min(detail_limit, len(items))))
        time.sleep(0.3)
    return items
