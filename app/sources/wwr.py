import html as htmllib
import re

from app.sources.common import finalize, fetch, strip_tags

NAME = "weworkremotely.com"
URL = "https://weworkremotely.com/categories/remote-programming-jobs.rss"


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=1, detail_limit=0):
    xml = fetch(URL)
    words = [w.lower() for w in query.split() if len(w) > 2]
    items = []
    for block in re.findall(r"<item>(.*?)</item>", xml, re.S):
        title_m = re.search(r"<title>(.*?)</title>", block, re.S)
        link_m = re.search(r"<link>(.*?)</link>", block, re.S)
        desc_m = re.search(r"<description>(.*?)</description>", block, re.S)
        if not (title_m and link_m):
            continue
        title = strip_tags(htmllib.unescape(title_m.group(1)))
        desc = strip_tags(htmllib.unescape(desc_m.group(1))) if desc_m else ""
        blob = (title + " " + desc).lower()
        if words and not any(w in blob for w in words):
            continue
        company = title.split(":")[0].strip() if ":" in title else ""
        pd = re.search(r"<pubDate>(.*?)</pubDate>", block, re.S)
        published = None
        if pd:
            try:
                from email.utils import parsedate_to_datetime
                published = parsedate_to_datetime(pd.group(1).strip()).isoformat()
            except Exception:
                published = None
        items.append({
            "source": NAME, "url": htmllib.unescape(link_m.group(1)).strip(),
            "title": title.split(":", 1)[-1].strip(), "company": company,
            "salary_min": None, "salary_max": None, "currency": "USD",
            "region": "Remote", "email": None, "description": desc[:4000],
            "skills": [], "published_at": published,
        })
    if on_progress:
        on_progress(len(items), "найдено %d" % len(items))
    return finalize(items, salary_from, exclude_no_salary, region and region.get("name"))
