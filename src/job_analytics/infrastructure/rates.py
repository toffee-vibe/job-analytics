"""Курсы валют: сколько рублей стоит единица валюты.

Основной источник — ЦБ РФ (daily_json), резервный — open.er-api.com.
Курс кешируется на 12 часов: чаще он и не меняется.
"""
from __future__ import annotations

import threading
import time

import httpx
import structlog

from ..domain.shared.money import Currency

log = structlog.get_logger("job_analytics.rates")

CBR_URL = "https://www.cbr-xml-daily.ru/daily_json.js"
ER_API_URL = "https://open.er-api.com/v6/latest/RUB"
TTL_SECONDS = 12 * 3600


class RatesService:
    def __init__(self, ttl: int = TTL_SECONDS) -> None:
        self._ttl = ttl
        self._rates: dict[str, float] = {}
        self._loaded_at = 0.0
        self._lock = threading.Lock()

    def rub_rate(self, currency: Currency) -> float | None:
        if currency is Currency.RUB:
            return 1.0
        if currency is Currency.OTHER:
            return None
        return self._rates_snapshot().get(currency.value.upper())

    def _rates_snapshot(self) -> dict[str, float]:
        with self._lock:
            if not self._rates or time.time() - self._loaded_at > self._ttl:
                fresh = self._fetch_cbr() or self._fetch_er_api()
                if fresh:
                    self._rates = fresh
                    self._loaded_at = time.time()
                elif not self._rates:
                    log.warning("rates_unavailable")
            return dict(self._rates)

    @staticmethod
    def _fetch_cbr() -> dict[str, float]:
        try:
            response = httpx.get(CBR_URL, timeout=20)
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:  # noqa: BLE001
            log.warning("cbr_failed", error=str(exc)[:100])
            return {}
        rates: dict[str, float] = {"RUB": 1.0}
        for code, item in (payload.get("Valute") or {}).items():
            try:
                nominal = float(item.get("Nominal") or 1)
                value = float(item["Value"])
            except (TypeError, ValueError, KeyError):
                continue
            if nominal:
                rates[code.upper()] = value / nominal
        return rates

    @staticmethod
    def _fetch_er_api() -> dict[str, float]:
        try:
            response = httpx.get(ER_API_URL, timeout=20)
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:  # noqa: BLE001
            log.warning("er_api_failed", error=str(exc)[:100])
            return {}
        rates: dict[str, float] = {"RUB": 1.0}
        # API отдаёт «сколько единиц валюты за 1 рубль» — переворачиваем
        for code, per_rub in (payload.get("rates") or {}).items():
            try:
                value = float(per_rub)
            except (TypeError, ValueError):
                continue
            if value:
                rates[code.upper()] = 1.0 / value
        return rates
