CROSS = LinuxX64
include ../compiler-x64/tools/cross.mk

.PHONY: bootstrap verify check-release
bootstrap: cross
	sh tools/bootstrap.sh
verify: bootstrap
	python3 -B tests/verify.py
check-release: bootstrap
	python3 -B tests/verify.py --full --check-release
