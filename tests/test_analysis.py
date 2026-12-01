import unittest

from job_analytics.domain.shared.money import Currency, Money, Period
from job_analytics.domain.vacancies.analysis import Analysis, SalarySummary
from job_analytics.domain.vacancies.vacancy import Company, Skills, Vacancy


def vacancy(amount, currency=Currency.RUB, company="Acme", skills=("Python",), period=Period.MONTH):
    return Vacancy(
        source="tests", url=f"https://x/{amount}/{company}/{skills}/{period}", title="t",
        company=Company(company),
        salary=Money(amount, None, currency, period),
        skills=Skills.parse(list(skills)),
    )


class SalarySummaryTest(unittest.TestCase):
    def test_quantiles(self):
        summary = SalarySummary.from_values([100, 200, 300, 400, 500])
        self.assertEqual(summary.minimum, 100)
        self.assertEqual(summary.maximum, 500)
        self.assertEqual(summary.median, 300)
        self.assertEqual(summary.mean, 300)
        self.assertEqual(summary.p25, 200)
        self.assertEqual(summary.p75, 400)

    def test_rounding_is_not_bankers(self):
        self.assertEqual(SalarySummary.from_values([1, 2]).median, 2)
        self.assertEqual(SalarySummary.from_values([2, 3]).median, 3)

    def test_non_uniform_step(self):
        summary = SalarySummary.from_values([1, 2, 10, 11])
        self.assertEqual(summary.median, 6)

    def test_empty(self):
        self.assertIsNone(SalarySummary.from_values([]).median)


class AnalysisTest(unittest.TestCase):
    def test_skips_foreign_currency_and_tiny_amounts(self):
        rows = [
            vacancy(100_000),
            vacancy(200_000),
            vacancy(500_000, currency=Currency.USD),
            vacancy(1_000),
        ]
        analysis = Analysis.build(rows)
        self.assertEqual(analysis.salary.count, 2)
        self.assertEqual(analysis.salary.median, 150_000)

    def test_hourly_is_converted_to_month(self):
        rows = [vacancy(2_000, period=Period.HOUR), vacancy(100_000)]
        analysis = Analysis.build(rows)
        self.assertEqual(analysis.salary.count, 2)
        self.assertEqual(analysis.salary.maximum, 320_000)

    def test_counts_skills_and_companies(self):
        rows = [vacancy(100_000, company="Сбер"), vacancy(100_000, company="Сбер", skills=("SQL",))]
        analysis = Analysis.build(rows)
        self.assertEqual(analysis.companies[0].name, "Сбер")
        self.assertEqual(analysis.companies[0].count, 2)
        self.assertEqual({s.name for s in analysis.skills}, {"Python", "SQL"})

    def test_empty_selection(self):
        analysis = Analysis.build([])
        self.assertEqual(analysis.vacancies, ())
        self.assertIsNone(analysis.salary.median)
