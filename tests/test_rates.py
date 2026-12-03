import httpx
import pytest

from job_analytics.domain.shared.money import Currency, Money
from job_analytics.infrastructure.rates import RatesService


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def test_cbr_nominal(monkeypatch):
    payload = {"Valute": {"UZS": {"Value": 69.08, "Nominal": 10000},
                          "USD": {"Value": 83.04, "Nominal": 1}}}
    monkeypatch.setattr(httpx, "get", lambda *a, **k: FakeResponse(payload))
    service = RatesService()
    assert service.rub_rate(Currency.UZS) == pytest.approx(0.006908)
    assert service.rub_rate(Currency.USD) == pytest.approx(83.04)
    assert service.rub_rate(Currency.RUB) == 1.0
    assert service.rub_rate(Currency.OTHER) is None


def test_fallback_inverts_rates(monkeypatch):
    def fake_get(url, *args, **kwargs):
        if "cbr" in url:
            raise httpx.ConnectError("нет сети")
        return FakeResponse({"rates": {"USD": 0.012, "UZS": 144.5}})

    monkeypatch.setattr(httpx, "get", fake_get)
    service = RatesService()
    assert service.rub_rate(Currency.USD) == pytest.approx(1 / 0.012)
    assert service.rub_rate(Currency.UZS) == pytest.approx(1 / 144.5)


def test_both_sources_down(monkeypatch):
    def boom(*args, **kwargs):
        raise httpx.ConnectError("нет сети")

    monkeypatch.setattr(httpx, "get", boom)
    service = RatesService()
    assert service.rub_rate(Currency.USD) is None


def test_cache_is_used(monkeypatch):
    calls = {"n": 0}

    def fake_get(*args, **kwargs):
        calls["n"] += 1
        return FakeResponse({"Valute": {"USD": {"Value": 83.0, "Nominal": 1}}})

    monkeypatch.setattr(httpx, "get", fake_get)
    service = RatesService()
    service.rub_rate(Currency.USD)
    service.rub_rate(Currency.USD)
    assert calls["n"] == 1


def test_converted_money_is_rub():
    money = Money(18_000_000, 20_000_000, Currency.UZS).in_rub(0.0069)
    assert money.currency is Currency.RUB
    assert money.min == 124_200
