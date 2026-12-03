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
    UZS = "UZS"
    KZT = "KZT"
    BYN = "BYN"
    GEL = "GEL"
    AMD = "AMD"
    AZN = "AZN"
    KGS = "KGS"
    UAH = "UAH"
    OTHER = "OTHER"  # не распознали: в рублёвую статистику не идёт

    @classmethod
    def parse(cls, value) -> "Currency":  # noqa: ANN001
        if isinstance(value, cls):
            return value
        if not value:
            return cls.RUB
        try:
            return cls(str(value).upper())
        except ValueError:
            return cls.OTHER

    @property
    def symbol(self) -> str:
        return {"RUB": "₽", "USD": "$", "EUR": "€", "RSD": "RSD", "TRY": "₺",
                "UZS": "сум", "KZT": "₸", "GEL": "₾", "AMD": "֏", "AZN": "₼",
                "KGS": "сом", "UAH": "₴", "BYN": "Br"}.get(self.value, "")


class Period(str, Enum):
    MONTH = "month"
    YEAR = "year"
    HOUR = "hour"
    DAY = "day"
    UNKNOWN = "unknown"

    @classmethod
    def parse(cls, value) -> "Period":  # noqa: ANN001
        if isinstance(value, cls):
            return value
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
        """Вилка целиком должна попасть в границы: «от 300 до 500» — это вакансии,
        которые платят не меньше 300 и не больше 500. Иначе статистика врёт:
        при фильтре «до 500» в максимуме всплывала бы вилка 450–700."""
        if self.is_empty:
            return minimum is None and maximum is None
        if (minimum is not None or maximum is not None)                 and self.currency is not Currency.RUB:
            # валюта без курса: сравнивать её числа с рублями нельзя
            return False
        # сравниваем месячные суммы: годовой оклад и почасовка иначе не сравнимы
        monthly = self.monthly
        low = monthly.min if monthly.min is not None else monthly.max
        high = monthly.max if monthly.max is not None else monthly.min
        if minimum is not None and (low is None or low < minimum):
            return False
        if maximum is not None and (high is None or high > maximum):
            return False
        return True

    def in_rub(self, rate: float) -> "Money":
        """Пересчёт вилки в рубли по курсу «сколько рублей за единицу»."""
        if self.currency is Currency.RUB or rate <= 0:
            return self
        return Money(
            min=round(self.min * rate) if self.min is not None else None,
            max=round(self.max * rate) if self.max is not None else None,
            currency=Currency.RUB,
            period=self.period,
        )

    @classmethod
    def none(cls) -> "Money":
        return cls()
