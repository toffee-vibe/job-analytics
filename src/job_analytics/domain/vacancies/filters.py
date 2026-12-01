"""Фильтры анализа — тоже доменные объекты: они решают, что попадает в расчёт."""
from __future__ import annotations

from dataclasses import dataclass, field

from .vacancy import Vacancy


@dataclass(frozen=True, slots=True)
class AnalysisFilters:
    salary_from: int | None = None
    salary_to: int | None = None
    only_with_salary: bool = False
    only_with_email: bool = False
    query: str = ""
    skills: tuple[str, ...] = ()
    excluded_skills: tuple[str, ...] = ()
    companies: tuple[str, ...] = ()
    excluded_companies: tuple[str, ...] = ()

    def matches(self, vacancy: Vacancy) -> bool:
        if self.only_with_salary and vacancy.salary.is_empty:
            return False
        if self.only_with_email and not vacancy.email:
            return False
        if not vacancy.salary.fits(self.salary_from, self.salary_to):
            return False
        if self.query:
            haystack = " ".join([vacancy.title, vacancy.company.name,
                                 " ".join(vacancy.skills.as_list())]).lower()
            if self.query.lower() not in haystack:
                return False
        if self.skills and not any(vacancy.has_skill(s) for s in self.skills):
            return False
        if any(vacancy.has_skill(s) for s in self.excluded_skills):
            return False
        if self.companies and not any(vacancy.has_company(c) for c in self.companies):
            return False
        if any(vacancy.has_company(c) for c in self.excluded_companies):
            return False
        return True
