SHELL := /bin/bash
PYTHON ?= python3
VENV := .venv/bin
RUN_ID := $(shell date -u +%Y%m%dT%H%M%S-%N)

.PHONY: setup check demo lab-up lab-test lab-down

setup:
	@test -x $(VENV)/python || $(PYTHON) -m venv .venv
	@$(VENV)/python -m pip --version >/dev/null 2>&1 || $(VENV)/python -m ensurepip
	$(VENV)/python -m pip install -r requirements-dev.txt

check:
	$(VENV)/ruff check src tests board
	$(VENV)/mypy src --ignore-missing-imports
	$(VENV)/python board/check.py --csv
	bash -n lab/lab.sh
	$(VENV)/python -m pytest tests -q --cov=src --cov-report=term-missing --cov-fail-under=70

demo:
	$(VENV)/python -m src build/offline-$(RUN_ID)

lab-up:
	./lab/lab.sh up

lab-test: lab-up
	@set -e; set +x; set -a; source lab/.local/client.env; set +a; $(VENV)/python -m src build/mqtt-$(RUN_ID) --mqtt

lab-down:
	./lab/lab.sh down
