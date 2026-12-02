"""Фоновая догрузка деталей вакансий: навыки, описание, дата, почта.

hh отдаёт навыки только на странице вакансии, а страниц тысячи. Поэтому догрузка
идёт не в сборе, а отдельным неторопливым потоком: 1 запрос в 2 секунды,
курсор в базе, при капче — длинная пауза. Прерывается и продолжается сам.
"""
from __future__ import annotations

import re
import time

import structlog

from ..domain.vacancies.vacancy import Skills
from ..infrastructure.persistence.sqlalchemy.repository import SqlAlchemyVacancyRepository

log = structlog.get_logger("job_analytics.enrich")


class EnrichmentWorker:
    def __init__(self, vacancies: SqlAlchemyVacancyRepository, pause: float = 2.0) -> None:
        self._vacancies = vacancies
        self._pause = pause

    def run_once(self, limit: int = 200) -> int:
        from .scrapers.common import EMAIL_RE, fetch, strip_tags
        from .scrapers.hhlike import HTMLParser

        rows = self._vacancies.pending_details(limit)
        done = 0
        for vacancy_id, url in rows:
            try:
                html = fetch(url)
            except Exception as exc:  # noqa: BLE001
                log.warning("detail_failed", url=url, error=str(exc)[:120])
                time.sleep(self._pause * 3)
                continue
            if "account/captcha" in html or "Подтвердите, что вы не робот" in html:
                log.warning("captcha_detected", pause_minutes=15)
                time.sleep(15 * 60)
                return done
            tree = HTMLParser(html)
            skills = [node.text(strip=True) for node in tree.css('[data-qa="skills-element"]')]
            skills = [s for s in dict.fromkeys(skills) if s][:20]
            match = re.search(r'data-qa="vacancy-description"[^>]*>(.*?)</div>\s*</div>', html, re.S)
            description = strip_tags(match.group(1)) if match else ""
            date_match = re.search(r'"datePosted"\s*:\s*"([^"]+)"', html)
            published = date_match.group(1)[:19] if date_match else None
            email_match = EMAIL_RE.search(description)
            self._vacancies.save_details(
                vacancy_id, description, skills, published,
                email_match.group(0) if email_match else None)
            done += 1
            time.sleep(self._pause)
        return done

    def run_forever(self, idle_pause: float = 120.0) -> None:
        log.info("enrichment_started")
        while True:
            try:
                # не мешаем сбору: два потока запросов к hh ловят капчу быстрее
                has_running = getattr(self._vacancies, "has_running", None)
                if has_running is not None and has_running():
                    time.sleep(60)
                    continue
                if not self.run_once():
                    time.sleep(idle_pause)
            except Exception:  # noqa: BLE001
                log.exception("enrichment_failed")
                time.sleep(idle_pause)
