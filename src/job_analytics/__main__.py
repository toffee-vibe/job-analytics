"""Запуск: uvicorn отдаёт и REST, и NiceGUI-интерфейс.

DEV_RELOAD=1 перезапускает сервер при изменении кода в src/.
"""
from __future__ import annotations

import os
import secrets
import threading
from pathlib import Path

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


def _single_instance(database: str) -> "object | None":
    """Один процесс на базу: иначе fail_stale гасит чужие живые сборы."""
    try:
        import fcntl
    except ImportError:  # Windows: блокировку не ставим
        return object()

    path = database + ".instance"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    handle = open(path, "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def build_app():
    """Собирает приложение целиком: контейнеры, фон, API и интерфейс."""
    log = setup_logging(os.environ.get("LOG_LEVEL", "INFO"))
    database = os.environ.get("JOB_DB", "data/app.db")
    instance_lock = _single_instance(database)
    if instance_lock is None:
        log.error("already_running", database=database,
                  hint="другой экземпляр уже работает с этой базой")
        raise SystemExit(1)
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
    ui.run_with(app, storage_secret=os.environ.get("UI_SECRET") or secrets.token_hex(16))
    return app


def main() -> None:
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8099"))
    if os.environ.get("DEV_RELOAD") == "1":
        root = Path(__file__).resolve().parents[1]
        uvicorn.run("job_analytics.__main__:build_app", factory=True, host=host, port=port,
                    reload=True, reload_dirs=[str(root)], log_level="info")
        return
    uvicorn.run(build_app(), host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
