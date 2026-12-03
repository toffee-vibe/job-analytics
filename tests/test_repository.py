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


def test_duplicates_merged_in_analysis_but_kept_in_links(collections, vacancies, rates):
    collection = collections.add(Collection(query="python", sources=("hh",)))
    vacancies.save_many(collection.id, [
        Vacancy(source="hh.ru", url="https://hh.ru/vacancy/10", title="Python",
                company=Company("Сбер"), skills=Skills.parse(["Python"])),
        Vacancy(source="zarplata.ru", url="https://zarplata.ru/vacancy/10", title="Python",
                company=Company("сбер"), skills=Skills.parse(["Docker"])),
    ])
    analysis = CollectionAnalysisHandler(collections, vacancies, rates)(
        CollectionAnalysisQuery(collection.id, AnalysisFilters()))
    assert analysis.count == 1 and analysis.duplicates == 1
    assert {s["name"] for s in analysis.skills} == {"Python", "Docker"}

    links = CollectionLinksHandler(collections, vacancies, rates)(
        CollectionLinksQuery(collection.id, AnalysisFilters()))
    assert len(links) == 2


def test_search_is_case_insensitive_for_cyrillic(collections, vacancies, sample):
    vacancies.save_many(sample.id, [
        Vacancy(source="hh.ru", url="https://hh/1", title="АНАЛИТИК данных"),
        Vacancy(source="hh.ru", url="https://hh/2", title="Python-разработчик"),
    ])
    assert [v.title for v in vacancies.search(("аналитик",), ("title",))] == ["АНАЛИТИК данных"]
    assert [v.title for v in vacancies.search(("АНАЛИТИК",), ("title",))] == ["АНАЛИТИК данных"]


def test_search_empty_terms_returns_nothing(collections, vacancies, sample):
    vacancies.save_many(sample.id, [
        Vacancy(source="hh.ru", url="https://hh/3", title="Python")])
    assert vacancies.search((), ("title",)) == []


def test_search_escapes_like_wildcards(collections, vacancies, sample):
    vacancies.save_many(sample.id, [
        Vacancy(source="hh.ru", url="https://hh/4", title="Python 100% удалёнка"),
        Vacancy(source="hh.ru", url="https://hh/5", title="Python-разработчик"),
    ])
    assert len(vacancies.search(("%",), ("title",))) == 1


def test_broken_skills_json_does_not_break_search(engine, collections, vacancies, sample):
    vacancies.save_many(sample.id, [
        Vacancy(source="hh.ru", url="https://hh/6", title="Python")])
    with engine.begin() as conn:
        conn.exec_driver_sql("UPDATE vacancies SET skills='не json'")
    rows = vacancies.search(("python",), ("title",))
    assert len(rows) == 1 and rows[0].skills.as_list() == []


def test_fail_stale_marks_running(collections, sample):
    running = collections.add(Collection(query="go", sources=("hh",)))
    running.start()
    collections.save(running)
    failed = collections.add(Collection(query="java", sources=("hh",)))
    failed.start()
    failed.fail("уже упал")
    collections.save(failed)

    assert collections.fail_stale("перезапуск") == 1
    assert collections.get(running.id).status.value == "failed"
    assert collections.get(failed.id).error == "уже упал"



def test_pending_details_gives_up_after_three_attempts(collections, vacancies, sample):
    rows = [Vacancy(source="hh.ru", url=f"https://hh/{i}", title=f"Python {i}")
            for i in range(5)]
    vacancies.save_many(sample.id, rows)
    first_ids = [row_id for row_id, _url, _title in vacancies.pending_details(2)]
    for row_id in first_ids:
        for _ in range(3):
            vacancies.mark_attempt(row_id, "пустой разбор")
    remaining = [row_id for row_id, _url, _title in vacancies.pending_details(10)]
    assert set(first_ids).isdisjoint(remaining)

