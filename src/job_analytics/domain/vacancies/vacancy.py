"""Вакансия как сущность: сама решает, свежая ли она и какие у неё навыки."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Iterable

from ..shared.money import Currency, Money, Period

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


@dataclass(frozen=True, slots=True)
class Skill:
    name: str

    def __post_init__(self) -> None:
        cleaned = " ".join(self.name.split())
        if len(cleaned) < 2 or len(cleaned) > 40:
            raise ValueError("навык слишком короткий или длинный")
        object.__setattr__(self, "name", cleaned)

    def matches(self, pattern: str) -> bool:
        return pattern.lower() in self.name.lower()


@dataclass(frozen=True, slots=True)
class Skills:
    items: tuple[Skill, ...] = ()

    @classmethod
    def parse(cls, raw: Iterable[str] | None) -> "Skills":
        result: list[Skill] = []
        for value in raw or ():
            try:
                result.append(Skill(str(value)))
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
        return pattern.lower() in self.name.lower()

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

    def has_skill(self, pattern: str) -> bool:
        return self.skills.contains(pattern)

    def has_company(self, pattern: str) -> bool:
        return self.company.matches(pattern)

    @classmethod
    def from_raw(cls, raw: dict) -> "Vacancy | None":
        """Переходник от парсеров к домену: мусор отбрасывается здесь."""
        try:
            published = raw.get("published_at")
            when = None
            if published:
                try:
                    when = datetime.fromisoformat(str(published)[:19])
                except ValueError:
                    when = None
            return cls(
                source=raw["source"],
                url=raw["url"],
                title=raw.get("title") or "",
                company=Company.parse(raw.get("company")),
                salary=Money(
                    min=raw.get("salary_min"),
                    max=raw.get("salary_max"),
                    currency=Currency.parse(raw.get("currency")),
                    period=Period(str(raw.get("period") or "month")),
                ),
                region=(raw.get("region") or None),
                email=(raw.get("email") or None),
                description=(raw.get("description") or "")[:4000],
                skills=Skills.parse(raw.get("skills")),
                published_at=when,
            )
        except (ValueError, KeyError, TypeError):
            return None
