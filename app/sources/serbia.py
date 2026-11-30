import re
import time
import urllib.parse

from app.sources.common import EMAIL_RE, finalize, fetch, parse_salary_intl, strip_tags

NAME = "poslovi.infostud.com"
BASE = "https://poslovi.infostud.com"


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=10, detail_limit=0):
    items = []
    for page in range(1, max_pages + 1):
        url = BASE + "/oglasi-za-posao?" + urllib.parse.urlencode({"q": query, "page": page})
        try:
            h = fetch(url)
        except Exception as e:
            if not items:
                raise RuntimeError("%s недоступен: %s" % (NAME, e)) from e
            break
        cards = h.split('data-job-id="')[1:]
        if not cards:
            break
        before = len(items)
        for card in cards:
            job_id = re.match(r"(\d+)", card)
            link = re.search(r'href="(https://poslovi\.infostud\.com/posao/[^"]+)"', card)
            title_m = re.search(r"<h2[^>]*>(.*?)</h2>", card, re.S)
            if not (job_id and link and title_m):
                continue
            title = strip_tags(title_m.group(1))
            text = strip_tags(card[card.find("<"):]) if "<" in card else ""
            comp = re.search(r'href="https://poslovi\.infostud\.com/poslodavac/[^"]+"[^>]*>(.*?)</a>', card, re.S)
            lo, hi, cur = parse_salary_intl(text)
            city = ""
            cm = re.search(r"(Beograd|Novi Sad|Niš|Kragujevac|Subotica|Zrenjanin|Pančevo|Novi Pazar)", text)
            if cm:
                city = cm.group(1)
            items.append({
                "source": NAME, "url": link.group(1).split("?")[0], "title": title,
                "company": strip_tags(comp.group(1)) if comp else "",
                "salary_min": lo, "salary_max": hi, "currency": cur,
                "region": city or None, "email": None, "description": "",
                "skills": [], "published_at": None,
            })
        if on_progress:
            on_progress(len(items), "страница %d" % page)
        if len(items) == before:
            break
        time.sleep(0.3)
    return finalize(items, salary_from, exclude_no_salary, region and region.get("name"))
