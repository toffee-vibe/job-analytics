"""Деньги и период оплаты.

Почасовые и дневные ставки не сравнимы с месячными окладами, поэтому период —
часть значения, а не деталь парсинга.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Currency(str, Enum):
    RUB = "RUB"
    USD = "USD"
    EUR = "EUR"
    RSD = "RSD"
    TRY = "TRY"
    OTHER = "OTHER"  # UZS, KZT и прочее: в рублёвую статистику не идут

    @classmethod
    def parse(cls, value: str | None) -> "Currency":
        if not value:
            return cls.RUB
        try:
            return cls(str(value).upper())
        except ValueError:
            return cls.OTHER

    @property
    def symbol(self) -> str:
        return {"RUB": "₽", "USD": "$", "EUR": "€", "RSD": "RSD", "TRY": "₺"}.get(self.value, "")


class Period(str, Enum):
    MONTH = "month"
    YEAR = "year"
    HOUR = "hour"
    DAY = "day"
    UNKNOWN = "unknown"

    @classmethod
    def parse(cls, value: str | None) -> "Period":
        if not value:
            return cls.MONTH
        try:
            return cls(str(value).lower())
        except ValueError:
            return cls.UNKNOWN


@dataclass(frozen=True, slots=True)
class Money:
    """Вилка оплаты. Любая граница может отсутствовать («от 200 000»)."""

    min: int | None = None
    max: int | None = None
    currency: Currency = Currency.RUB
    period: Period = Period.MONTH

    def __post_init__(self) -> None:
        for field_name in ("min", "max"):
            value = getattr(self, field_name)
            if value is not None and not isinstance(value, int):
                object.__setattr__(self, field_name, None)
            elif value is not None and value < 0:
                object.__setattr__(self, field_name, None)
        if self.min is not None and self.max is not None and self.min > self.max:
            lo, hi = self.max, self.min
            object.__setattr__(self, "min", lo)
            object.__setattr__(self, "max", hi)

    @property
    def is_empty(self) -> bool:
        return self.min is None and self.max is None

    @property
    def is_monthly(self) -> bool:
        return self.period in (Period.MONTH, Period.UNKNOWN)

    @property
    def monthly(self) -> "Money":
        """Приводит границы к месяцу. Почасовка и подёнка — приближение (×160 / ×21)."""
        if self.is_empty or self.period in (Period.MONTH, Period.UNKNOWN):
            return self
        if self.period is Period.YEAR:
            return Money(
                min=round(self.min / 12) if self.min is not None else None,
                max=round(self.max / 12) if self.max is not None else None,
                currency=self.currency,
                period=Period.MONTH,
            )
        factor = 160 if self.period is Period.HOUR else 21
        return Money(
            min=self.min * factor if self.min is not None else None,
            max=self.max * factor if self.max is not None else None,
            currency=self.currency,
            period=Period.MONTH,
        )

    @property
    def midpoint(self) -> float | None:
        if self.is_empty:
            return None
        if self.min is None:
            return float(self.max)
        if self.max is None:
            return float(self.min)
        return (self.min + self.max) / 2

    def fits(self, minimum: int | None, maximum: int | None) -> bool:
        """Пересечение вилки с границами: «от N» значит, что вилка дотягивается
        до N, «до N» — что начинается не позже N. Вакансии без зарплаты
        проходят только если границы не заданы."""
        if self.is_empty:
            return minimum is None and maximum is None
        if minimum is not None and (self.max or self.min or 0) < minimum:
            return False
        if maximum is not None and (self.min or self.max or 0) > maximum:
            return False
        return True

    @classmethod
    def none(cls) -> "Money":
        return cls()
