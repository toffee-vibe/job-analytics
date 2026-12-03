"""Superjob: карточки выдачи разбираем через selectolax.

Старые регулярки цеплялись за классы, которых больше нет (компания и город
выходили пустыми), поэтому карточку читаем целиком.
"""
import time
import urllib.parse

from selectolax.lexbor import LexborHTMLParser

from .common import finalize, fetch, parse_salary, strip_tags

NAME = "superjob.ru"
BASE = "https://russia.superjob.ru"


def parse_cards(html: str) -> list[dict]:
    tree = LexborHTMLParser(html)
    items = []
    for card in tree.css("div.f-test-search-result-item"):
        link = card.css_first("a[href*='/vakansii/']")
        if link is None:
            continue
        href = BASE + (link.attributes.get("href") or "").split("?")[0]
        title = strip_tags(link.text())
        if not title or len(title) < 3:
            continue
        salary_node = card.css_first(".f-test-text-company-item-salary")
        company_node = card.css_first(".f-test-text-vacancy-item-company-name")
        city = ""
        metro = card.css_first(".f-test-text-metro-location")
        if metro is not None:
            # внутри блока текст склеен: «МоскваНародное ополчение»;
            # город — самый длинный префикс этого текста среди вложенных спанов
            whole = metro.text(strip=True) or ""
            prefixes = [span.text(strip=True) for span in metro.css("span")]
            prefixes = [text for text in prefixes
                        if text and text != whole and whole.startswith(text)]
            if prefixes:
                city = max(prefixes, key=len)
        if not city:
            for span in card.css("span._3aLuv"):
                text = span.text(strip=True)
                if not text or len(text) > 40:
                    continue
                lowered = text.lower()
                if lowered.startswith("ищем кандидата") or "избранное" in lowered:
                    continue
                if "станц" in lowered:
                    continue
                city = text
                break
        salary_text = salary_node.text(strip=True) if salary_node else ""
        lo, hi, cur = parse_salary(salary_text)
        items.append({
            "source": NAME, "url": href, "title": title,
            "company": strip_tags(company_node.text()) if company_node else "",
            "salary_min": lo, "salary_max": hi, "currency": cur,
            "region": city or None,
            "email": None, "description": "", "skills": [], "published_at": None,
        })
    return items


def search(query, salary_from=None, exclude_no_salary=False, region=None,
           on_progress=None, max_pages=30, detail_limit=0):
    items: list[dict] = []
    seen: set[str] = set()
    for page in range(1, max_pages + 1):
        url = BASE + "/vacancy/search/?" + urllib.parse.urlencode({"keywords": query, "page": page})
        try:
            html = fetch(url)
        except Exception as exc:  # noqa: BLE001
            if not items:
                raise RuntimeError("%s недоступен: %s" % (NAME, exc)) from exc
            break
        page_items = [item for item in parse_cards(html) if item["url"] not in seen]
        for item in page_items:
            seen.add(item["url"])
        items.extend(page_items)
        if on_progress:
            on_progress(len(items), "страница %d" % page)
        if not page_items:
            break
        time.sleep(0.25)

    items = finalize(items, salary_from, exclude_no_salary, region and region.get("name"))
    if on_progress:
        on_progress(len(items), "подходящих %d" % len(items))
    return items
