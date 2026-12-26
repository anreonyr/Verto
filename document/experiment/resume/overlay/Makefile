.DEFAULT_GOAL := all
.DELETE_ON_ERROR:
export LC_ALL=C
# Supply a compiler that supports the read/write exchange, never an old packet seed.
SEED ?= tool/seed.elf
BUILD_JOBS ?= 1
CFLAGS := -O3 -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror

.PHONY: FORCE all selfhost clean
build:
	mkdir -p $@
build/run: tool/run.c | build
	$(CC) $(CFLAGS) $< -o $@
build/supply: tool/supply.c tool/run.c | build
	$(CC) $(CFLAGS) -DSUPPLY $^ -o $@

build/%.elf: FORCE build/run build/supply
	sh tool/build.sh "$(SEED)" "$*" "$(@:.elf=)"

all: build/core.elf
	sh tool/series.sh $< '' $(BUILD_JOBS)
selfhost: build/core.elf
	sh tool/build.sh $< core build/g2
	sh tool/build.sh build/g2.elf core build/g3
	cmp "$(SEED)" $<
	cmp $< build/g2.elf
	cmp build/g2.elf build/g3.elf
clean:
	rm -rf build
