.DEFAULT_GOAL := all
.DELETE_ON_ERROR:
export LC_ALL := C
export PYTHONDONTWRITEBYTECODE := 1
RUN_FLAGS := -O3 -std=gnu11 -fno-crossjumping -fno-gcse -fno-tree-tail-merge -Wall -Wextra -Werror
policy := reuse

.PHONY: all FORCE examples test smoke selfhost verify check clean language projects layout service heap reproduce
all: build/Verto.elf examples
examples: build/Reverse.elf build/Position.elf

build:
	mkdir -p $@

build/run: tool/Guest.c | build
	$(CC) $(RUN_FLAGS) $< -o $@

build/observe: tool/Guest.c tool/Observe.h | build
	$(CC) $(RUN_FLAGS) -DOBSERVER $< -o $@

build/supply: tool/supply.c | build
	$(CC) -O2 -std=c11 -D_GNU_SOURCE -Wall -Wextra -Werror $< -o $@

# The compiler and every other goal use the same host and project protocol.
build/Verto.elf: tool/seed.elf build/run build/supply FORCE
	sh tool/build.sh $< Compiler $@ $(policy)

build/%.elf: build/Verto.elf FORCE
	sh tool/build.sh $< "$*" "$@" $(policy)

selfhost verify: policy := fresh
selfhost: build/Verto.elf
	sh tool/build.sh $< Compiler build/g2.elf fresh
	sh tool/build.sh build/g2.elf Compiler build/g3.elf fresh
	cmp $< build/g2.elf
	cmp build/g2.elf build/g3.elf
	cmp build/Verto.in build/g2.in
	cmp build/g2.in build/g3.in
	sha256sum tool/seed.elf $< build/g2.elf build/g3.elf

smoke: examples
	python3 test/examples.py

language: build/Verto.elf
	python3 test/language.py

projects: build/Verto.elf
	python3 test/project.py

layout: build/Verto.elf
	python3 test/layout.py

service: build/Verto.elf
	python3 test/service.py

heap: build/Verto.elf build/observe
	python3 test/heap.py

test: smoke language projects layout service heap
reproduce: build/Verto.elf
	python3 test/reproduce.py

verify: selfhost test reproduce
	cmp tool/seed.elf build/g3.elf

check: verify

clean:
	rm -rf build

# These are ordinary compiler projects. The .elf files run on RV64I
# and select the output target. Replay their own requests for native G1.
.PHONY: targets matrix cross
targets: build/Verto.elf build/verto build/Verto.exe
.SECONDARY: build/LinuxX64.elf build/WindowsX64.elf

build/verto: build/LinuxX64.elf tool/replay.py
	python3 tool/replay.py $< $@

build/Verto.exe: build/WindowsX64.elf tool/replay.py
	python3 tool/replay.py $< $@

cross: targets
	python3 test/cross.py

matrix: targets
	python3 test/targets.py
	python3 test/compatibility.py

# No C compiler, RV64I guest, or saved project packets on this path.
.PHONY: native native-verify
native:
	python3 tool/bootstrap.py

native-verify:
	python3 tool/bootstrap.py --verify

# Optional independent provenance check, outside the native bootstrap.
.PHONY: reproduce-seeds
reproduce-seeds: targets
	cmp build/verto tool/seed-linux-x64
	cmp build/Verto.exe tool/seed-windows-x64.exe
