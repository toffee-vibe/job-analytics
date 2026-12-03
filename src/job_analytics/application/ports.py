"""Порты приложения: что сценариям нужно от внешнего мира."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable, Protocol

from ..domain.vacancies.collection import Collection
from ..domain.vacancies.vacancy import Vacancy


@dataclass(frozen=True, slots=True)
class SearchCriteria:
    """Что просим у площадки. Регион площадки — её дело, домен тут не участвует."""

    query: str
    salary_from: int | None = None
    only_with_salary: bool = False
    areas: tuple[str, ...] = ()
    region_name: str | None = None
    channels: tuple[str, ...] = ()      # свои Telegram-каналы
    template: dict | None = None        # шаблон разбора поста


class RateProvider(Protocol):
    def rub_rate(self, currency) -> float | None: ...  # noqa: ANN001


class SettingsRepository(Protocol):
    def get(self, key: str) -> str | None: ...
    def set(self, key: str, value: str) -> None: ...


class CollectionRepository(Protocol):
    def add(self, collection: Collection) -> Collection: ...
    def has_running(self) -> bool: ...
    def save(self, collection: Collection) -> None: ...
    def get(self, collection_id: int) -> Collection | None: ...
    def all(self) -> list[Collection]: ...
    def delete(self, collection_id: int) -> bool: ...
    def count_vacancies(self, collection_id: int) -> int: ...
    def counts(self) -> dict[int, int]: ...


class VacancyRepository(Protocol):
    def save_many(self, collection_id: int, vacancies: Iterable[Vacancy]) -> int: ...
    def by_collection(self, collection_id: int) -> list[Vacancy]: ...
    def search(self, terms: tuple[str, ...], fields: tuple[str, ...],
               limit: int = 50000, offset: int = 0, skills: tuple[str, ...] = (),
               excluded_skills: tuple[str, ...] = (),
               companies: tuple[str, ...] = (),
               excluded_companies: tuple[str, ...] = ()) -> list[Vacancy]: ...
    def facets(self, limit: int = 300) -> dict: ...
    def pending_details(self, limit: int = 200) -> list[tuple[int, str, str]]: ...
    def save_details(self, vacancy_id: int, description: str, skills: list[str],
                     published_at: str | None, email: str | None) -> None: ...


class JobSource(Protocol):
    key: str
    name: str
    country: str

    def search(self, criteria: SearchCriteria,
               progress: Callable[[int, str], None]) -> list[dict]: ...


class TaskRunner(Protocol):
    def submit(self, job: Callable[[], None]) -> None: ...
