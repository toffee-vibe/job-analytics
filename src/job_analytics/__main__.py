"""Запуск: uvicorn отдаёт и REST, и NiceGUI-интерфейс."""
from __future__ import annotations

import os
import threading

import uvicorn
from dishka import make_async_container, make_container
from dishka.integrations.fastapi import setup_dishka
from nicegui import ui

from .application.ports import CollectionRepository
from .infrastructure.di import ApplicationProvider, SettingsProvider, StorageProvider
from .infrastructure.enrichment import EnrichmentWorker
from .infrastructure.logging_setup import setup_logging
from .presentation.api.app import create_app
from .presentation.ui.app import register_ui


def main() -> None:
    log = setup_logging(os.environ.get("LOG_LEVEL", "INFO"))
    database = os.environ.get("JOB_DB", "data/app.db")
    providers = (SettingsProvider(database), StorageProvider(), ApplicationProvider())
    # FastAPI работает в async-режиме, NiceGUI — синхронными вызовами;
    # поэтому контейнеров два, провайдеры одни и те же.
    api_container = make_async_container(*providers)
    ui_container = make_container(*providers)
    stale = ui_container.get(CollectionRepository).fail_stale(
        "сбор прерван перезапуском сервера")
    if stale:
        log.warning("stale_collections_failed", count=stale)
    threading.Thread(target=ui_container.get(EnrichmentWorker).run_forever,
                     name="enrichment", daemon=True).start()

    app = create_app()
    setup_dishka(api_container, app)
    register_ui(app, ui_container)
    ui.run_with(app, storage_secret="job-analytics")

    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8099"))
    log.info("server_start", host=host, port=port)
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
