SHELL = /bin/sh
.DEFAULT_GOAL := smoke
.DELETE_ON_ERROR:
export LC_ALL=C
export PYTHONDONTWRITEBYTECODE=1

# Make supplies named files. Project rules select their scope, order and entry.
SEQUENCE := library/Sequence.vt library/Exact.vt library/Octets.vt
READER := $(SEQUENCE) library/Table.vt $(wildcard library/reader/*.vt)
EVALUATOR := $(READER) library/Evaluate.vt
COMPILER := $(EVALUATOR) library/Tree.vt library/LinkImage.vt $(wildcard library/rv64i/*.vt library/project/*.vt) program/compile/Main.vt
ADDI := $(READER) addi/Addi.vt addi/Bits.vt
ENGINE := $(ADDI) library/rv64i/Fields.vt build/Selectors.vt build/Catalog.vt choice/Algebra.vt choice/Graph.vt choice/Search.vt
LAYOUT := $(SEQUENCE) $(wildcard layout/*.vt) build/Binary32.vt
EXAMPLES := $(patsubst layout/examples/%.vt,build/layout/%.bin,$(wildcard layout/examples/*.vt))
CHOICES := search final pairs audit
PROJECTS := interpret reverse position link lift addi $(CHOICES) map mixed
TOOLS := $(addprefix build/,$(addsuffix .elf,$(PROJECTS)))
PACKETS := $(addprefix build/,$(addsuffix .src,core $(PROJECTS)))

.PHONY: all clean selfhost check verify smoke replay test-core test-project test-native test-layout test-addi test-choice
all: $(TOOLS) $(EXAMPLES)
build build/layout:
	mkdir -p $@
build/run: tool/run.c | build
	$(CC) -O3 -std=c11 -Wall -Wextra -Werror $< -o $@

# One ordinary Core program describes each project.
build/core.vt: program/Library.vt program/compile/Project.vt
build/interpret.vt: program/Library.vt program/interpret/Project.vt
build/reverse.vt: example/reverse/Project.vt
build/position.vt: example/position/Project.vt
build/link.vt: program/export/Project.vt
build/addi.vt: program/Library.vt program/addi/Project.vt
build/lift.vt: program/Library.vt program/choice/Lift.vt
build/map.vt: program/Library.vt program/layout/Project.vt program/layout/Map.vt
build/mixed.vt: program/Library.vt program/layout/Project.vt program/layout/Mixed.vt
build/search.vt: program/Library.vt program/choice/Project.vt program/choice/Search.vt
build/final.vt: program/Library.vt program/choice/Project.vt program/choice/Final.vt
build/pairs.vt: program/Library.vt program/choice/Project.vt program/choice/Pairs.vt
build/audit.vt: program/Library.vt program/choice/Project.vt program/choice/Audit.vt
$(PACKETS:.src=.vt): | build
	cat $^ >$@

build/core.src: build/core.vt $(COMPILER)
build/interpret.src: build/interpret.vt $(EVALUATOR) $(wildcard library/project/*.vt) program/interpret/Main.vt
build/reverse.src: build/reverse.vt library/Sequence.vt example/reverse/Main.vt
build/position.src: build/position.vt example/position/Main.vt
build/link.src: build/link.vt program/export/Main.vt
build/lift.src: build/lift.vt $(READER) choice/Lift.vt
build/addi.src: build/addi.vt $(ADDI) addi/Main.vt
$(addprefix build/,$(addsuffix .src,$(CHOICES))): build/%.src: build/%.vt $(ENGINE) choice/entry/%.vt
build/map.src: build/map.vt $(LAYOUT)
build/mixed.src: build/mixed.vt $(LAYOUT)
# Track additions and removals as well as changes to the files themselves.
build/core.src: library/rv64i
build/core.src build/interpret.src: library/project
build/core.src build/interpret.src build/lift.src build/addi.src $(addprefix build/,$(addsuffix .src,$(CHOICES))): library/reader
build/map.src build/mixed.src: layout
$(PACKETS): tool/pack.sh
	sh tool/pack.sh $(filter %.vt,$^) >$@

build/core.elf: seed/core.elf build/core.src build/run
	build/run $< <build/core.src >$@
build/g2.elf: build/core.elf build/core.src build/run
	build/run $< <build/core.src >$@
build/g3.elf: build/g2.elf build/core.src build/run
	build/run $< <build/core.src >$@
selfhost: build/g3.elf
	cmp seed/core.elf build/core.elf
	cmp build/core.elf build/g2.elf
	cmp build/g2.elf build/g3.elf
	sha256sum seed/core.elf build/core.elf build/g2.elf build/g3.elf

$(TOOLS): build/%.elf: build/%.src build/core.elf build/run
	build/run build/core.elf <$< >$@
build/Selectors.vt: library/rv64i/ISA.vt choice/Sub.vt | build
	cat $^ >$@
build/Catalog.vt: build/Selectors.vt choice/symbols build/lift.elf build/run
	cat choice/symbols $< | build/run build/lift.elf >$@
build/Binary32.vt: library/Binary32.vt build/link.elf build/run
	build/run build/link.elf <$< >$@
build/layout/%.bin: layout/examples/%.vt build/mixed.elf build/run | build/layout
	build/run build/mixed.elf <$< >$@

check: verify
verify: selfhost test-project test-core test-addi test-choice test-layout smoke test-native replay
	@echo "PASS native Verto verification"
smoke: all
	sh smoke.sh
test-project: build/core.elf build/reverse.elf build/interpret.elf
	python3 -u test/project.py
	printf abcd | build/run build/reverse.elf >build/reverse.out
	printf dcba | cmp - build/reverse.out
test-core: build/core.elf build/interpret.elf
	sh core/check.sh
test-native: all
	python3 -u check_native.py
test-addi: build/addi.elf
	cd addi && python3 -u check.py
test-choice: $(addprefix build/,$(addsuffix .elf,$(CHOICES)))
	cd choice && python3 -u audit.py
	cd choice && python3 -u check.py
	cd choice && python3 -u check_pairs.py
	sh choice/subsets.sh $(ENGINE) choice/entry/audit.vt
LAYOUT_CHECKS := verify check_tree check_form check_branch check_loop check_keys check_image check_literals \
                 check_syntax check_export check_layout check_grain check_identity probe_content check_content \
                 check_projection check_composition
LAYOUT_TESTS := $(addprefix test-layout-,$(LAYOUT_CHECKS))
.PHONY: $(LAYOUT_TESTS)
$(LAYOUT_TESTS): test-layout-%: build/map.elf build/mixed.elf $(EXAMPLES)
	cd layout && python3 -u $*.py
test-layout: $(LAYOUT_TESTS)
	python3 -u check_triple.py

# Replay the exact same project inputs, including both source-producing tools.
REPLAY := $(addprefix build/replay-,$(addsuffix .elf,$(PROJECTS)))
$(REPLAY): build/replay-%.elf: build/%.src build/%.elf build/g3.elf
	build/run build/g3.elf <$< >$@
replay: selfhost all $(REPLAY)
	@set -e; for name in $(PROJECTS); do cmp "build/$$name.elf" "build/replay-$$name.elf"; done
	build/run build/replay-link.elf <library/Binary32.vt >build/replay-library.vt
	cmp build/Binary32.vt build/replay-library.vt
	cat choice/symbols build/Selectors.vt | build/run build/replay-lift.elf >build/replay-catalog.vt
	cmp build/Catalog.vt build/replay-catalog.vt
	build/run build/replay-audit.elf </dev/null >build/replay-catalog.bin
	cmp proof/catalog.bin build/replay-catalog.bin
	@set -e; for f in layout/examples/*.vt; do \
		n=$$(basename "$$f" .vt); \
		build/run build/replay-mixed.elf <"$$f" >build/replay.bin; \
		cmp build/replay.bin "build/layout/$$n.bin"; \
	done
	@echo "PASS generation 3 rebuilt all tools and $(words $(EXAMPLES)) examples byte for byte"
clean:
	rm -rf build
