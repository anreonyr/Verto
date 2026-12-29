CROSS = LinuxX64
.DEFAULT_GOAL := native
include ../compiler-x64/tools/cross.mk

.PHONY: native targets bootstrap verify check-release check-kernel check-matrix check-windows dist dist-cross
native:
	sh tools/rebuild.sh
targets:
	sh tools/targets.sh
bootstrap: cross
	sh tools/bootstrap.sh
verify: bootstrap
	python3 -B tests/verify.py
	python3 -B tests/kernel.py
check-release: check-modules bootstrap
	sha256sum -c release/SHA256SUMS
	python3 -B tests/verify.py --full --check-release
	python3 -B tests/kernel.py
	python3 -B tests/portability.py
	sh verify.sh
check-kernel: bootstrap
	python3 -B tests/kernel.py --trace
check-matrix: build/guest
	python3 -B tests/matrix.py
check-windows: build/guest
	python3 -B tests/matrix.py --windows
dist:
	python3 -B tools/package.py
dist-cross:
	python3 -B tools/package.py --cross
