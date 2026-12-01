import json
import re
import time
import urllib.parse
import urllib.request

from app.sources.common import EMAIL_RE, UA, finalize, fetch, strip_tags


class Source:
    def __init__(self, name, base, sweep=False):
        self.name = name
        self.base = base
        self.sweep = sweep
        self._areas = None

    def areas(self):
        """Все регионы России: поиск отдаёт максимум 40 страниц по 20 карточек,
        поэтому один и тот же запрос гоняем по регионам и склеиваем."""
        if self._areas is None:
            try:
                req = urllib.request.Request("https://api.hh.ru/areas/113",
                                             headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=20) as r:
                    data = json.loads(r.read().decode("utf-8", "ignore"))
                self._areas = [a["id"] for a in data.get("areas", [])]
            except Exception:
                self._areas = []
        return self._areas

    def search(self, query, salary_from=None, exclude_no_salary=False, region=None,
               on_progress=None, max_pages=100, detail_limit=120, budget=800):
        items, seen, requests = [], set(), 0
        areas = (region or {}).get("areas") or []
        if areas:
            area_ids = list(areas)
        elif self.sweep:
            # без общероссийского запроса: он всё равно упирается в те же 2000
            # и дублирует Москву — регионы вместе дают больше
            area_ids = self.areas()
        else:
            area_ids = [None]

        for area in area_ids:
            if requests >= budget:
                break
            pages = max_pages
            got_here = 0
            for page in range(pages):
                if requests >= budget:
                    break
                # hh отдаёт по 20 карточек на страницу; 100 страниц = 2000 вакансий
                # на один запрос, дальше режем запрос по регионам
                params = {"text": query, "items_on_page": "20", "page": str(page)}
                if area:
                    params["area"] = area
                if salary_from:
                    params["salary"] = str(salary_from)
                if exclude_no_salary:
                    params["only_with_salary"] = "true"
                url = self.base + "/search/vacancy?" + urllib.parse.urlencode(params)
                requests += 1
                try:
                    page_html = fetch(url)
                except Exception as e:
                    if not items:
                        raise RuntimeError("%s недоступен: %s" % (self.name, e)) from e
                    break
                blocks = page_html.split('data-qa="vacancy-serp__vacancy"')
                if len(blocks) <= 1:
                    break
                new = 0
                for block in blocks[1:]:
                    link = re.search(r'href="(https?://[^"]*/vacancy/\d+[^"]*)"', block)
                    if link:
                        url_v = link.group(1).split("?")[0]
                    else:
                        link = re.search(r'href="(/vacancy/\d+[^"]*)"', block)
                        if not link:
                            continue
                        url_v = self.base + link.group(1).split("?")[0]
                    if url_v in seen:
                        continue
                    tmatch = re.search(r'data-qa="serp-item__title-text"[^>]*>(.*?)</span>', block, re.S)
                    title = strip_tags(tmatch.group(1)) if tmatch else ""
                    if not title:
                        continue
                    seen.add(url_v)
                    new += 1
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
                got_here += new
                if on_progress:
                    on_progress(len(items), "найдено %d" % len(items))
                if new == 0:
                    break
                time.sleep(0.2)
            if on_progress:
                on_progress(len(items), "найдено %d" % len(items))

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
            time.sleep(0.25)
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
    i = start
    lead = strip_tags(block[max(0, i - 60):i])[-30:] if i > 0 else ""
    if "до" in lead.lower():
        return None, nums[0], cur
    return nums[0], None, cur


hh = Source("hh.ru", "https://hh.ru", sweep=True)
zarplata = Source("zarplata.ru", "https://zarplata.ru", sweep=False)
