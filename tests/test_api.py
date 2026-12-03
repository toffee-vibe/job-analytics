import pytest
from dishka import make_async_container
from dishka.integrations.fastapi import setup_dishka
from fastapi.testclient import TestClient

from job_analytics.infrastructure.di import ApplicationProvider, SettingsProvider, StorageProvider
from job_analytics.presentation.api.app import create_app


@pytest.fixture
def client(tmp_path):
    container = make_async_container(
        SettingsProvider(str(tmp_path / "api.db")), StorageProvider(), ApplicationProvider())
    app = create_app()
    setup_dishka(container, app)
    with TestClient(app) as test_client:
        yield test_client


def test_sources(client):
    response = client.get("/api/sources")
    assert response.status_code == 200
    names = {item["key"] for item in response.json()}
    assert {"hh", "zarplata", "habr"} <= names


def test_empty_collections(client):
    response = client.get("/api/collections")
    assert response.status_code == 200 and response.json() == []


def test_unknown_source_rejected(client):
    response = client.post("/api/collections", json={"query": "python", "sources": ["nope"]})
    assert response.status_code == 422


def test_empty_query_rejected(client):
    response = client.post("/api/collections", json={"query": "", "sources": ["hh"]})
    assert response.status_code == 422


def test_delete_unknown(client):
    assert client.delete("/api/collections/999").status_code == 404


def test_unknown_collection(client):
    assert client.get("/api/collections/999").status_code == 404
    assert client.get("/api/collections/999/links").status_code == 404


def test_inverted_salary_is_422(client):
    response = client.get("/api/search?q=python&salary_from=500000&salary_to=100")
    assert response.status_code == 422
    assert "зарплата" in response.json()["detail"].lower()


def test_blank_query_rejected(client):
    response = client.post("/api/collections", json={"query": "   ", "sources": ["hh"]})
    assert response.status_code == 422


def test_search_returns_empty_without_query(client):
    response = client.get("/api/search")
    assert response.status_code == 200
    assert response.json()["count"] == 0


def test_search_links_and_facets(client):
    assert client.get("/api/search/links?q=python").status_code == 200
    facets = client.get("/api/facets").json()
    assert "skills" in facets and "companies" in facets


def test_telegram_settings_round_trip(client):
    payload = {"channels": ["forpython"], "template": '{"title": "^(.+)"}'}
    assert client.put("/api/settings/telegram", json=payload).status_code == 200
    saved = client.get("/api/settings/telegram").json()
    assert saved["channels"] == ["forpython"]
    assert saved["template"] == payload["template"]


def test_telegram_settings_rejects_bad_json(client):
    response = client.put("/api/settings/telegram",
                          json={"channels": [], "template": "не json"})
    assert response.status_code == 422

