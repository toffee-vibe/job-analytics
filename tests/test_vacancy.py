import unittest
from datetime import datetime, timedelta, timezone

from job_analytics.domain.shared.money import Currency, Period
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
        self.assertTrue(vacancy.has_skill("pyth") is False)  # целиком, не подстрокой
        self.assertTrue(vacancy.has_skill("python"))
        self.assertTrue(vacancy.has_company("сбер"))

    def test_from_raw_rejects_garbage(self):
        self.assertIsNone(Vacancy.from_raw({"source": "x"}))
        self.assertIsNone(Vacancy.from_raw({**RAW, "title": "  "}))

    def test_unknown_period_does_not_kill_vacancy(self):
        vacancy = Vacancy.from_raw({**RAW, "period": "hourly"})
        self.assertIsNotNone(vacancy)
        self.assertIs(vacancy.salary.period, Period.UNKNOWN)

    def test_string_salary_becomes_empty(self):
        vacancy = Vacancy.from_raw({**RAW, "salary_min": "100 000", "salary_max": None})
        self.assertIsNotNone(vacancy)
        self.assertIsNone(vacancy.salary.min)

    def test_freshness(self):
        vacancy = Vacancy.from_raw(RAW)
        now = datetime(2026, 11, 15, tzinfo=timezone.utc)
        self.assertTrue(vacancy.is_fresh(now, timedelta(days=120)))
        self.assertFalse(vacancy.is_fresh(now, timedelta(days=1)))

    def test_timezone_is_kept(self):
        vacancy = Vacancy.from_raw({**RAW, "published_at": "2026-11-01T23:30:00+03:00"})
        self.assertEqual(vacancy.published_at.utcoffset(), timedelta(hours=3))
        zulu = Vacancy.from_raw({**RAW, "published_at": "2026-11-01T23:30:00Z"})
        self.assertEqual(zulu.published_at.utcoffset(), timedelta(0))
        date_only = Vacancy.from_raw({**RAW, "published_at": "2026-11-01"})
        self.assertEqual(date_only.published_at.utcoffset(), timedelta(0))

    def test_missing_date_is_fresh(self):
        vacancy = Vacancy(source="x", url="https://x/1", title="t")
        self.assertTrue(vacancy.is_fresh_default)


class SkillsTest(unittest.TestCase):
    def test_deduplicates_case_insensitively(self):
        skills = Skills.parse(["Python", "python", "PYTHON"])
        self.assertEqual(len(skills), 1)
        self.assertEqual(skills.as_list(), ["Python"])

    def test_keeps_short_names_and_drops_junk(self):
        skills = Skills.parse(["C", "R", "Go", None, "  ", "x" * 61])
        self.assertEqual(skills.as_list(), ["C", "R", "Go"])

    def test_word_boundaries(self):
        skills = Skills.parse(["JavaScript", "C++", "Rust"])
        self.assertTrue(skills.contains("JavaScript"))
        self.assertFalse(skills.contains("Java"))
        self.assertTrue(skills.contains("C++"))
