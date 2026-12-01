import unittest
from datetime import datetime, timedelta, timezone

from job_analytics.domain.shared.money import Currency, Money
from job_analytics.domain.vacancies.vacancy import Company, Skills, Vacancy

RAW = {
    "source": "hh.ru",
    "url": "https://hh.ru/vacancy/1",
    "title": "Python-разработчик",
    "company": "  Сбер.  IT ",
    "salary_min": 100_000,
    "salary_max": 200_000,
    "currency": "RUB",
    "skills": ["Python", "SQL", "py"],
    "published_at": "2026-11-01T10:00:00",
}


class VacancyTest(unittest.TestCase):
    def test_from_raw(self):
        vacancy = Vacancy.from_raw(RAW)
        self.assertIsNotNone(vacancy)
        self.assertEqual(vacancy.company.name, "Сбер. IT")
        self.assertIn("Python", vacancy.skills.as_list())
        self.assertTrue(vacancy.has_skill("pyth"))
        self.assertTrue(vacancy.has_company("сбер"))

    def test_from_raw_rejects_garbage(self):
        self.assertIsNone(Vacancy.from_raw({"source": "x"}))
        self.assertIsNone(Vacancy.from_raw({**RAW, "title": "  "}))

    def test_freshness(self):
        vacancy = Vacancy.from_raw(RAW)
        now = datetime(2026, 11, 15, tzinfo=timezone.utc)
        self.assertTrue(vacancy.is_fresh(now, timedelta(days=120)))
        self.assertFalse(vacancy.is_fresh(now, timedelta(days=1)))

    def test_missing_date_is_fresh(self):
        vacancy = Vacancy(source="x", url="https://x/1", title="t")
        self.assertTrue(vacancy.is_fresh_default)


class SkillsTest(unittest.TestCase):
    def test_deduplicates_case_insensitively(self):
        skills = Skills.parse(["Python", "python", "PYTHON"])
        self.assertEqual(len(skills), 1)
        self.assertEqual(skills.as_list(), ["Python"])
