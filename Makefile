.DEFAULT_GOAL := smoke
.DELETE_ON_ERROR:
export LC_ALL=C
export PYTHONDONTWRITEBYTECODE=1

.PHONY: FORCE all selfhost smoke replay suites verify check test clean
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
selfhost: build/core.elf
	sh tool/build.sh $< core build/g2
	sh tool/build.sh build/g2.elf core build/g3
	cmp tool/seed.elf $<
	cmp $< build/g2.elf
	cmp build/g2.elf build/g3.elf
	cmp build/core.src build/g2.src
	cmp build/g2.src build/g3.src
# The runner discovers tests under the selected directory, including children.
test: build/run build/supply
	python3 -u test/run.py "$(or $(SCOPE),.)"
test-%: build/run build/supply
	python3 -u test/run.py "$*"
smoke: build/run build/supply
	python3 -u test/run.py smoke
suites: all
	python3 -u test/run.py --built .
replay: selfhost all
	sh tool/series.sh build/g3.elf replay-
	python3 -u test/replay.py
verify: replay suites
	@for m in test/proof/*.sha256; do sha256sum --quiet -c "$$m" || exit 1; done
check: verify
clean:
	rm -rf build
