"""Фоновая догрузка деталей вакансий: описание, дата, почта, навыки.

hh отдаёт данные только на странице вакансии, поэтому догрузка идёт отдельным
потоком: три параллельных запроса (~5 страниц в секунду), курсор в базе, при
капче — длинная пауза. Навыки считаются по тексту вакансии: блок «Ключевые
навыки» hh больше не отдаёт в разметке.
"""
from __future__ import annotations

import concurrent.futures
import re
import time

import structlog

from ..domain.vacancies.skill_lexicon import extract_skills

log = structlog.get_logger("job_analytics.enrich")

WORKERS = 1        # hh быстро отдаёт капчу на параллельные запросы
REQUEST_PAUSE = 1.2


class EnrichmentWorker:
    def __init__(self, vacancies, collections=None,  # noqa: ANN001
                 pause: float = REQUEST_PAUSE) -> None:
        self._vacancies = vacancies
        self._collections = collections
        self._pause = pause

    @staticmethod
    def _parse(html: str) -> dict:
        from .scrapers.common import EMAIL_RE, strip_tags
        from .scrapers.hhlike import HTMLParser

        tree = HTMLParser(html)
        tags = [node.text(strip=True) for node in tree.css('[data-qa="skills-element"]')]
        match = re.search(r'data-qa="vacancy-description"[^>]*>(.*?)</div>\s*</div>', html, re.S)
        description = strip_tags(match.group(1)) if match else ""
        date_match = re.search(r'"datePosted"\s*:\s*"([^"]+)"', html)
        email_match = EMAIL_RE.search(description)
        return {
            "description": description,
            "tags": [t for t in dict.fromkeys(tags) if t][:20],
            "published_at": date_match.group(1)[:19] if date_match else None,
            "email": email_match.group(0) if email_match else None,
        }

    def _fetch(self, row: tuple[int, str, str]) -> tuple[tuple[int, str, str], dict | None, str | None]:
        vacancy_id, url, _title = row
        try:
            html = self._vacancies_fetch(url)
        except Exception as exc:  # noqa: BLE001
            return row, None, str(exc)[:120]
        if "account/captcha" in html or "Подтвердите, что вы не робот" in html:
            return row, None, "captcha"
        time.sleep(self._pause)
        return row, self._parse(html), None

    @staticmethod
    def _vacancies_fetch(url: str) -> str:
        from .scrapers.common import fetch

        return fetch(url)

    def _local_pass(self, limit: int = 200) -> int:
        """Сначала бесплатно: у кого уже есть описание, навыки берём из текста."""
        rows = getattr(self._vacancies, "described_without_skills", None)
        if rows is None:
            return 0
        done = 0
        for vacancy_id, title, description in rows(limit):
            skills = extract_skills(title + " " + description)
            self._vacancies.save_details(vacancy_id, description, skills, None, None)
            done += 1
        return done

    def _titles_pass(self, limit: int = 500) -> int:
        """Навыки по одному названию: бесплатно и сразу. Детали догрузятся позже."""
        pending = getattr(self._vacancies, "titled_without_skills", None)
        if pending is None:
            return 0
        done = 0
        for vacancy_id, title in pending(limit):
            skills = extract_skills(title)
            self._vacancies.set_skills(vacancy_id, skills or None)
            done += 1
        return done

    def run_once(self, limit: int = 60) -> int:
        titles = self._titles_pass()
        if titles:
            return titles
        local = self._local_pass()
        if local:
            return local
        rows = self._vacancies.pending_details(limit)
        if not rows:
            return 0
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for row, parsed, error in pool.map(self._fetch, rows):
                if error == "captcha":
                    log.warning("captcha_detected", pause_minutes=5)
                    time.sleep(5 * 60)
                    return done
                if parsed is None:
                    log.warning("detail_failed", url=row[1], error=error)
                    continue
                vacancy_id, _url, title = row
                skills = parsed["tags"] or extract_skills(title + " " + parsed["description"])
                if not parsed["description"] and not skills:
                    # разметка не разобралась: не помечаем строку готовой
                    self._vacancies.mark_attempt(vacancy_id, "пустой разбор страницы")
                    continue
                self._vacancies.save_details(
                    vacancy_id, parsed["description"], skills,
                    parsed["published_at"], parsed["email"])
                done += 1
        return done

    def run_forever(self, idle_pause: float = 120.0) -> None:
        log.info("enrichment_started")
        while True:
            try:
                # не мешаем сбору: два потока запросов к hh ловят капчу быстрее
                if self._collections is not None and self._collections.has_running():
                    time.sleep(60)
                    continue
                if not self.run_once():
                    time.sleep(idle_pause)
            except Exception:  # noqa: BLE001
                log.exception("enrichment_failed")
                time.sleep(idle_pause)
