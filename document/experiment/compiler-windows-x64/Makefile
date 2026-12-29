SHELL = /bin/sh
R6 = ../compiler-r6
CC = gcc
CFLAGS = -std=gnu11 -O3 -Wall -Wextra -fno-crossjumping -fno-gcse -fno-tree-tail-merge
.PHONY: cross bootstrap verify
cross: build/Windows.elf

build:
	mkdir -p build
build/guest: $(R6)/tools/Guest.c | build
	$(CC) $(CFLAGS) $< -o $@
build/Publish.elf: build/guest $(R6)/tools/Publish.vt $(R6)/release/Verto.elf
	$< $(R6)/release/Verto.elf < $(R6)/tools/Publish.vt > $@.tmp
	mv $@.tmp $@
build/Verto.vt: build/Publish.elf src/Modules tools/publish.sh $(shell find src $(R6)/src -name '*.vt')
	sh tools/publish.sh src/Modules $@
build/Windows.elf: build/Verto.vt
	build/guest $(R6)/release/Verto.elf < $< > $@.tmp
	mv $@.tmp $@
bootstrap: cross
	sh tools/bootstrap.sh
verify: bootstrap
	python3 -B tests/verify.py
