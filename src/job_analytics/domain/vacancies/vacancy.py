"""Вакансия как сущность: сама решает, свежая ли она и какие у неё навыки."""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Iterable

from ..shared.money import Currency, Money, Period
from .skill_lexicon import canonical_skill

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
MAX_SKILL_LENGTH = 60


@dataclass(frozen=True, slots=True)
class Skill:
    name: str

    def __post_init__(self) -> None:
        cleaned = " ".join(self.name.split())
        if not cleaned or len(cleaned) > MAX_SKILL_LENGTH:
            raise ValueError("навык пустой или слишком длинный")
        object.__setattr__(self, "name", cleaned)

    def matches(self, pattern: str) -> bool:
        """Целиком, а не подстрокой: Java не должна ловить JavaScript."""
        pattern = pattern.strip()
        if not pattern:
            return False
        return re.search(rf"(?<!\w){re.escape(pattern)}(?!\w)", self.name, re.IGNORECASE) is not None


@dataclass(frozen=True, slots=True)
class Skills:
    items: tuple[Skill, ...] = ()

    @classmethod
    def parse(cls, raw: Iterable[str] | None) -> "Skills":
        result: list[Skill] = []
        for value in raw or ():
            if not isinstance(value, str) or not value.strip():
                continue
            try:
                result.append(Skill(canonical_skill(value)))
            except ValueError:
                continue
        seen: set[str] = set()
        unique: list[Skill] = []
        for skill in result:  # первое написание побеждает, дубли по регистру — прочь
            key = skill.name.lower()
            if key not in seen:
                seen.add(key)
                unique.append(skill)
        return cls(tuple(unique))

    def __iter__(self):
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)

    def merge(self, other: "Skills") -> "Skills":
        """Объединение наборов: одна вакансия с двух площадок может отдать разные теги."""
        merged = list(self.items)
        seen = {s.name.lower() for s in merged}
        for skill in other.items:
            if skill.name.lower() not in seen:
                merged.append(skill)
                seen.add(skill.name.lower())
        return Skills(tuple(merged))

    def contains(self, pattern: str) -> bool:
        return any(s.matches(pattern) for s in self.items)

    def as_list(self) -> list[str]:
        return [s.name for s in self.items]


@dataclass(frozen=True, slots=True)
class Company:
    name: str

    @classmethod
    def parse(cls, raw: str | None) -> "Company":
        return cls(" ".join((raw or "").split()))

    def matches(self, pattern: str) -> bool:
        """Компании ищем подстрокой: «Сбер» должен найти «Тех-сбер»."""
        pattern = pattern.strip().lower()
        return bool(pattern) and pattern in self.name.lower()

    def __bool__(self) -> bool:
        return bool(self.name)


@dataclass(frozen=True, slots=True)
class Vacancy:
    source: str
    url: str
    title: str
    company: Company = field(default_factory=lambda: Company(""))
    salary: Money = field(default_factory=Money.none)
    region: str | None = None
    email: str | None = None
    description: str = ""
    skills: Skills = field(default_factory=Skills)
    published_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.url:
            raise ValueError("у вакансии нет ссылки")
        if not self.title.strip():
            raise ValueError("у вакансии нет названия")

    @property
    def is_fresh_default(self) -> bool:
        return self.is_fresh(datetime.now(timezone.utc), timedelta(days=120))

    def is_fresh(self, now: datetime, max_age: timedelta) -> bool:
        if self.published_at is None:
            return True
        published = self.published_at
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        return now - published <= max_age

    @property
    def fingerprint(self) -> str:
        """Отпечаток для склейки дублей: одна вакансия на разных площадках.

        Город входит в отпечаток намеренно: «менеджер» в Москве и в Казани —
        разные вакансии, склеивать их нельзя.
        """
        title = " ".join(self.title.lower().split())
        company = " ".join((self.company.name if self.company else "").lower().split())
        city = " ".join((self.region or "").split(",")[0].lower().split())
        if not title or not company:
            # без названия или компании склеивать нельзя: иначе все посты
            # LinkedIn с заголовком «пост LinkedIn» станут одной вакансией
            return self.url
        return "|".join(part for part in (company, title, city) if part)

    def with_rub_salary(self, rates) -> "Vacancy":  # noqa: ANN001
        """Копия с зарплатой в рублях. Незнакомую валюту оставляем как есть."""
        if self.salary.is_empty or self.salary.currency is Currency.RUB:
            return self
        rate = rates.rub_rate(self.salary.currency)
        if not rate:
            return self
        return replace(self, salary=self.salary.in_rub(rate))

    def merge(self, other: "Vacancy") -> "Vacancy":
        """Склеивает дубль: навыки объединяются, остальное берётся где полнее."""
        richer = other if (self.salary.is_empty and not other.salary.is_empty) else self
        # зарплата выбирается детерминированно: иначе медиана зависит от порядка строк
        candidates = [s for s in (self.salary, other.salary) if not s.is_empty]

        def rank(money: Money) -> tuple[int, float]:
            known = 1 if money.currency is Currency.RUB else 0
            return known, money.monthly.midpoint or 0

        salary = max(candidates, key=rank) if candidates else Money()
        return Vacancy(
            source=richer.source,
            url=richer.url,
            title=richer.title,
            company=richer.company if richer.company else (self.company or other.company),
            salary=salary,
            region=richer.region or self.region or other.region,
            email=richer.email or self.email or other.email,
            description=max((self.description, other.description), key=len),
            skills=self.skills.merge(other.skills),
            published_at=self.published_at or other.published_at,
        )

    def has_skill(self, pattern: str) -> bool:
        return self.skills.contains(pattern)

    def has_company(self, pattern: str) -> bool:
        return self.company.matches(pattern)

    @staticmethod
    def _money(raw: dict) -> Money:
        def number(value) -> int | None:
            if value is None or isinstance(value, bool):
                return None
            try:
                result = int(value)
            except (TypeError, ValueError):
                return None
            return result if result >= 0 else None

        return Money(
            min=number(raw.get("salary_min")),
            max=number(raw.get("salary_max")),
            currency=Currency.parse(raw.get("currency")),
            period=Period.parse(raw.get("period")),
        )

    @staticmethod
    def _date(raw) -> datetime | None:
        if not raw:
            return None
        text = str(raw).strip().replace("Z", "+00:00")
        if len(text) == 10:  # только дата
            text += "T00:00:00+00:00"
        try:
            value = datetime.fromisoformat(text)
        except ValueError:
            return None
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

    @classmethod
    def from_raw(cls, raw: dict) -> "Vacancy | None":
        """Переходник от парсеров к домену: мусор отбрасывается здесь."""
        try:
            return cls(
                source=raw["source"],
                url=raw["url"],
                title=str(raw.get("title") or "").strip(),
                company=Company.parse(str(raw.get("company") or "")),
                salary=cls._money(raw),
                region=cls._text(raw.get("region")),
                email=cls._text(raw.get("email")),
                description=str(raw.get("description") or "")[:4000],
                skills=Skills.parse(cls._skills(raw.get("skills"))),
                published_at=cls._date(raw.get("published_at")),
            )
        except (ValueError, KeyError, TypeError, AttributeError):
            return None

    @staticmethod
    def _text(value) -> str | None:  # noqa: ANN001
        return value.strip() if isinstance(value, str) and value.strip() else None

    @staticmethod
    def _skills(raw) -> list[str]:  # noqa: ANN001
        if isinstance(raw, str):
            return [part.strip() for part in raw.split(",") if part.strip()]
        if isinstance(raw, (list, tuple, set)):
            return [str(item) for item in raw]
        return []
