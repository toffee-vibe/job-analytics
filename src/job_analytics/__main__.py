"""Запуск приложения: python -m job_analytics"""
from __future__ import annotations

import os

from .container import build
from .infrastructure.web.server import serve


def main() -> None:
    container = build(os.environ.get("JOB_DB", "data/app.db"))
    serve(
        commands=container.commands,
        queries=container.queries,
        sources=container.sources,
        static_dir=str(container.static_dir),
        port=int(os.environ.get("PORT", "8099")),
    )


if __name__ == "__main__":
    main()
