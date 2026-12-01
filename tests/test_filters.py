import unittest

from job_analytics.domain.errors import DomainError
from job_analytics.domain.shared.money import Money
from job_analytics.domain.vacancies.filters import AnalysisFilters
from job_analytics.domain.vacancies.vacancy import Company, Skills, Vacancy

SBER = Vacancy(source="t", url="https://x/1", title="Python", company=Company("Сбер. IT"),
               salary=Money(100_000, 200_000), skills=Skills.parse(["Python", "C++"]))
TECH = Vacancy(source="t", url="https://x/2", title="Python", company=Company("Тех-сбер"),
               salary=Money(300_000, 400_000), skills=Skills.parse(["JavaScript"]))


class FiltersTest(unittest.TestCase):
    def test_empty_matches_all(self):
        self.assertTrue(AnalysisFilters().matches(SBER))

    def test_company_substring(self):
        self.assertTrue(AnalysisFilters(companies=("Сбер",)).matches(SBER))
        self.assertTrue(AnalysisFilters(companies=("Сбер",)).matches(TECH))
        self.assertFalse(AnalysisFilters(excluded_companies=("Сбер",)).matches(SBER))

    def test_empty_strings_are_ignored(self):
        self.assertTrue(AnalysisFilters(companies=("", " ")).matches(SBER))
        self.assertTrue(AnalysisFilters(excluded_skills=("",)).matches(SBER))

    def test_skills_are_whole_names(self):
        self.assertTrue(AnalysisFilters(skills=("C++",)).matches(SBER))
        self.assertFalse(AnalysisFilters(skills=("C++",)).matches(TECH))
        self.assertFalse(AnalysisFilters(skills=("Java",)).matches(TECH))  # JavaScript != Java
        self.assertTrue(AnalysisFilters(skills=("JavaScript",)).matches(TECH))
        self.assertFalse(AnalysisFilters(excluded_skills=("Python",)).matches(SBER))

    def test_salary_bounds(self):
        self.assertTrue(AnalysisFilters(salary_from=90_000, salary_to=250_000).matches(SBER))
        self.assertFalse(AnalysisFilters(salary_to=90_000).matches(SBER))
        self.assertFalse(AnalysisFilters(salary_from=350_000).matches(SBER))

    def test_inverted_bounds_raise(self):
        with self.assertRaises(DomainError):
            AnalysisFilters(salary_from=300_000, salary_to=100_000)

    def test_only_with_salary(self):
        empty = Vacancy(source="t", url="https://x/3", title="t")
        self.assertFalse(AnalysisFilters(only_with_salary=True).matches(empty))
