CXX ?= g++
PYTHON ?= $(if $(wildcard ../../../.venv/bin/python),$(abspath ../../../.venv/bin/python),python3)
FLAGS := -std=c++17 -I../../include -I../include -O1 -g -Wall -Wextra -Werror -pedantic -fno-omit-frame-pointer -fsanitize=address,undefined -fno-sanitize-recover=all
.PHONY: test
test:
	@set -eu; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	$(CXX) $(FLAGS) native.cpp -o "$$tmp/native"; \
	$(CXX) $(FLAGS) network.cpp -o "$$tmp/network"; \
	cd "$$tmp"; ./native; ./network; \
	PYTHONPATH="$(abspath ../../..)" "$(PYTHON)" -B "$(CURDIR)/cloud.py"; \
	mkdir -p "$(CURDIR)/build"; cp fleet-radio.csv "$(CURDIR)/build/"
