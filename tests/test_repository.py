import pytest

from job_analytics.application.queries import (
    CollectionAnalysisHandler,
    CollectionAnalysisQuery,
    CollectionLinksHandler,
    CollectionLinksQuery,
    ListCollections,
    ListCollectionsHandler,
)
from job_analytics.domain.shared.money import Money
from job_analytics.domain.vacancies.collection import Collection, Region
from job_analytics.domain.vacancies.filters import AnalysisFilters
from job_analytics.domain.vacancies.vacancy import Company, Skills, Vacancy


@pytest.fixture
def sample(collections):
    return collections.add(Collection(
        query="python", sources=("hh",),
        regions=(Region("RU", "Москва", "1"),), salary_from=100_000,
    ))


def test_collection_round_trip(collections, sample):
    loaded = collections.get(sample.id)
    assert loaded.query == "python"
    assert loaded.areas == ["1"]
    assert loaded.salary_from == 100_000


def test_vacancies_dedupe_and_read(collections, vacancies, sample):
    row = Vacancy(source="hh.ru", url="https://hh.ru/vacancy/1", title="Python",
                  salary=Money(100_000, 200_000), skills=Skills.parse(["Python"]))
    assert vacancies.save_many(sample.id, [row, row]) == 1
    assert collections.count_vacancies(sample.id) == 1
    assert vacancies.by_collection(sample.id)[0].salary.midpoint == 150_000


def test_delete_is_cascading(collections, vacancies, sample):
    vacancies.save_many(sample.id, [
        Vacancy(source="hh.ru", url="https://hh.ru/vacancy/2", title="Python")])
    assert collections.delete(sample.id)
    assert collections.get(sample.id) is None
    assert vacancies.by_collection(sample.id) == []
    assert not collections.delete(999_999)


def test_queries(collections, vacancies, sample, rates):
    vacancies.save_many(sample.id, [
        Vacancy(source="hh.ru", url="https://hh.ru/vacancy/3", title="Python",
                salary=Money(200_000, 300_000), skills=Skills.parse(["Python", "C++"])),
        Vacancy(source="hh.ru", url="https://hh.ru/vacancy/4", title="Python",
                salary=Money(100_000, 150_000), skills=Skills.parse(["Python"])),
    ])
    listing = ListCollectionsHandler(collections)(ListCollections())
    assert len(listing) == 1 and listing[0].found == 2

    analysis = CollectionAnalysisHandler(collections, vacancies, rates)(
        CollectionAnalysisQuery(sample.id, AnalysisFilters(excluded_skills=("C++",))))
    assert analysis.count == 1
    assert analysis.salary["median"] == 125_000

    links = CollectionLinksHandler(collections, vacancies, rates)(
        CollectionLinksQuery(sample.id, AnalysisFilters(skills=("C++",))))
    assert len(links) == 1 and "hh.ru" in links[0].url


def test_duplicates_merged_in_analysis_but_kept_in_links(collections, vacancies, sample, rates):
    vacancies.save_many(sample.id, [
        Vacancy(source="hh.ru", url="https://hh.ru/vacancy/10", title="Python",
                company=Company("Сбер"), skills=Skills.parse(["Python"])),
        Vacancy(source="zarplata.ru", url="https://zarplata.ru/vacancy/10", title="Python",
                company=Company("сбер"), skills=Skills.parse(["Docker"])),
    ])
    analysis = CollectionAnalysisHandler(collections, vacancies, rates)(
        CollectionAnalysisQuery(sample.id, AnalysisFilters()))
    assert analysis.count == 1 and analysis.duplicates == 1
    assert {s["name"] for s in analysis.skills} == {"Python", "Docker"}

    links = CollectionLinksHandler(collections, vacancies, rates)(
        CollectionLinksQuery(sample.id, AnalysisFilters()))
    assert len(links) == 2
