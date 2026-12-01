PYTHON ?= python3
export PYTHONPATH := src

.PHONY: run test enrich lint

run:
	$(PYTHON) -m job_analytics

test:
	$(PYTHON) -m unittest discover -s tests -v

enrich:
	$(PYTHON) scripts/enrich.py 2000

lint:
	$(PYTHON) -m compileall -q src
