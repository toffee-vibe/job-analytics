import unittest

from job_analytics.presentation.web.server import BadRequest, parse_filters


class ParseFiltersTest(unittest.TestCase):
    def test_numbers_and_flags(self):
        filters = parse_filters({
            "salary_from": ["100000"], "salary_to": ["200000"],
            "only_with_salary": ["1"], "q": [" python "],
            "skill": ["Python", " ", "SQL"], "company": ["Сбер"],
        })
        self.assertEqual(filters.salary_from, 100_000)
        self.assertEqual(filters.salary_to, 200_000)
        self.assertTrue(filters.only_with_salary)
        self.assertEqual(filters.query, "python")
        self.assertEqual(filters.skills, ("Python", "SQL"))
        self.assertEqual(filters.companies, ("Сбер",))

    def test_bad_number(self):
        with self.assertRaises(BadRequest):
            parse_filters({"salary_from": ["abc"]})
        with self.assertRaises(BadRequest):
            parse_filters({"salary_from": ["-5"]})

    def test_too_many_values(self):
        with self.assertRaises(BadRequest):
            parse_filters({"skill": [f"s{i}" for i in range(50)]})

    def test_inverted_bounds_raise_domain_error(self):
        from job_analytics.domain.errors import DomainError
        with self.assertRaises(DomainError):
            parse_filters({"salary_from": ["300000"], "salary_to": ["100000"]})
