# Include from an OS target directory. The source manifest selects the
# backend. The initial guest and publisher are the unmodified r6 tools.
SHELL = /bin/sh
R6 = ../compiler-r6
X64 = ../compiler-x64
CC = gcc
CFLAGS = -std=gnu11 -O3 -Wall -Wextra -fno-crossjumping -fno-gcse -fno-tree-tail-merge

.PHONY: cross check-modules
cross: build/$(CROSS).elf
check-modules:
	python3 -B $(X64)/tests/organization.py

build:
	mkdir -p build
build/guest: $(R6)/tools/Guest.c $(R6)/tools/Buffer.h $(R6)/tools/Observe.h | build
	$(CC) $(CFLAGS) $< -o $@
build/Publish.elf: build/guest $(R6)/tools/Publish.vt $(R6)/release/Verto.elf
	$< $(R6)/release/Verto.elf < $(R6)/tools/Publish.vt > $@.tmp
	mv $@.tmp $@
build/modules.bin: src/Modules $(X64)/tools/publish.sh $(shell find src $(X64)/src $(R6)/src -name '*.vt') | build
	sh $(X64)/tools/publish.sh src/Modules > $@.tmp
	mv $@.tmp $@
build/Verto.vt: build/Publish.elf build/modules.bin
	build/guest $< < build/modules.bin > $@.tmp
	mv $@.tmp $@
build/$(CROSS).elf: build/Verto.vt
	build/guest $(R6)/release/Verto.elf < $< > $@.tmp
	mv $@.tmp $@
