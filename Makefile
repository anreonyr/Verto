.DEFAULT_GOAL := all
PYTHON ?= python3
ifeq ($(OS),Windows_NT)
BUILD = powershell.exe -NoProfile -File tool/build.ps1
else
BUILD = ./tool/build
endif

.PHONY: all native native-verify selfhost test check verify reproduce examples smoke projects language layout service heap matrix cross clean

all native:
	$(BUILD)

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
