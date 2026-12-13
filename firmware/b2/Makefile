CXX ?= g++
CXXFLAGS := -std=c++17 -fno-omit-frame-pointer -g -O1 -Wall -Wextra -Werror -pedantic -fsanitize=address,undefined -fno-sanitize-recover=all
.PHONY: all arm test control
all: test arm

test: control
	$(MAKE) -C data test

control:
	@mkdir -p build/tests
	python3 profile.py --output build/tests/profile.inc
	$(CXX) $(CXXFLAGS) -Ibuild/tests -I. -Iinclude -I../include tests/control.cpp -o build/tests/control
	build/tests/control

arm:
	bash toolchain.sh

.PHONY: pins
pins:
	@mkdir -p build/tests
	kicad-cli sch export netlist --format kicadxml -o build/tests/board.xml ../../hardware/b2/HDW-B2.kicad_sch
	python3 tests/verify_pins.py build/tests/board.xml

.PHONY: test-arm
test-arm:
	bash tests/check-arm.sh
