PYTHON ?= python3

.PHONY: run test enrich lint

run:
	PYTHONPATH=src $(PYTHON) -m job_analytics

test:
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests -v

enrich:
	PYTHONPATH=src $(PYTHON) scripts/enrich.py 2000

lint:
	PYTHONPATH=src $(PYTHON) -m compileall -q src
