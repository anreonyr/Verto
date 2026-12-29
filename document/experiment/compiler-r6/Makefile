CC = gcc
CFLAGS = -std=gnu11 -O3 -Wall -Wextra -fno-crossjumping -fno-gcse -fno-tree-tail-merge
guest: history/r5/work/Guest.c
	$(CC) $(CFLAGS) $< -o $@

.PHONY: verify rebuild
verify:
	sh verify.sh
rebuild:
	sh release/rebuild.sh
