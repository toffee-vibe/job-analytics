"""LinkedIn: посты.

Публичного поиска постов у LinkedIn нет, поэтому:
1. если задан LINKEDIN_POSTS (список ссылок через запятую) — читаем их напрямую;
2. иначе пробуем найти посты через DuckDuckGo (site:linkedin.com/posts);
3. если поиск закрыт капчей — возвращаем пусто и честно пишем причину в прогресс.
"""
from __future__ import annotations

import html as htmllib
import os
import re
import time
import urllib.parse

from selectolax.lexbor import LexborHTMLParser

from .common import finalize, fetch

NAME = "linkedin.com/posts"
SEARCH = "https://html.duckduckgo.com/html/"


def decode_redirect(href: str) -> str:
    """DuckDuckGo отдаёт ссылки через свой редирект — достаём настоящий адрес."""
    if not href:
        return ""
    if href.startswith("//"):
        href = "https:" + href
    parsed = urllib.parse.urlparse(href)
    if "duckduckgo.com" in parsed.netloc:
        target = urllib.parse.parse_qs(parsed.query).get("uddg", [""])[0]
        if target:
            return target
    return href


def parse_results(html: str, name: str = NAME) -> list[dict]:
    """Достаём посты из выдачи: сначала селекторами, потом регуляркой —
    разметка DuckDuckGo меняется."""
    items: list[dict] = []
    seen: set[str] = set()

    tree = LexborHTMLParser(html)
    for node in tree.css("div.result, div.web-result"):
        link = node.css_first("a.result__a") or node.css_first("a[href*='uddg']")
        if link is None:
            continue
        url = decode_redirect(link.attributes.get("href") or "").split("?")[0]
        if "linkedin.com/posts/" not in url or url in seen:
            continue
        snippet_node = node.css_first(".result__snippet")
        seen.add(url)
        items.append({
            "source": name, "url": url, "title": link.text(strip=True) or "пост LinkedIn",
            "company": "", "salary_min": None, "salary_max": None, "currency": "USD",
            "region": None, "email": None,
            "description": snippet_node.text(strip=True)[:4000] if snippet_node else "",
            "skills": [], "published_at": None,
        })

    if not items:  # запасной разбор: ищем ссылки с uddg= в сыром HTML
        for match in re.finditer(r'href="([^"]*uddg=[^"]*)"', html):
            url = decode_redirect(htmllib.unescape(match.group(1))).split("?")[0]
            if "linkedin.com/posts/" in url and url not in seen:
                seen.add(url)
                items.append({
                    "source": name, "url": url, "title": "пост LinkedIn", "company": "",
                    "salary_min": None, "salary_max": None, "currency": "USD",
                    "region": None, "email": None, "description": "",
                    "skills": [], "published_at": None,
                })
    return items


def _configured_urls() -> list[str]:
    raw = os.environ.get("LINKEDIN_POSTS", "")
    return [part.strip() for part in raw.split(",") if part.strip()]


def _from_url(url: str) -> dict:
    page = fetch(url)
    tree = LexborHTMLParser(page)
    title = tree.css_first("meta[property='og:title']")
    desc = tree.css_first("meta[property='og:description']")
    return {
        "source": NAME, "url": url, "title": (title.attributes.get("content") if title else "") or "пост LinkedIn",
        "company": "", "salary_min": None, "salary_max": None, "currency": "USD",
        "region": None, "email": None,
        "description": ((desc.attributes.get("content") if desc else "") or "")[:4000],
        "skills": [], "published_at": None,
    }


def search(criteria, progress=None) -> list[dict]:
    items: list[dict] = []
    urls = _configured_urls()
    if urls:
        for url in urls[:50]:
            try:
                items.append(_from_url(url))
            except Exception:
                continue
            if progress:
                progress(len(items), "постов %d" % len(items))

    if not items:
        params = {"q": 'site:linkedin.com/posts "%s" hiring' % criteria.query, "kl": "us-en"}
        try:
            html = fetch(SEARCH + "?" + urllib.parse.urlencode(params))
        except Exception as exc:
            if progress:
                progress(0, "поиск постов недоступен: %s" % exc)
            return []
        if "anomaly" in html.lower() or "captcha" in html.lower():
            if progress:
                progress(0, "поиск постов закрыт капчей — задай LINKEDIN_POSTS")
            return []
        items = parse_results(html)
        time.sleep(1.5)

    if progress:
        progress(len(items), "постов %d" % len(items))
    return finalize(items, criteria.salary_from, criteria.only_with_salary)
