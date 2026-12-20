CC ?= cc
QEMU ?= qemu-riscv64
CFLAGS ?= -O3 -std=c11 -Wall -Wextra -Wpedantic -Werror
FRONT = source/syntax.pat source/compiler.pat
BACK = target/riscv64/control.pat target/riscv64/scan.pat target/riscv64/value.pat source/live.pat target/riscv64/select.pat \
       target/riscv64/link.pat target/riscv64/encode.pat source/facts.pat source/build.pat target/riscv64/native.pat \
       target/riscv64/ops.pat target/riscv64/linux.pat
DATA = target/riscv64/registers.pat target/riscv64/isa.pat

.PHONY: all native seed test llvm qemu v0 v1 clean
all: native

build:
	mkdir -p $@
build/self.pat: $(FRONT) $(BACK) $(DATA) Makefile | build
	cat $(FRONT) $(BACK) $(DATA) >$@
build/legacy.pat: $(FRONT) source/facts.pat $(DATA) | build
	{ cat $(FRONT); grep '^scanner =' source/facts.pat; cat $(DATA); } >$@
build/run: tests/run.c | build
	$(CC) $(CFLAGS) $< -o $@
# The normal fixed-point proof requires neither the old seed nor Python.
native: build/run build/self.pat seed/verto.elf
	sh tests/chain.sh build/run seed/verto.elf
qemu: build/self.pat seed/verto.elf
	sh tests/chain.sh "$(QEMU)" seed/verto.elf build/qemu

v0: seed build/run
	sh tests/v0.sh "$(QEMU)"

# Independent reconstruction of the initial executable.
build/seed-run: tests/run.c | build
	$(CC) $(CFLAGS) -DSEED $< -o $@
build/memory: build/seed-run seed/core.bin seed/pool.bin build/self.pat
	build/seed-run seed/core.bin build/self.pat $@
build/B0.elf: build/memory seed/eval.py
	python3 seed/eval.py build/memory $@
	chmod +x $@
seed: build/B0.elf
	cmp build/B0.elf seed/verto.elf

test: seed build/run build/legacy.pat
	sh tests/chain.sh build/run build/B0.elf
	sh tests/check.sh
llvm: native
	python3 tests/verify_llvm.py build/B3.elf
build/profile: tests/run.c | build
	$(CC) $(CFLAGS) -DPROFILE_CELLS $< -o $@

v1: build/memory build/profile build/legacy.pat
	"$(QEMU)" --version
	sha256sum -c tests/v0.sha256
	python3 tests/intrinsics/audit.py "$(QEMU)" >build/intrinsics.csv
	cmp build/intrinsics.csv document/verification/intrinsics.csv
	python3 tests/intrinsics/reduce.py "$(QEMU)"
	python3 tests/intrinsics/probe.py "$(QEMU)"

clean:
	rm -rf build
