import html as htmllib
import re
import time

from app.sources.common import EMAIL_RE, finalize, fetch, parse_salary, strip_tags

NAME = "telegram"
CHANNELS = ["forpython", "vacansii_it", "rabota_python", "itvacancy"]


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=2, detail_limit=0):
    words = [w.lower() for w in query.split() if len(w) > 2]
    items = []
    for ch in CHANNELS:
        before = None
        for page in range(max_pages):
            url = "https://t.me/s/" + ch + (("?before=" + str(before)) if before else "")
            try:
                h = fetch(url)
            except Exception:
                break
            posts = re.findall(r'data-post="([^"]+)"(.*?)(?=data-post="|\Z)', h, re.S)
            if not posts:
                break
            for post_id, body in posts:
                post_date = re.search(r'<time[^>]*datetime="([^"]+)"', body)
                m = re.search(r'class="[^"]*tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>\s*<div class="tgme_widget_message_footer', body, re.S)
                if not m:
                    continue
                text = strip_tags(htmllib.unescape(m.group(1)))
                if not text or len(text) < 40:
                    continue
                blob = text.lower()
                if words and not any(w in blob for w in words):
                    continue
                lo, hi, cur = parse_salary(text)
                first = re.split(r"[\n.!?]", text)[0][:120].strip()
                items.append({
                    "source": NAME, "url": "https://t.me/" + post_id,
                    "title": first or text[:80], "company": "",
                    "salary_min": lo, "salary_max": hi, "currency": cur,
                    "region": None, "email": (EMAIL_RE.search(text).group(0)
                                               if EMAIL_RE.search(text) else None),
                    "description": text[:4000], "skills": [],
                    "published_at": post_date.group(1)[:19] if post_date else None,
                })
            ids = [int(p[0].split("/")[1]) for p in posts if "/" in p[0]]
            if not ids:
                break
            before = min(ids)
            if on_progress:
                on_progress(len(items), "%s: %d" % (ch, len(items)))
            time.sleep(0.3)
        if on_progress:
            on_progress(len(items), "найдено %d" % len(items))
    return finalize(items, salary_from, exclude_no_salary, region and region.get("name"))
