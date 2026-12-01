import unittest

from job_analytics.domain.errors import DomainError
from job_analytics.domain.vacancies.collection import (
    Collection, CollectionStatus, InvalidTransition, Region,
)


class CollectionTest(unittest.TestCase):
    def test_requires_query(self):
        with self.assertRaises(DomainError):
            Collection(query="  ", sources=("hh",))

    def test_lifecycle(self):
        collection = Collection(query="python", sources=("hh",))
        collection.start()
        self.assertIs(collection.status, CollectionStatus.RUNNING)
        collection.report("hh.ru: поиск")
        self.assertIn("hh.ru", collection.progress)
        collection.finish()
        self.assertIs(collection.status, CollectionStatus.DONE)
        self.assertIsNotNone(collection.finished_at)

    def test_cannot_start_twice(self):
        collection = Collection(query="python", sources=("hh",))
        collection.start()
        with self.assertRaises(InvalidTransition):
            collection.start()

    def test_regions_shape(self):
        collection = Collection(
            query="python",
            sources=("hh",),
            regions=(Region("RU", "Москва", "1"), Region("RU", "Россия")),
        )
        self.assertEqual(collection.areas, ["1"])
        self.assertEqual(collection.countries, {"RU"})
        self.assertEqual(collection.title, "python · Москва, Россия")
