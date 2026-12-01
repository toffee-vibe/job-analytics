"""LinkedIn: вакансии через гостевой поиск.

Публичная выдача отдаётся без авторизации, но с лимитами: при 429 адаптер
честно падает, а не делает вид, что вакансий нет.
"""
from __future__ import annotations

import re
import time
import urllib.parse

from selectolax.lexbor import LexborHTMLParser

from .common import finalize, fetch

NAME = "linkedin.com"
BASE = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"


def _location(criteria) -> str:  # noqa: ANN001
    return (criteria.region_name or "").strip()


def parse_cards(html: str, name: str = NAME) -> list[dict]:
    tree = LexborHTMLParser(html)
    items: list[dict] = []
    seen: set[str] = set()
    for card in tree.css("div.base-card, li"):
        link = card.css_first("a.base-card__full-link") or card.css_first("a[href*='/jobs/view/']")
        if link is None:
            continue
        href = (link.attributes.get("href") or "").split("?")[0]
        if "/jobs/view/" not in href or href in seen:
            continue
        seen.add(href)
        title_node = card.css_first(".base-search-card__title") or card.css_first("h3")
        company_node = card.css_first(".base-search-card__subtitle") or card.css_first("h4")
        location_node = card.css_first(".job-search-card__location")
        time_node = card.css_first("time")
        title = title_node.text(strip=True) if title_node else ""
        if not title:
            continue
        items.append({
            "source": name,
            "url": href,
            "title": title,
            "company": company_node.text(strip=True) if company_node else "",
            "salary_min": None, "salary_max": None, "currency": "USD",
            "region": location_node.text(strip=True) if location_node else None,
            "email": None, "description": "",
            "skills": [],
            "published_at": (time_node.attributes.get("datetime") if time_node else None),
        })
    return items


def search(criteria, progress=None) -> list[dict]:
    query = criteria.query
    location = _location(criteria)
    items: list[dict] = []
    for page in range(4):  # гостевая выдача отдаёт по 25 карточек на страницу
        params = {"keywords": query, "start": str(page * 25)}
        if location:
            params["location"] = location
        url = BASE + "?" + urllib.parse.urlencode(params)
        try:
            html = fetch(url)
        except Exception as exc:
            if not items:
                raise RuntimeError("linkedin.com недоступен: %s" % exc) from exc
            break
        page_items = parse_cards(html)
        new = [i for i in page_items if i["url"] not in {x["url"] for x in items}]
        items.extend(new)
        if progress:
            progress(len(items), "найдено %d" % len(items))
        if not new:
            break
        time.sleep(1.5)  # гостевая выдача быстро упирается в лимит
    return finalize(items, criteria.salary_from, criteria.only_with_salary, location or None)
