.DEFAULT_GOAL := smoke
.DELETE_ON_ERROR:
export LC_ALL=C
export PYTHONDONTWRITEBYTECODE=1
# At -j2 Make overlaps the two independent batches. Each has its own bound.
BUILD_JOBS ?= 1
TEST_JOBS ?= 1
policy = reuse
bootstrap = reuse

.PHONY: FORCE all selfhost smoke replay suites verify check ci affected test clean
build:
	mkdir -p $@
build/run: tool/run.c | build
	$(CC) -O3 -std=c11 -Wall -Wextra -Werror $< -o $@
build/supply: tool/supply.c | build
	$(CC) -O2 -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror $< -o $@

build/%.elf: FORCE build/run build/supply
	sh tool/build.sh tool/seed.elf "$*" "$(@:.elf=)" $(if $(filter core,$*),$(bootstrap),$(policy))

.PHONY: origin
origin: build/run build/supply
	python3 -u test/origin.py

.PHONY: diagnostics
diagnostics: build/core.elf build/interpret.elf build/mixed.elf build/map.elf build/symbols.elf build/widths.elf build/origins.elf

all: build/core.elf
	sh tool/series.sh $< '' $(policy) $(BUILD_JOBS)
selfhost replay verify ci: bootstrap = fresh
selfhost: build/core.elf
	sh tool/build.sh $< core build/g2 fresh
	sh tool/build.sh build/g2.elf core build/g3 fresh
	cmp tool/seed.elf $<
	cmp $< build/g2.elf
	cmp build/g2.elf build/g3.elf
	cmp build/core.src build/g2.src
	cmp build/g2.src build/g3.src

test: build/run build/supply
	python3 -u test/run.py -j $(TEST_JOBS) "$(or $(SCOPE),.)"
test-%: build/run build/supply
	python3 -u test/run.py -j $(TEST_JOBS) "$*"
smoke: build/run build/supply
	python3 -u test/run.py -j $(TEST_JOBS) smoke
ci affected: selection = --affected
suites affected: all
	python3 -u test/run.py -j $(TEST_JOBS) --built $(selection) .
replay: selfhost all
	sh tool/series.sh build/g3.elf replay- fresh $(BUILD_JOBS)
	python3 -u test/replay.py
verify: policy = refresh
verify ci: replay suites
	@for m in test/proof/*.sha256; do sha256sum --quiet -c "$$m" || exit 1; done
check: verify
clean:
	rm -rf build
