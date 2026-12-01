import unittest

from job_analytics.domain.shared.money import Currency, Money
from job_analytics.domain.vacancies.analysis import Analysis, SalarySummary
from job_analytics.domain.vacancies.vacancy import Company, Skills, Vacancy


def vacancy(amount, currency=Currency.RUB, company="Acme", skills=("Python",)):
    return Vacancy(
        source="tests", url=f"https://x/{amount}/{company}/{skills}", title="t",
        company=Company(company),
        salary=Money(amount, None, currency),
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

    def test_counts_skills_and_companies(self):
        rows = [vacancy(100_000, company="Сбер"), vacancy(100_000, company="Сбер", skills=("SQL",))]
        analysis = Analysis.build(rows)
        self.assertEqual(analysis.companies[0].name, "Сбер")
        self.assertEqual(analysis.companies[0].count, 2)
        self.assertEqual({s.name for s in analysis.skills}, {"Python", "SQL"})
