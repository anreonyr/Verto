.DEFAULT_GOAL := all
PYTHON ?= python3
ifeq ($(OS),Windows_NT)
BUILD = tool/seed-windows-x64.exe
else
BUILD = ./tool/seed-linux-x64
endif

.PHONY: all native native-verify selfhost test check verify reproduce examples smoke projects language layout service heap matrix cross clean

all native:
	$(BUILD) --build

selfhost native-verify:
	$(BUILD) --verify

reproduce:
	$(BUILD) --reproduce

test check: verify
cross: matrix
examples: smoke
verify smoke projects language layout service heap matrix:
	$(PYTHON) -Bu test/verify.py $@

clean:
	rm -rf build
