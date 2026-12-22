SHELL = /bin/sh
.DEFAULT_GOAL := smoke
.PHONY: all smoke verify
export LC_ALL=C
export PYTHONDONTWRITEBYTECODE=1
CORE = core/native/public $(sort $(wildcard core/0*.vt)) common/Exact.vt $(sort $(wildcard core/native/*.vt))
READER = core/00.vt core/01.vt core/02.vt core/03.vt common/Exact.vt
FRONT = addi/public $(READER) addi/Addi.vt addi/Bits.vt
RULES = core/native/ISA.vt choice/Sub.vt
ENGINE = $(FRONT) core/native/Fields.vt $(RULES) choice/Catalog.vt choice/Algebra.vt choice/Graph.vt choice/Search.vt
A = $(FRONT) addi/Main.vt
CHOICE = choice/pairs.elf choice/search.elf choice/final.elf choice/audit.elf

L = layout/Mixed.vt common/Exact.vt layout/Bounds.vt layout/Placement.vt layout/Transfers.vt layout/Refine.vt layout/Projection.vt layout/Sequence.vt layout/Image.vt layout/generated/Binary32.vt layout/Quote.vt layout/Word.vt layout/Branch.vt layout/Loop.vt
B = $(patsubst layout/examples/%.vt,layout/generated/%.bin,$(wildcard layout/examples/*.vt))
all: layout/map.elf layout/mixed.elf core/position.elf addi/compiler.elf $(B) $(CHOICE)
run: core/run.c
	$(CC) -O3 -std=c11 -Wall -Wextra -Werror $< -o $@.tmp && mv $@.tmp $@
layout/run: run
	cp run $@.tmp && mv $@.tmp $@
core/position.elf: core/Position.vt core/core.elf run
	./run core/core.elf <$< >$@.tmp && mv $@.tmp $@
addi/compiler.elf: $(A) core/core.elf run
	cat $(A) | ./run core/core.elf >$@.tmp && mv $@.tmp $@
library/link.elf: library/Link.vt core/core.elf run
	./run core/core.elf <$< >$@.tmp && mv $@.tmp $@
layout/generated/%.vt: library/%.vt library/link.elf run
	./run library/link.elf <$< >$@.tmp && mv $@.tmp $@
layout/map.elf: $(L) layout/Report.vt core/core.elf layout/run
	cat $(L) layout/Report.vt | ./run core/core.elf >$@.tmp && mv $@.tmp $@
layout/mixed.elf: $(L) layout/Compile.vt core/core.elf layout/run
	cat $(L) layout/Compile.vt | ./run core/core.elf >$@.tmp && mv $@.tmp $@
layout/generated/%.bin: layout/examples/%.vt layout/mixed.elf layout/run
	./run layout/mixed.elf <$< >$@.tmp && mv $@.tmp $@
smoke: all
	sh smoke.sh
check: verify
verify: selfhost smoke test-native test-core test-layout test-addi test-choice replay
	@echo "PASS native Verto verification"
.PHONY: test-native
test-native: all
	python3 -u check_native.py
.PHONY: test-core test-layout test-addi test-choice
test-core: core/core.elf
	sh core/check.sh
test-layout: layout/map.elf layout/mixed.elf $(B)
	cd layout && for t in verify check_tree check_form check_branch check_loop check_keys check_image check_literals check_syntax check_export check_layout check_grain check_identity probe_content check_content check_projection check_composition; do python3 -u $$t.py || exit 1; done
	python3 -u check_triple.py
test-addi: addi/compiler.elf
	cd addi && python3 -u check.py
test-choice: $(CHOICE)
	cd choice && python3 -u audit.py
	cd choice && python3 -u check.py
	cd choice && python3 -u check_pairs.py
	sh choice/subsets.sh

build:
	mkdir -p $@
build/core.vt: $(CORE) | build
	cat $(CORE) >$@.tmp && mv $@.tmp $@
core/core.elf: seed/core.elf build/core.vt run
	./run $< <build/core.vt >$@.tmp && mv $@.tmp $@
build/g2.elf: core/core.elf build/core.vt run
	./run $< <build/core.vt >$@.tmp && mv $@.tmp $@
build/g3.elf: build/g2.elf build/core.vt run
	./run $< <build/core.vt >$@.tmp && mv $@.tmp $@
.PHONY: selfhost
selfhost: build/g3.elf
	cmp seed/core.elf core/core.elf
	cmp core/core.elf build/g2.elf
	cmp build/g2.elf build/g3.elf
	sha256sum seed/core.elf core/core.elf build/g2.elf build/g3.elf

.PHONY: replay replay-tools replay-front replay-map replay-layout
replay-tools: selfhost core/position.elf $(CHOICE)
	./run build/g3.elf <core/Position.vt >build/replay-position.elf
	cmp core/position.elf build/replay-position.elf
	@set -e; for entry in search final audit pairs; do \
		cat $(ENGINE) choice/entry/$$entry.vt | ./run build/g3.elf >build/replay-$$entry.elf; \
		cmp choice/$$entry.elf build/replay-$$entry.elf; \
	done
	./run build/replay-audit.elf </dev/null >build/replay-catalog.bin
	cmp proof/catalog.bin build/replay-catalog.bin
	@echo "PASS generation 3 matched position, search, final, audit, pairs and the reference graph"

replay-front: selfhost library/link.elf layout/generated/Binary32.vt addi/compiler.elf choice/Catalog.vt
	./run build/g3.elf <library/Link.vt >build/replay-link.elf
	cmp library/link.elf build/replay-link.elf
	./run build/replay-link.elf <library/Binary32.vt >build/replay-library.vt
	cmp layout/generated/Binary32.vt build/replay-library.vt
	cat $(A) | ./run build/g3.elf >build/replay-addi.elf
	cmp addi/compiler.elf build/replay-addi.elf
	cat addi/public $(READER) choice/Lift.vt | ./run build/g3.elf >build/replay-lift.elf
	cmp choice/lift.elf build/replay-lift.elf
	(tr '\n' ' ' <addi/public; echo 'Little RegBits ImmBits'; cat $(RULES)) | ./run build/replay-lift.elf >build/replay-catalog.vt
	cmp choice/Catalog.vt build/replay-catalog.vt

replay-map: selfhost layout/map.elf
	cat $(L) layout/Report.vt | ./run build/g3.elf >build/replay-map.elf
	cmp layout/map.elf build/replay-map.elf

replay-layout: selfhost layout/mixed.elf $(B)
	cat $(L) layout/Compile.vt | ./run build/g3.elf >build/replay-mixed.elf
	cmp layout/mixed.elf build/replay-mixed.elf
	@set -e; for f in layout/examples/*.vt; do \
		n=$$(basename "$$f" .vt); \
		./run build/replay-mixed.elf <"$$f" >build/replay.bin; \
		cmp build/replay.bin "layout/generated/$$n.bin"; \
	done

replay: replay-layout replay-map replay-tools replay-front
	@echo "PASS generation 3 rebuilt both layout tools and all $(words $(B)) examples byte for byte"

choice/lift.elf: addi/public $(READER) choice/Lift.vt core/core.elf run
	cat addi/public $(READER) choice/Lift.vt | ./run core/core.elf >$@.tmp && mv $@.tmp $@
choice/Catalog.vt: $(RULES) choice/lift.elf addi/public run
	(tr '\n' ' ' < addi/public; echo 'Little RegBits ImmBits'; cat $(RULES)) | ./run choice/lift.elf >$@.tmp && mv $@.tmp $@
$(CHOICE): choice/%.elf: $(ENGINE) choice/entry/%.vt core/core.elf run
	cat $(ENGINE) choice/entry/$*.vt | ./run core/core.elf >$@.tmp && mv $@.tmp $@


.PHONY: check clean
clean:
	rm -rf build
	rm -f core/*.elf.tmp library/*.elf.tmp choice/*.elf.tmp addi/*.elf.tmp layout/*.elf.tmp layout/generated/*.tmp choice/*.vt.tmp
	rm -f run layout/run core/*.elf library/*.elf choice/*.elf addi/*.elf layout/*.elf
	rm -f choice/Catalog.vt layout/generated/*.bin layout/generated/*.vt

# Optional provenance check. The installed seed is never changed by this target.
.PHONY: check-transition
check-transition: build/core.vt run
	test -n "$(PREVIOUS)"
	sha256sum "$(PREVIOUS)" build/core.vt
	./run "$(PREVIOUS)" <build/core.vt >build/transition.elf
	./run build/transition.elf <build/core.vt >build/derived.elf
	cmp build/derived.elf seed/core.elf
	sha256sum build/transition.elf build/derived.elf seed/core.elf
	@echo "PASS previous native compiler reproduced the new seed"
