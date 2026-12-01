import tempfile
import unittest
from pathlib import Path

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
from job_analytics.infrastructure.persistence.sqlite.repository import (
    SqliteCollectionRepository,
    SqliteDatabase,
    SqliteVacancyRepository,
)


class RepositoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = SqliteDatabase(str(Path(self.tmp.name) / "test.db"))
        self.collections = SqliteCollectionRepository(self.db)
        self.vacancies = SqliteVacancyRepository(self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def _collection(self):
        return self.collections.add(Collection(
            query="python", sources=("hh",),
            regions=(Region("RU", "Москва", "1"),), salary_from=100_000,
        ))

    def test_round_trip(self):
        collection = self._collection()
        self.assertIsNotNone(collection.id)
        loaded = self.collections.get(collection.id)
        self.assertEqual(loaded.query, "python")
        self.assertEqual(loaded.areas, ["1"])
        self.assertEqual(loaded.salary_from, 100_000)

    def test_vacancies_dedupe_and_count(self):
        collection = self._collection()
        row = Vacancy(source="hh.ru", url="https://hh.ru/vacancy/1", title="Python",
                      salary=Money(100_000, 200_000), skills=Skills.parse(["Python"]))
        self.assertEqual(self.vacancies.save_many(collection.id, [row, row]), 1)
        self.assertEqual(self.collections.count_vacancies(collection.id), 1)
        loaded = self.vacancies.by_collection(collection.id)[0]
        self.assertEqual(loaded.salary.midpoint, 150_000)

    def test_delete_is_cascading(self):
        collection = self._collection()
        self.vacancies.save_many(collection.id, [
            Vacancy(source="hh.ru", url="https://hh.ru/vacancy/2", title="Python")])
        self.collections.delete(collection.id)
        self.assertIsNone(self.collections.get(collection.id))
        self.assertEqual(self.vacancies.by_collection(collection.id), [])

    def test_queries(self):
        collection = self._collection()
        self.vacancies.save_many(collection.id, [
            Vacancy(source="hh.ru", url="https://hh.ru/vacancy/3", title="Python",
                    salary=Money(200_000, 300_000), skills=Skills.parse(["Python", "C++"])),
            Vacancy(source="hh.ru", url="https://hh.ru/vacancy/4", title="Python",
                    salary=Money(100_000, 150_000), skills=Skills.parse(["Python"])),
        ])
        listing = ListCollectionsHandler(self.collections)(ListCollections())
        self.assertEqual(len(listing), 1)
        self.assertEqual(listing[0].found, 2)

        analysis = CollectionAnalysisHandler(self.collections, self.vacancies)(
            CollectionAnalysisQuery(collection.id, AnalysisFilters(excluded_skills=("C++",))))
        self.assertEqual(analysis.count, 1)
        self.assertEqual(analysis.salary["median"], 125_000)

        links = CollectionLinksHandler(self.collections, self.vacancies)(
            CollectionLinksQuery(collection.id, AnalysisFilters(skills=("C++",))))
        self.assertEqual(len(links), 1)
        self.assertIn("hh.ru", links[0].url)

    def test_duplicates_merged_in_analysis_but_kept_in_links(self):
        collection = self._collection()
        self.vacancies.save_many(collection.id, [
            Vacancy(source="hh.ru", url="https://hh.ru/vacancy/10", title="Python",
                    company=Company("Сбер"), skills=Skills.parse(["Python"])),
            Vacancy(source="zarplata.ru", url="https://zarplata.ru/vacancy/10", title="Python",
                    company=Company("сбер"), skills=Skills.parse(["Docker"])),
        ])
        analysis = CollectionAnalysisHandler(self.collections, self.vacancies)(
            CollectionAnalysisQuery(collection.id, AnalysisFilters()))
        self.assertEqual(analysis.count, 1)
        self.assertEqual(analysis.duplicates, 1)
        self.assertEqual({s["name"] for s in analysis.skills}, {"Python", "Docker"})

        links = CollectionLinksHandler(self.collections, self.vacancies)(
            CollectionLinksQuery(collection.id, AnalysisFilters()))
        self.assertEqual(len(links), 2)  # ссылки не склеиваем
