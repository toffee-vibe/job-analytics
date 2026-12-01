import unittest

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

    def test_daily_is_converted(self):
        daily = Money(5_000, None, Currency.RUB, Period.DAY).monthly
        self.assertEqual(daily.min, 5_000 * 21)

    def test_unknown_period_is_not_converted(self):
        unknown = Money(1_000, 2_000, Currency.RUB, Period.UNKNOWN)
        self.assertEqual(unknown.monthly, unknown)
        self.assertTrue(unknown.is_monthly)

    def test_zero_boundary_survives_conversion(self):
        money = Money(0, 1_000, Currency.RUB, Period.HOUR).monthly
        self.assertEqual(money.min, 0)
        self.assertEqual(money.max, 160_000)

    def test_strings_and_negatives_are_dropped(self):
        self.assertIsNone(Money("100000", 5).min)
        self.assertIsNone(Money(-5_000, 1_000).min)
        self.assertEqual(Money(-5_000, 1_000).max, 1_000)

    def test_fits_is_intersection(self):
        money = Money(100_000, 200_000)
        self.assertTrue(money.fits(None, None))
        self.assertTrue(money.fits(100_000, 200_000))
        self.assertFalse(money.fits(250_000, None))
        self.assertFalse(money.fits(None, 90_000))
        self.assertFalse(Money.none().fits(100_000, None))
        # вилка дотягивается до порога — считается проходящей
        self.assertTrue(Money(60_000, 300_000).fits(200_000, None))

    def test_currency_parse_fallback(self):
        self.assertIs(Currency.parse("rub"), Currency.RUB)
        self.assertIs(Currency.parse(""), Currency.RUB)
        self.assertIs(Currency.parse("UZS"), Currency.OTHER)
        self.assertIs(Currency.parse("что-то"), Currency.OTHER)

    def test_period_parse(self):
        self.assertIs(Period.parse("hour"), Period.HOUR)
        self.assertIs(Period.parse(None), Period.MONTH)
        self.assertIs(Period.parse("hourly"), Period.UNKNOWN)
