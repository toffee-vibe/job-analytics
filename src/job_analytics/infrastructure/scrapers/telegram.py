"""Telegram: читаем публичные превью каналов.

Каналы задаются пользователем в интерфейсе (t.me/s/<channel>), плюс есть
набор по умолчанию. Шаблон разбора — JSON с регулярками:
    {"title": "...", "company": "...", "salary": "..."}
"""
from __future__ import annotations

import html as htmllib
import json
import re
import time

from .common import EMAIL_RE, finalize, fetch, parse_salary, strip_tags_lines

NAME = "telegram"
DEFAULT_CHANNELS = ("forpython", "vacansii_it", "rabota_python", "itvacancy")


def _normalize(channel: str) -> str:
    name = channel.strip().rstrip("/")
    for prefix in ("https://t.me/s/", "https://t.me/", "t.me/s/", "t.me/", "@"):
        if name.startswith(prefix):
            name = name[len(prefix):]
    return name.split("?")[0]


def _grab(text: str, pattern: str | None, default: str = "") -> str:
    if not pattern:
        return default
    try:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    except re.error:
        return default
    if not match:
        return default
    return (match.group(1) if match.groups() else match.group(0)).strip() or default


def search(criteria, progress=None) -> list[dict]:
    words = [w.lower() for w in criteria.query.split() if len(w) > 2]
    template = criteria.template or {}
    channels = [_normalize(c) for c in criteria.channels] or list(DEFAULT_CHANNELS)
    channels = [c for c in dict.fromkeys(channels) if c]

    items: list[dict] = []
    for channel in channels:
        before = None
        for page in range(2):
            url = "https://t.me/s/" + channel + (("?before=" + str(before)) if before else "")
            try:
                html = fetch(url)
            except Exception:
                break
            posts = re.findall(r'data-post="([^"]+)"(.*?)(?=data-post="|\Z)', html, re.S)
            if not posts:
                break
            for post_id, body in posts:
                post_date = re.search(r'<time[^>]*datetime="([^"]+)"', body)
                match = re.search(
                    r'class="[^"]*tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>\s*'
                    r'<div class="tgme_widget_message_footer', body, re.S)
                if not match:
                    continue
                text = strip_tags_lines(htmllib.unescape(match.group(1)))
                if not text or len(text) < 40:
                    continue
                blob = text.lower()
                if words and not any(w in blob for w in words):
                    continue

                first_line = re.split(r"[\n.!?]", text)[0][:120].strip()
                title = _grab(text, template.get("title"), first_line) or text[:80]
                company = _grab(text, template.get("company"), "")
                region = _grab(text, template.get("region"), "") or None
                salary_pattern = template.get("salary")
                lo = hi = None
                cur = "RUB"
                if salary_pattern:
                    raw_salary = _grab(text, salary_pattern)
                    if raw_salary:
                        lo, hi, cur = parse_salary(raw_salary)
                if lo is None and hi is None and not salary_pattern:
                    lo, hi, cur = parse_salary(text)

                skills: list[str] = []
                skills_pattern = template.get("skills")
                if skills_pattern:
                    try:
                        found = re.findall(skills_pattern, text, re.IGNORECASE)
                    except re.error:
                        found = []
                    flat = []
                    for value in found:
                        if isinstance(value, tuple):
                            flat.extend(value)
                        elif value:
                            flat.append(value)
                    skills = list(dict.fromkeys(v.strip() for v in flat if v and v.strip()))[:20]
                elif template.get("tags"):
                    tag_source = _grab(text, template["tags"])
                    skills = [t.strip() for t in tag_source.split(",") if t.strip()][:20]

                email_match = EMAIL_RE.search(text)
                items.append({
                    "source": NAME, "url": "https://t.me/" + post_id,
                    "title": title, "company": company,
                    "salary_min": lo, "salary_max": hi, "currency": cur,
                    "region": region, "email": email_match.group(0) if email_match else None,
                    "description": text[:4000], "skills": skills,
                    "published_at": post_date.group(1)[:19] if post_date else None,
                })
            ids = [int(p[0].split("/")[1]) for p in posts if "/" in p[0]]
            if not ids:
                break
            before = min(ids)
            if progress:
                progress(len(items), "%s: %d" % (channel, len(items)))
            time.sleep(0.3)
    if progress:
        progress(len(items), "найдено %d" % len(items))
    return finalize(items, criteria.salary_from, criteria.only_with_salary)
