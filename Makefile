SHELL := /bin/bash
PYTHON ?= python3
VENV := .venv/bin
RUN_ID := $(shell date -u +%Y%m%dT%H%M%S-%N)
export B1_SOURCE ?= build/b1-demo.sqlite
export B1_PLAN ?=
export OEE_PORT ?= 18081

.PHONY: rfq setup check demo b1-check b1-demo oee python-check a0-check a0-demo a0-lab-test lab-up lab-test lab-down

setup:
	@test -x $(VENV)/python || $(PYTHON) -m venv .venv
	@$(VENV)/python -m pip --version >/dev/null 2>&1 || $(VENV)/python -m ensurepip
	$(VENV)/python -m pip install -r requirements-dev.txt

check: b1-check a0-check

python-check:
	$(VENV)/ruff check src tests board scripts hardware/b1
	$(VENV)/mypy src scripts hardware/b1 --ignore-missing-imports
	bash -n lab/lab.sh
	$(VENV)/python -m pytest tests -q --cov=src --cov-report=term-missing --cov-fail-under=70

b1-check: python-check
	bash -n radio/pilot.sh
	bash -n radio/test-pilot.sh
	$(MAKE) -C firmware test
	@set -e; vector="$$($(MAKE) -s -C firmware vector)"; node radio/test_decoder.js "$$vector"
	@echo "B1 native firmware vector and ChirpStack decoder agree."

demo: b1-demo

b1-demo: lab-up
	@set +x; set -eu; unset MQTT_CA MQTT_CERT MQTT_KEY; set -a; source lab/.local/client.env; set +a; \
		$(VENV)/python -m scripts.b1_demo

oee:
	@set -eu; args=(--source "$$B1_SOURCE" --port "$$OEE_PORT"); \
		test -f "$$B1_SOURCE" || { echo 'Missing B1 source. Run make demo or set B1_SOURCE.' >&2; exit 1; }; \
		if [[ -n $$B1_PLAN ]]; then args+=(--plan "$$B1_PLAN"); fi; \
		echo "Open http://127.0.0.1:$$OEE_PORT/?lang=pt (Ctrl+C to stop)"; \
		exec $(VENV)/python -m src.api.oee "$${args[@]}"

lab-up:
	./lab/lab.sh up

lab-down:
	./lab/lab.sh down

# Legacy A0 PLC bench
a0-check: python-check
	$(VENV)/python board/check.py --csv

a0-demo:
	$(VENV)/python -m src build/offline-$(RUN_ID)

lab-test: a0-lab-test

a0-lab-test: lab-up
	@set -e; set +x; set -a; source lab/.local/client.env; set +a; $(VENV)/python -m src build/mqtt-$(RUN_ID) --mqtt

rfq:
	bash hardware/b1/export.sh

.PHONY: b2-check b2-cad b2-budget
B2 := hardware/b2/HDW-B2
b2-check: b2-cad
	$(VENV)/ruff check hardware/b2 firmware/b2
	$(VENV)/mypy hardware/b2 --ignore-missing-imports
	$(MAKE) -C firmware/b2 pins test arm test-arm

b2-cad:
	mkdir -p build/b2
	kicad-cli sch erc --exit-code-violations -o build/b2/erc.txt $(B2).kicad_sch
	kicad-cli pcb drc --exit-code-violations --schematic-parity --all-track-errors -o build/b2/drc.txt $(B2).kicad_pcb
	kicad-cli sch export netlist --format kicadxml -o build/b2/net.xml $(B2).kicad_sch
	$(PYTHON) hardware/b2/check_board.py build/b2/net.xml
	$(PYTHON) hardware/b2/check_interlock.py build/b2/net.xml

b2-budget:
	$(PYTHON) hardware/b2/estimate.py
