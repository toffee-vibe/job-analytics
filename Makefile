PYTHON ?= python

.PHONY: run test lint sync

sync:
	uv sync --extra dev

run:
	uv run job-analytics

dev:
	DEV_RELOAD=1 uv run job-analytics

test:
	uv run pytest -q

lint:
	uv run python -m compileall -q src
