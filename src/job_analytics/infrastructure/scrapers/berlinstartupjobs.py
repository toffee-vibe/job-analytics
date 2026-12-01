import html as htmllib
import re

from .common import finalize, fetch, strip_tags

NAME = "berlinstartupjobs.com"
URL = "https://berlinstartupjobs.com/engineering/feed/"


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=1, detail_limit=0):
    xml = fetch(URL)
    words = [w.lower() for w in query.split() if len(w) > 2]
    items = []
    for block in re.findall(r"<item>(.*?)</item>", xml, re.S):
        t = re.search(r"<title>(.*?)</title>", block, re.S)
        l = re.search(r"<link>(.*?)</link>", block, re.S)
        d = re.search(r"<description>(.*?)</description>", block, re.S)
        if not (t and l):
            continue
        title = strip_tags(htmllib.unescape(t.group(1)))
        desc = strip_tags(htmllib.unescape(d.group(1))) if d else ""
        blob = (title + " " + desc).lower()
        if words and not any(w in blob for w in words):
            continue
        published = None
        pd = re.search(r"<pubDate>(.*?)</pubDate>", block, re.S)
        if pd:
            try:
                from email.utils import parsedate_to_datetime
                published = parsedate_to_datetime(pd.group(1).strip()).isoformat()
            except Exception:
                published = None
        items.append({
            "source": NAME, "url": htmllib.unescape(l.group(1)).strip(), "title": title,
            "company": "", "salary_min": None, "salary_max": None, "currency": "EUR",
            "region": "Berlin", "email": None, "description": desc[:4000],
            "skills": [], "published_at": published,
        })
    if on_progress:
        on_progress(items and len(items) or 0, "найдено %d" % len(items))
    return finalize(items, salary_from, exclude_no_salary, region and region.get("name"))
