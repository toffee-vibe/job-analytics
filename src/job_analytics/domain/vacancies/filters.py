"""Фильтры анализа — тоже доменные объекты: они решают, что попадает в расчёт."""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..errors import DomainError
from .vacancy import Vacancy


def _clean(values: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(v.strip() for v in values if isinstance(v, str) and v.strip())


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

    def __post_init__(self) -> None:
        for name in ("skills", "excluded_skills", "companies", "excluded_companies"):
            object.__setattr__(self, name, _clean(getattr(self, name)))
        if self.salary_from is not None and self.salary_to is not None \
                and self.salary_from > self.salary_to:
            raise DomainError("зарплата «от» больше, чем «до»")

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
            # по границам слов: «java» не должно находить «javascript»
            pattern = rf"(?<![\w+#]){re.escape(self.query.lower())}(?![\w+#])"
            if not re.search(pattern, haystack, re.IGNORECASE):
                return False
        # несколько навыков в «только с» — это «и»: вакансия должна содержать все
        if self.skills and not all(vacancy.has_skill(s) for s in self.skills):
            return False
        if any(vacancy.has_skill(s) for s in self.excluded_skills):
            return False
        if self.companies and not any(vacancy.has_company(c) for c in self.companies):
            return False
        if any(vacancy.has_company(c) for c in self.excluded_companies):
            return False
        return True
