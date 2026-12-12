CXX ?= c++
PYTHON ?= python3
PIO := .venv/bin/pio
export PLATFORMIO_CORE_DIR := $(CURDIR)/.pio-cache
NATIVE := build/native
.PHONY: setup test vector build commissioned

setup:
	@test -x .venv/bin/python || $(PYTHON) -m venv .venv
	@.venv/bin/python -m pip --version >/dev/null 2>&1 || .venv/bin/python -m ensurepip
	.venv/bin/python -m pip install platformio==6.1.18 "setuptools<81"
	$(PIO) pkg install

build:
	$(PIO) run -e b1 -j 4

$(NATIVE): tests/native.cpp $(wildcard include/*.hpp)
	@mkdir -p build
	@$(CXX) -std=c++17 -O2 -Wall -Wextra -Werror -pedantic -Iinclude $< -o $@

test: $(NATIVE)
	@PYTHONPATH=.. $(PYTHON) -m unittest discover -s tests -p "test_*.py"
	@$(NATIVE)

vector: $(NATIVE)
	@$(NATIVE) --vector

commissioned: include/config.local.h
	$(PIO) run -e commissioned -j 4
