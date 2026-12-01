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
