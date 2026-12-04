from datetime import datetime, timedelta, timezone

from job_analytics.application.collect import CollectVacancies
from job_analytics.domain.vacancies.collection import Collection


class FakeCollections:
    def __init__(self, rows=None):
        self.items, self._next = {}, 1
        self.vacancies = rows if rows is not None else []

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
        known = {r["vacancy"].url for r in self.rows}
        fresh = [v for v in vacancies if v.url not in known]
        self.rows.extend({"collection_id": collection_id, "vacancy": v} for v in fresh)
        return len(fresh)

    def by_collection(self, collection_id):
        return [r["vacancy"] for r in self.rows if r["collection_id"] == collection_id]


class FakeSource:
    def __init__(self, key, name, rows=None, error=None):
        self.key, self.name, self.country = key, name, "RU"
        self._rows, self._error = rows or [], error

    def search(self, criteria, progress):
        progress(len(self._rows), "тест")
        if self._error:
            raise RuntimeError(self._error)
        return self._rows


def raw(url, title="Python-разработчик"):
    return {"source": "test", "url": url, "title": title, "company": "Acme",
            "salary_min": 100_000, "salary_max": 200_000, "currency": "RUB",
            "skills": ["Python"], "published_at": datetime.now(timezone.utc).isoformat()}


def run(sources, keys):
    vacancies = FakeVacancies()
    collections = FakeCollections(vacancies.rows)
    collection = collections.add(Collection(query="python", sources=tuple(keys)))
    CollectVacancies(collections, vacancies, sources)(collection.id)
    return collections.get(collection.id), vacancies


def test_saves_and_finishes():
    collection, vacancies = run({"hh": FakeSource("hh", "hh.ru", [raw("https://x/1"), raw("https://x/2")])}, ["hh"])
    assert collection.status.value == "done"
    assert len(vacancies.by_collection(collection.id)) == 2
    assert collection.error is None


def test_broken_source_does_not_stop_others():
    collection, vacancies = run({
        "hh": FakeSource("hh", "hh.ru", error="сеть легла"),
        "habr": FakeSource("habr", "career.habr.com", [raw("https://x/3")]),
    }, ["hh", "habr"])
    assert collection.status.value == "done"
    assert "hh.ru" in collection.error
    assert len(vacancies.by_collection(collection.id)) == 1


def test_unknown_source_is_an_error():
    collection, _ = run({}, ["nope"])
    assert collection.status.value == "failed"
    assert "nope" in collection.error


def test_old_vacancies_are_dropped():
    old = raw("https://x/old")
    old["published_at"] = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat()
    collection, vacancies = run({"hh": FakeSource("hh", "hh.ru", [old])}, ["hh"])
    assert vacancies.by_collection(collection.id) == []



def test_delete_cancels_running_collection():
    from job_analytics.application.cancellation import CancellationRegistry
    from job_analytics.application.commands import DeleteCollection, DeleteCollectionHandler

    registry = CancellationRegistry()
    collections = FakeCollections()
    collection = collections.add(Collection(query="python", sources=("hh",)))
    collection.start()
    collections.save(collection)

    handler = DeleteCollectionHandler(collections, registry)
    assert handler(DeleteCollection(collection.id)) is True
    assert registry.is_cancelled(collection.id)
    assert collections.get(collection.id) is None


def test_cancelled_job_writes_nothing():
    from job_analytics.application.cancellation import CancellationRegistry

    registry = CancellationRegistry()
    vacancies = FakeVacancies()
    collections = FakeCollections(vacancies.rows)
    collection = collections.add(Collection(query="python", sources=("hh",)))
    registry.cancel(collection.id)

    job = CollectVacancies(collections, vacancies,
                           {"hh": FakeSource("hh", "hh.ru", [raw("https://x/1")])},
                           cancellation=registry)
    job(collection.id)

    assert vacancies.rows == []
    assert collections.get(collection.id) is None
    assert not registry.is_cancelled(collection.id)  # флаг снят после подчистки

