"""Отмена идущих сборов.

Удаление сбора, который работает прямо сейчас, должно останавливать работу, а не
ждать её окончания. Флаг живёт в памяти процесса: приложение работает одним
экземпляром (это гарантирует блокировка базы на старте).
"""
from __future__ import annotations

import threading


class CancellationRegistry:
    def __init__(self) -> None:
        self._cancelled: set[int] = set()
        self._lock = threading.Lock()

    def cancel(self, collection_id: int) -> None:
        with self._lock:
            self._cancelled.add(collection_id)

    def is_cancelled(self, collection_id: int) -> bool:
        with self._lock:
            return collection_id in self._cancelled

    def clear(self, collection_id: int) -> None:
        with self._lock:
            self._cancelled.discard(collection_id)
