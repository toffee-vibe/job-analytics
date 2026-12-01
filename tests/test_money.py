import unittest
from datetime import datetime, timedelta, timezone

from job_analytics.domain.shared.money import Currency, Money, Period


class MoneyTest(unittest.TestCase):
    def test_midpoint_and_empty(self):
        self.assertEqual(Money(100_000, 200_000).midpoint, 150_000)
        self.assertEqual(Money(min=100_000).midpoint, 100_000)
        self.assertIsNone(Money.none().midpoint)

    def test_swaps_broken_range(self):
        money = Money(300_000, 100_000)
        self.assertEqual((money.min, money.max), (100_000, 300_000))

    def test_hourly_is_not_monthly(self):
        hourly = Money(1_000, 2_000, Currency.RUB, Period.HOUR)
        self.assertFalse(hourly.is_monthly)
        monthly = hourly.monthly
        self.assertEqual((monthly.min, monthly.max), (160_000, 320_000))
        self.assertTrue(monthly.is_monthly)

    def test_fits(self):
        money = Money(100_000, 200_000)
        self.assertTrue(money.fits(None, None))
        self.assertTrue(money.fits(100_000, 200_000))
        self.assertFalse(money.fits(250_000, None))
        self.assertFalse(money.fits(None, 90_000))
        self.assertFalse(Money.none().fits(100_000, None))

    def test_currency_parse_fallback(self):
        self.assertIs(Currency.parse("rub"), Currency.RUB)
        self.assertIs(Currency.parse(""), Currency.RUB)
        # сум, тенге и прочее не должны притворяться рублями
        self.assertIs(Currency.parse("UZS"), Currency.OTHER)
        self.assertIs(Currency.parse("что-то"), Currency.OTHER)
