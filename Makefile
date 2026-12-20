CC ?= cc
QEMU ?= qemu-riscv64
CFLAGS ?= -O3 -std=c11 -Wall -Wextra -Wpedantic -Werror
FRONT = source/syntax.pat source/compiler.pat
BACK = target/riscv64/control.pat target/riscv64/scan.pat target/riscv64/value.pat source/output.pat source/live.pat target/riscv64/select.pat target/riscv64/cells.pat \
       target/riscv64/link.pat target/riscv64/encode.pat source/facts.pat source/build.pat target/riscv64/native.pat \
       target/riscv64/ops.pat target/riscv64/linux.pat
DATA = target/riscv64/registers.pat target/riscv64/isa.pat

.PHONY: all native seed test llvm qemu v0 v1 v2 compact clean
all: native

build:
	mkdir -p $@
build/self.pat: $(FRONT) $(BACK) $(DATA) Makefile | build
	cat $(FRONT) $(BACK) $(DATA) >$@
build/banked.pat: $(FRONT) $(BACK) tests/layout/banked.pat $(DATA) Makefile | build
	cat $(FRONT) $(subst target/riscv64/cells.pat,tests/layout/banked.pat,$(BACK)) $(DATA) >$@
build/legacy.pat: seed/v0.pat | build
	{ sed '/^# Specialization\./,$$d' $<; grep '^scanner =' $<; sed -n '/^# Symbolic locations/,$$p' $<; } >$@
build/run: tests/run.c | build
	$(CC) $(CFLAGS) $< -o $@
# V0 generates a transition compiler. It emits V2, which then reproduces itself.
native: build/run build/self.pat seed/verto.elf
	sh tests/bootstrap.sh build/run build/self.pat build
qemu: build/self.pat seed/verto.elf
	sh tests/bootstrap.sh "$(QEMU)" build/self.pat build/qemu

v0: seed build/run build/legacy.pat
	sh tests/v0.sh "$(QEMU)"

# Independent reconstruction of the initial executable.
build/seed-run: tests/run.c | build
	$(CC) $(CFLAGS) -DSEED $< -o $@
build/memory: build/seed-run seed/core.bin seed/pool.bin seed/v0.pat
	build/seed-run seed/core.bin seed/v0.pat $@
build/B0.elf: build/memory seed/eval.py
	python3 seed/eval.py build/memory $@
	chmod +x $@
seed: build/B0.elf
	cmp build/B0.elf seed/verto.elf

test: native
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

v2: native qemu build/banked.pat build/profile build/memory
	python3 tests/layout/sites.py
	sh tests/bootstrap.sh "$(QEMU)" build/banked.pat build/banked
	python3 tests/layout/verify.py "$(QEMU)"

compact: qemu build/profile build/memory
	python3 tests/layout/compact.py "$(QEMU)" build/qemu/B3.elf

clean:
	rm -rf build
