import unittest
from datetime import datetime, timedelta, timezone

from job_analytics.application.collect import CollectVacancies
from job_analytics.domain.vacancies.collection import Collection


class FakeCollections:
    def __init__(self, vacancies=None):
        self.items = {}
        self._next = 1
        self.vacancies = vacancies if vacancies is not None else []

    def add(self, collection):
        collection.id = self._next
        self._next += 1
        self.items[collection.id] = collection
        return collection

    def save(self, collection):
        self.items[collection.id] = collection

    def get(self, collection_id):
        return self.items.get(collection_id)

    def all(self):
        return list(self.items.values())

    def delete(self, collection_id):
        return bool(self.items.pop(collection_id, None))

    def count_vacancies(self, collection_id):
        return sum(1 for v in self.vacancies if v["collection_id"] == collection_id)


class FakeVacancies:
    def __init__(self):
        self.rows = []

    def save_many(self, collection_id, vacancies):
        fresh = [v for v in vacancies if not any(r["vacancy"].url == v.url for r in self.rows)]
        self.rows.extend({"collection_id": collection_id, "vacancy": v} for v in fresh)
        return len(fresh)

    def by_collection(self, collection_id):
        return [r["vacancy"] for r in self.rows if r["collection_id"] == collection_id]


class FakeSource:
    def __init__(self, key, name, rows=None, error=None):
        self.key, self.name, self.country = key, name, "RU"
        self._rows, self._error = rows or [], error
        self.calls = 0

    def search(self, criteria, progress):
        self.calls += 1
        progress(len(self._rows), "тест")
        if self._error:
            raise RuntimeError(self._error)
        return self._rows


def raw(url, title="Python-разработчик"):
    return {
        "source": "test", "url": url, "title": title,
        "company": "Acme", "salary_min": 100_000, "salary_max": 200_000,
        "currency": "RUB", "skills": ["Python"],
        "published_at": datetime.now(timezone.utc).isoformat(),
    }


class CollectVacanciesTest(unittest.TestCase):
    def setUp(self):
        self.vacancies = FakeVacancies()
        self.collections = FakeCollections(self.vacancies.rows)

    def _run(self, sources, keys):
        collection = self.collections.add(Collection(query="python", sources=tuple(keys)))
        CollectVacancies(self.collections, self.vacancies, sources)(collection.id)
        return self.collections.get(collection.id)

    def test_saves_and_finishes(self):
        source = FakeSource("hh", "hh.ru", [raw("https://x/1"), raw("https://x/2")])
        collection = self._run({"hh": source}, ["hh"])
        self.assertEqual(collection.status.value, "done")
        self.assertEqual(len(self.vacancies.by_collection(collection.id)), 2)
        self.assertIsNone(collection.error)

    def test_broken_source_does_not_stop_others(self):
        broken = FakeSource("hh", "hh.ru", error="сеть легла")
        good = FakeSource("habr", "career.habr.com", [raw("https://x/3")])
        collection = self._run({"hh": broken, "habr": good}, ["hh", "habr"])
        self.assertEqual(collection.status.value, "done")
        self.assertIn("hh.ru", collection.error)
        self.assertEqual(len(self.vacancies.by_collection(collection.id)), 1)

    def test_unknown_source_is_an_error(self):
        collection = self._run({}, ["nope"])
        self.assertEqual(collection.status.value, "failed")
        self.assertIn("nope", collection.error)

    def test_old_vacancies_are_dropped(self):
        old = raw("https://x/old")
        old["published_at"] = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat()
        source = FakeSource("hh", "hh.ru", [old])
        collection = self._run({"hh": source}, ["hh"])
        self.assertEqual(len(self.vacancies.by_collection(collection.id)), 0)
