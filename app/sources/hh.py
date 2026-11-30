import html as htmllib
import re
import time
import urllib.parse
import urllib.request

NAME = "hh.ru"
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
        "Accept": "text/html,application/xhtml+xml",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def strip_tags(s):
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", htmllib.unescape(s)).strip()


def parse_salary(text):
    if not text:
        return None, None, None
    t = htmllib.unescape(text).replace("\xa0", " ").replace("\u2009", "")
    nums = [int(n.replace(" ", "")) for n in re.findall(r"\d[\d ]{2,}", t)]
    nums = [n for n in nums if n >= 1000]
    if not nums:
        return None, None, None
    lo = hi = None
    has_from = bool(re.search(r"\bот\b", t))
    has_to = bool(re.search(r"\bдо\b", t))
    if has_from and has_to and len(nums) >= 2:
        lo, hi = nums[0], nums[1]
    elif has_from:
        lo = nums[0]
    elif has_to:
        hi = nums[0]
    else:
        lo = nums[0]
    if lo and hi and hi < lo:
        lo, hi = hi, lo
    cur = "RUB"
    if "$" in t or "USD" in t.upper():
        cur = "USD"
    elif "€" in t or "EUR" in t.upper():
        cur = "EUR"
    return lo, hi, cur


def salary_from_block(block):
    """Зарплата из карточки выдачи: hh кладёт числа в <data value="300000">."""
    cur = "RUB"
    cm = re.search(r'<data value="(RUB|USD|EUR|KZT|BYN|UZS|GEL)">', block)
    if cm:
        cur = cm.group(1)
    nums = [int(n) for n in re.findall(r'<data value="(\d{4,})">', block)]
    if not nums:
        return None, None, None
    if len(nums) >= 2:
        lo, hi = min(nums[0], nums[1]), max(nums[0], nums[1])
    else:
        before = strip_tags(block)[:200]
        i = block.find("<data value=")
        lead = strip_tags(block[max(0, block.rfind(">", 0, i) - 40):i])[-40:] if i > 0 else ""
        lo, hi = (None, nums[0]) if "до" in lead.lower() else (nums[0], None)
    return lo, hi, cur


def search(query, salary_from=None, exclude_no_salary=False, max_pages=4, detail_limit=25,
           on_progress=None, stop=None):
    items = []
    seen = set()
    for page in range(max_pages):
        params = {"text": query, "items_on_page": "50", "page": str(page), "area": "1"}
        if salary_from:
            params["salary"] = str(salary_from)
            params["only_with_salary"] = "true" if exclude_no_salary else "false"
        elif exclude_no_salary:
            params["only_with_salary"] = "true"
        url = "https://hh.ru/search/vacancy?" + urllib.parse.urlencode(params)
        try:
            page_html = fetch(url)
        except Exception as e:  # сеть/блокировка
            if not items:
                raise RuntimeError("hh.ru недоступен: %s" % e) from e
            break
        blocks = page_html.split('data-qa="vacancy-serp__vacancy"')
        if len(blocks) <= 1:
            page_html = ""
            break
        for block in blocks[1:]:
            m = re.search(r'data-qa="serp-item__title"\s+tabindex="0"\s+href="([^"]+)"', block)
            if not m:
                m = re.search(r'href="(https://hh\.ru/vacancy/\d+[^"]*)"', block)
            if not m:
                continue
            link = htmllib.unescape(m.group(1)).split("?")[0]
            tid = re.search(r"/vacancy/(\d+)", link)
            if not tid or tid.group(1) in seen:
                continue
            seen.add(tid.group(1))
            tmatch = re.search(r'data-qa="serp-item__title-text"[^>]*>(.*?)</span>', block, re.S)
            title = strip_tags(tmatch.group(1)) if tmatch else ""
            if not title:
                continue
            ematch = re.search(r'data-qa="vacancy-serp__vacancy-employer-text"[^>]*>(.*?)</span>', block, re.S)
            company = strip_tags(ematch.group(1)) if ematch else ""
            lo, hi, cur = salary_from_block(block)
            if exclude_no_salary and not (lo or hi):
                continue
            if salary_from and (hi or lo or 0) < salary_from:
                continue
            amatch = re.search(r'data-qa="vacancy-serp__vacancy-address"[^>]*>(.*?)</span>', block, re.S)
            region = strip_tags(amatch.group(1)) if amatch else None
            items.append({
                "source": NAME, "url": link, "title": title, "company": company,
                "salary_min": lo, "salary_max": hi, "currency": cur, "region": region,
                "email": None, "description": "", "skills": [], "published_at": None,
                "_id": tid.group(1),
            })
        if on_progress:
            on_progress(len(items), "найдено %d" % len(items))
        if stop and stop():
            break
        if not blocks:
            break
        time.sleep(0.3)

    for i, it in enumerate(items[:detail_limit]):
        if stop and stop():
            break
        try:
            detail = fetch(it["url"])
        except Exception:
            continue
        dm = re.search(r'data-qa="vacancy-description"[^>]*>(.*?)</div>\s*</div>', detail, re.S)
        desc = strip_tags(dm.group(1)) if dm else ""
        it["description"] = desc[:4000]
        skills = re.findall(r'data-qa="skills-element"[^>]*>(.*?)</li>', detail, re.S)
        if not skills:
            skills = re.findall(r'data-qa="bloko-tag__text"[^>]*>(.*?)</span>', detail, re.S)
        it["skills"] = list(dict.fromkeys(strip_tags(s) for s in skills if strip_tags(s)))[:20]
        em = EMAIL_RE.search(desc)
        if em:
            it["email"] = em.group(0)
        if on_progress and i % 5 == 0:
            on_progress(len(items), "детали %d/%d" % (i + 1, min(detail_limit, len(items))))
        time.sleep(0.35)

    for it in items:
        it.pop("_id", None)
    return items
