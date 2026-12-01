"""Фоновое выполнение сбора: потоки, без блокировки HTTP."""
from __future__ import annotations

import threading
from typing import Callable

import structlog


class ThreadRunner:
    def __init__(self) -> None:
        self._log = structlog.get_logger("job_analytics.runner")

    def submit(self, job: Callable[[], None]) -> None:
        def _run() -> None:
            try:
                job()
            except Exception:  # noqa: BLE001
                self._log.exception("collection_job_failed")

        threading.Thread(target=_run, daemon=True, name="collection").start()
