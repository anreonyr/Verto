CROSS = Windows
include ../compiler-x64/tools/cross.mk

.PHONY: bootstrap verify verify-full check-release check-services check-portability
bootstrap: cross
	sh tools/bootstrap.sh
verify: bootstrap
	python3 -B tests/verify.py
verify-full: bootstrap
	python3 -B tests/verify.py --full
check-release: check-modules bootstrap
	python3 -B tests/verify.py --full --check-release
	python3 -B tests/portability.py
check-portability:
	python3 -B tests/portability.py
check-services: cross
	python3 -B tests/services.py
