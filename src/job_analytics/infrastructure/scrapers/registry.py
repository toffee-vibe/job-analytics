"""Реестр площадок: модуль-парсер + страна, в которую он пишет."""
from __future__ import annotations

import inspect
from dataclasses import dataclass
from types import ModuleType

from ...application.ports import SearchCriteria
from . import (
    arbeitnow,
    berlinstartupjobs,
    habr,
    hh,
    linkedin_jobs,
    linkedin_posts,
    himalayas,
    jobicy,
    nomads,
    rabota,
    remoteok,
    remotive,
    serbia,
    superjob,
    telegram,
    turkey,
    wwr,
    zarplata,
)


def _wants_criteria(func) -> bool:  # noqa: ANN001
    try:
        first = next(iter(inspect.signature(func).parameters))
    except (StopIteration, TypeError, ValueError):
        return False
    return first == "criteria"


@dataclass(frozen=True, slots=True)
class ModuleSource:
    """Адаптер: приводит интерфейс модуля-парсера к порту JobSource."""

    key: str
    country: str
    module: ModuleType

    @property
    def name(self) -> str:
        return getattr(self.module, "NAME", self.key)

    def search(self, criteria: SearchCriteria, progress) -> list[dict]:
        # новые адаптеры принимают SearchCriteria, старые — набор аргументов
        if _wants_criteria(self.module.search):
            return self.module.search(criteria, progress=progress)
        return self.module.search(
            criteria.query,
            salary_from=criteria.salary_from,
            exclude_no_salary=criteria.only_with_salary,
            region={"areas": list(criteria.areas), "name": criteria.region_name},
            on_progress=progress,
        )


def _build() -> dict[str, ModuleSource]:
    sources = {
        "hh": ModuleSource("hh", "RU", hh),
        "zarplata": ModuleSource("zarplata", "RU", zarplata),
        "habr": ModuleSource("habr", "RU", habr),
        "superjob": ModuleSource("superjob", "RU", superjob),
        "rabota": ModuleSource("rabota", "RU", rabota),
        "telegram": ModuleSource("telegram", "RU", telegram),
        "infostud": ModuleSource("infostud", "RS", serbia),
        "isbul": ModuleSource("isbul", "TR", turkey),
        "remoteok": ModuleSource("remoteok", "AM", remoteok),
        "remotive": ModuleSource("remotive", "AM", remotive),
        "himalayas": ModuleSource("himalayas", "AM", himalayas),
        "nomads": ModuleSource("nomads", "AM", nomads),
        "wwr": ModuleSource("wwr", "AM", wwr),
        "jobicy": ModuleSource("jobicy", "AM", jobicy),
        "arbeitnow": ModuleSource("arbeitnow", "EU", arbeitnow),
        "bsj": ModuleSource("bsj", "EU", berlinstartupjobs),
        # LinkedIn работает по всему миру: GLOBAL проходит любой фильтр стран
        "linkedin_jobs": ModuleSource("linkedin_jobs", "GLOBAL", linkedin_jobs),
        "linkedin_posts": ModuleSource("linkedin_posts", "GLOBAL", linkedin_posts),
    }
    return sources


SOURCES: dict[str, ModuleSource] = _build()


def available_sources() -> list[dict]:
    return [{"key": s.key, "name": s.name, "country": s.country} for s in SOURCES.values()]
