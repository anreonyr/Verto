.DEFAULT_GOAL := smoke
.DELETE_ON_ERROR:
export LC_ALL=C
export PYTHONDONTWRITEBYTECODE=1

.PHONY: FORCE all selfhost smoke replay verify check clean
build:
	mkdir -p $@
build/run: tool/run.c | build
	$(CC) -O3 -std=c11 -Wall -Wextra -Werror $< -o $@
build/supply: tool/supply.c | build
	$(CC) -O2 -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror $< -o $@

# Re-evaluate each requested goal. Only Verto knows the source graph.
build/%.elf: FORCE build/run build/supply
	sh tool/build.sh tool/seed.elf "$*" "$(@:.elf=)"

all: build/core.elf
	sh tool/series.sh $<
	sh test/examples.sh
selfhost: build/core.elf
	sh tool/build.sh $< core build/g2
	sh tool/build.sh build/g2.elf core build/g3
	cmp tool/seed.elf $<
	cmp $< build/g2.elf
	cmp build/g2.elf build/g3.elf
	cmp build/core.src build/g2.src
	cmp build/g2.src build/g3.src
smoke: all
	sh test/smoke.sh
replay: selfhost all
	sh tool/series.sh build/g3.elf replay-
	sh test/replay.sh
test-%: all
	sh test/run.sh "$*"
verify: replay smoke
	sh test/run.sh all
check: verify
clean:
	rm -rf build
