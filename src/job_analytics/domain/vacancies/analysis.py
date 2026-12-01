"""Аналитика по выборке: статистика и частоты считаются на доменных объектах."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Sequence

from ..shared.money import Currency, Money
from .vacancy import Vacancy

# Ниже этой месячной суммы вакансии почти наверняка подработка или почасовка,
# которая пролезла в разбор как «месячная». Такие значения портят минимум.
MIN_MONTHLY = 15_000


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
            return round(values[lo] + (values[hi] - values[lo]) * (k - lo))

        return cls(
            count=len(values),
            minimum=int(values[0]),
            maximum=int(values[-1]),
            mean=round(sum(values) / len(values)),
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

    @property
    def share(self) -> float:
        return 0.0


@dataclass(frozen=True, slots=True)
class Analysis:
    vacancies: tuple[Vacancy, ...]
    salary: SalarySummary
    skills: tuple[Counter, ...]
    companies: tuple[Counter, ...]
    sources: tuple[Counter, ...]

    @classmethod
    def build(cls, vacancies: Iterable[Vacancy]) -> "Analysis":
        rows = tuple(vacancies)
        rub = [
            v.salary.midpoint
            for v in rows
            if v.salary.currency is Currency.RUB
            and v.salary.midpoint is not None
            and v.salary.midpoint >= MIN_MONTHLY
        ]
        skills: dict[str, int] = {}
        companies: dict[str, int] = {}
        sources: dict[str, int] = {}
        for v in rows:
            for skill in v.skills:
                skills[skill.name] = skills.get(skill.name, 0) + 1
            if v.company:
                companies[v.company.name] = companies.get(v.company.name, 0) + 1
            sources[v.source] = sources.get(v.source, 0) + 1

        def top(counter: dict[str, int], limit: int) -> tuple[Counter, ...]:
            ordered = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0].lower()))
            return tuple(Counter(name, count) for name, count in ordered[:limit])

        return cls(
            vacancies=rows,
            salary=SalarySummary.from_values(rub),
            skills=top(skills, 20),
            companies=top(companies, 20),
            sources=top(sources, 50),
        )
