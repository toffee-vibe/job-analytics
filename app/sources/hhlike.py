import re
import time
import urllib.parse

from app.sources.common import EMAIL_RE, finalize, fetch, strip_tags


class Source:
    def __init__(self, name, base):
        self.name = name
        self.base = base

    def search(self, query, salary_from=None, exclude_no_salary=False, region=None,
               on_progress=None, max_pages=20, detail_limit=60):
        items = []
        for page in range(max_pages):
            params = {"text": query, "items_on_page": "50", "page": str(page)}
            if region and region.get("area"):
                params["area"] = region["area"]
            if salary_from:
                params["salary"] = str(salary_from)
            if exclude_no_salary:
                params["only_with_salary"] = "true"
            url = self.base + "/search/vacancy?" + urllib.parse.urlencode(params)
            try:
                page_html = fetch(url)
            except Exception as e:
                if not items:
                    raise RuntimeError("%s недоступен: %s" % (self.name, e)) from e
                break
            blocks = page_html.split('data-qa="vacancy-serp__vacancy"')
            if len(blocks) <= 1:
                break
            before = len(items)
            for block in blocks[1:]:
                link = re.search(r'href="(https?://[^"]*/vacancy/\d+[^"]*)"', block)
                if not link:
                    link = re.search(r'href="(/vacancy/\d+[^"]*)"', block)
                    if not link:
                        continue
                    url_v = self.base + link.group(1).split("?")[0]
                else:
                    url_v = link.group(1).split("?")[0]
                tmatch = re.search(r'data-qa="serp-item__title-text"[^>]*>(.*?)</span>', block, re.S)
                title = strip_tags(tmatch.group(1)) if tmatch else ""
                if not title:
                    continue
                ematch = re.search(r'data-qa="vacancy-serp__vacancy-employer-text"[^>]*>(.*?)</span>', block, re.S)
                amatch = re.search(r'data-qa="vacancy-serp__vacancy-address"[^>]*>(.*?)</span>', block, re.S)
                lo, hi, cur = salary_from_block(block)
                items.append({
                    "source": self.name, "url": url_v, "title": title,
                    "company": strip_tags(ematch.group(1)) if ematch else "",
                    "salary_min": lo, "salary_max": hi, "currency": cur,
                    "region": strip_tags(amatch.group(1)) if amatch else None,
                    "email": None, "description": "", "skills": [], "published_at": None,
                })
            if on_progress:
                on_progress(len(items), "страница %d" % (page + 1))
            if len(items) == before:
                break
            time.sleep(0.25)

        items = finalize(items, salary_from, exclude_no_salary, region and region.get("name"))
        if on_progress:
            on_progress(len(items), "подходящих %d" % len(items))

        for i, it in enumerate(items[:detail_limit]):
            try:
                detail = fetch(it["url"])
            except Exception:
                continue
            dm = re.search(r'data-qa="vacancy-description"[^>]*>(.*?)</div>\s*</div>', detail, re.S)
            desc = strip_tags(dm.group(1)) if dm else ""
            it["description"] = desc[:4000]
            skills = re.findall(r'data-qa="skills-element"[^>]*>(.*?)</li>', detail, re.S)
            it["skills"] = list(dict.fromkeys(strip_tags(s) for s in skills if strip_tags(s)))[:20]
            em = EMAIL_RE.search(desc)
            if em:
                it["email"] = em.group(0)
            if on_progress and i % 10 == 0:
                on_progress(len(items), "детали %d/%d" % (i + 1, min(detail_limit, len(items))))
            time.sleep(0.3)
        return items


def salary_from_block(block):
    cur = "RUB"
    cm = re.search(r'<data value="(RUB|USD|EUR|KZT|BYN|UZS|GEL)">', block)
    if cm:
        cur = cm.group(1)
    else:
        # hh не всегда заворачивает валюту в <data value=...>, иногда просто знак
        start = block.find("<data value=")
        tail = strip_tags(block[start:start + 400]) if start > 0 else ""
        if "€" in tail or "EUR" in tail.upper():
            cur = "EUR"
        elif "$" in tail or "USD" in tail.upper():
            cur = "USD"
    nums = [int(n) for n in re.findall(r'<data value="(\d{4,})">', block)]
    if not nums:
        return None, None, None
    start = block.find("<data value=")
    near = strip_tags(block[start:start + 400]) if start > 0 else ""
    # почасовые ставки не сравнимы с месячными окладами — считаем, что зарплата
    # не указана, иначе статистика уезжает
    if re.search(r"(за|/|в)\s*час", near, re.I):
        return None, None, cur
    if len(nums) >= 2:
        return min(nums[0], nums[1]), max(nums[0], nums[1]), cur
    i = block.find("<data value=")
    lead = strip_tags(block[max(0, i - 60):i])[-30:] if i > 0 else ""
    if "до" in lead.lower():
        return None, nums[0], cur
    return nums[0], None, cur


hh = Source("hh.ru", "https://hh.ru")
zarplata = Source("zarplata.ru", "https://zarplata.ru")
