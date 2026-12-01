"""Аналитика по выборке: статистика и частоты считаются на доменных объектах."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

from ..shared.money import Currency, Money
from .vacancy import Vacancy

# Ниже этой месячной суммы вакансии почти наверняка подработка или почасовка,
# которая пролезла в разбор как «месячная». Такие значения портят минимум.
MIN_MONTHLY = 15_000


def _round(value: float) -> int:
    """Обычное округление: round() в Python банковское и смещает медиану."""
    return int(value + 0.5)


@dataclass(frozen=True, slots=True)
class SalarySummary:
    count: int
    minimum: int | None
    maximum: int | None
    mean: int | None
    median: int | None
    p10: int | None
    p25: int | None
    p75: int | None
    p90: int | None

    @classmethod
    def from_values(cls, values: Sequence[float]) -> "SalarySummary":
        values = sorted(v for v in values if v is not None)
        if not values:
            return cls(0, None, None, None, None, None, None, None, None)

        def quantile(p: float) -> int:
            k = (len(values) - 1) * p
            lo = int(k)
            hi = min(lo + 1, len(values) - 1)
            return _round(values[lo] + (values[hi] - values[lo]) * (k - lo))

        return cls(
            count=len(values),
            minimum=_round(values[0]),
            maximum=_round(values[-1]),
            mean=_round(sum(values) / len(values)),
            median=quantile(0.5),
            p10=quantile(0.10),
            p25=quantile(0.25),
            p75=quantile(0.75),
            p90=quantile(0.90),
        )


@dataclass(frozen=True, slots=True)
class Counter:
    name: str
    count: int


def deduplicate(vacancies: Iterable[Vacancy]) -> tuple[tuple[Vacancy, ...], int]:
    """Склеивает одну и ту же вакансию с разных площадок.

    Для аналитики это обязательно: иначе вакансия, опубликованная на hh и
    zarplata, считается дважды и завышает частоты. Для списка ссылок дубли
    остаются — там нужны все адреса. Навыки объединяются.
    """
    grouped: dict[str, Vacancy] = {}
    order: list[str] = []
    merged = 0
    for vacancy in vacancies:
        key = vacancy.fingerprint
        if key in grouped:
            grouped[key] = grouped[key].merge(vacancy)
            merged += 1
        else:
            grouped[key] = vacancy
            order.append(key)
    return tuple(grouped[key] for key in order), merged


@dataclass(frozen=True, slots=True)
class Analysis:
    vacancies: tuple[Vacancy, ...]
    salary: SalarySummary
    skills: tuple[Counter, ...]
    companies: tuple[Counter, ...]
    sources: tuple[Counter, ...]
    duplicates: int = 0

    @classmethod
    def build(cls, vacancies: Iterable[Vacancy], dedupe: bool = True) -> "Analysis":
        rows = tuple(vacancies)
        duplicates = 0
        if dedupe:
            rows, duplicates = deduplicate(rows)
        monthly: list[float] = []
        for vacancy in rows:
            money: Money = vacancy.salary.monthly  # почасовка приводится к месяцу
            if money.currency is not Currency.RUB:
                continue
            midpoint = money.midpoint
            if midpoint is None or midpoint < MIN_MONTHLY:
                continue
            monthly.append(midpoint)

        skills: dict[str, int] = {}
        companies: dict[str, int] = {}
        sources: dict[str, int] = {}
        for vacancy in rows:
            for skill in vacancy.skills:
                skills[skill.name] = skills.get(skill.name, 0) + 1
            if vacancy.company:
                companies[vacancy.company.name] = companies.get(vacancy.company.name, 0) + 1
            sources[vacancy.source] = sources.get(vacancy.source, 0) + 1

        def top(counter: dict[str, int], limit: int) -> tuple[Counter, ...]:
            ordered = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0].lower()))
            return tuple(Counter(name, count) for name, count in ordered[:limit])

        return cls(
            vacancies=rows,
            salary=SalarySummary.from_values(monthly),
            skills=top(skills, 20),
            companies=top(companies, 20),
            sources=top(sources, 50),
            duplicates=duplicates,
        )
