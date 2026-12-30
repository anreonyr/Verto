CC = gcc
CFLAGS = -std=gnu11 -O3 -Wall -Wextra -fno-crossjumping -fno-gcse -fno-tree-tail-merge
guest: tools/Guest.c
	$(CC) $(CFLAGS) $< -o $@

.PHONY: verify rebuild
verify:
	sh verify.sh
rebuild:
	sh release/rebuild.sh

build/observer: tools/Guest.c tools/Observe.h
	mkdir -p build
	$(CC) $(CFLAGS) -DOBSERVER $< -o $@
build/buffer: tools/Guest.c tools/Buffer.h
	mkdir -p build
	$(CC) $(CFLAGS) -DBUFFERED $< -o $@
build/buffer-observer: tools/Guest.c tools/Observe.h tools/Buffer.h
	mkdir -p build
	$(CC) $(CFLAGS) -DOBSERVER -DBUFFERED $< -o $@
.PHONY: observers
observers: guest build/observer build/buffer build/buffer-observer

build/device: tools/Guest.c
	mkdir -p build
	$(CC) $(CFLAGS) -DINJECT_IO $< -o $@
build/device-observer: tools/Guest.c tools/Observe.h
	mkdir -p build
	$(CC) $(CFLAGS) -DINJECT_IO -DOBSERVER $< -o $@
observers: build/device build/device-observer
