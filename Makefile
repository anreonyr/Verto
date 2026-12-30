.DEFAULT_GOAL := all
PYTHON ?= python3
.PHONY: all native native-verify selfhost test check verify reproduce examples smoke projects language layout service heap matrix cross clean

all native:
	$(PYTHON) tool/bootstrap.py

selfhost native-verify:
	$(PYTHON) tool/bootstrap.py --verify

test check: verify
cross: matrix
examples: smoke
verify reproduce smoke projects language layout service heap matrix:
	$(PYTHON) -Bu test/verify.py $@

clean:
	$(PYTHON) -c "import shutil, pathlib; p = pathlib.Path('build'); p.exists() and shutil.rmtree(p)"
