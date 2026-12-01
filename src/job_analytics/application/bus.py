"""Простые шины команд и запросов: одна команда — один обработчик."""
from __future__ import annotations

from typing import Any, Callable, Type


class HandlerNotRegistered(LookupError):
    pass


class Bus:
    def __init__(self) -> None:
        self._handlers: dict[type, Callable[[Any], Any]] = {}

    def register(self, message: Type[Any], handler: Callable[[Any], Any]) -> "Bus":
        self._handlers[message] = handler
        return self

    def dispatch(self, message: Any) -> Any:
        handler = self._handlers.get(type(message))
        if handler is None:
            raise HandlerNotRegistered(type(message).__name__)
        return handler(message)


CommandBus = Bus
QueryBus = Bus
