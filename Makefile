.PHONY: setup doctor dev test test-unit test-ui check
PYTHON := .venv/bin/python
export PYTHONPATH := $(CURDIR)/backend:$(CURDIR)
setup:
	bash scripts/setup.sh
doctor:
	$(PYTHON) scripts/doctor.py
dev:
	$(PYTHON) scripts/dev.py
test:
	$(PYTHON) -m pytest -v
test-unit:
	$(PYTHON) -m pytest -v -m 'not docker'
test-ui:
	cd frontend && npm test
check:
	.venv/bin/ruff check .
	cd frontend && npm run build
