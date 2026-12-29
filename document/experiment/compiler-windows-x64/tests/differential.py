"""Compare native Windows results with r6's independent state checks."""
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
R6 = ROOT.parent / "compiler-r6"
R5 = R6 / "history/r5"
BUILD = ROOT / "build"
sys.path[:0] = [str(ROOT / "tools"), str(R5 / "tests")]
import host
import state
from machine import check, execute, generate, source_for
from state_cases import Tests
from rvstate import parse_state


def compare_state(exe, name, regs, memory, expected, *, pipe=False):
    code, data = host.run(exe, state.REGISTERS.pack(*regs) + memory, pipe=pipe)
    check(code == expected.status and len(data) == state.SIZE, name, code, expected.status, len(data))
    actual = state.REGISTERS.unpack_from(data)
    changes = [(f"x{i}", hex(a), hex(b)) for i, (a, b) in enumerate(zip(actual, expected.regs)) if a != b]
    check(not changes, name, "Windows vs r6", changes)
    ram = data[state.REGISTERS.size:]
    if ram != expected.memory:
        pos = next(i for i in range(len(ram)) if ram[i] != expected.memory[i])
        raise ValueError((name, "RAM", hex(pos + state.START), ram[pos], expected.memory[pos]))


class WindowsCases(Tests):
    """Apply the same source and initial state to two separately compiled executables."""
    def __init__(self, args, folder, compile_windows):
        super().__init__(args)
        self.folder = folder
        self.compile_windows = compile_windows

    def build(self, name, src, error=None):
        super().build(name, src, error)
        self.exe = self.folder / f"state-{len(self.items)}.exe"
        self.compile_windows(self.exe, src, self.info["compile"].get("error"))

    def verify(self, regs, mem, **checks):
        result = super().verify(regs, mem, **checks)
        compare_state(self.exe, self.name, regs, mem, result)
        return result

    def run_suite(self):
        for suite in (self.pointers, self.widths, self.preservation, self.allocation,
                      self.literals, self.branches, self.sites, self.constraints, self.diagnostics):
            suite()
        return {"sources": len(self.items), "runs": self.count, "rejected": self.rejected}


def machine_trials(args, folder, compile_windows):
    trials = generate(42, 4)["rounds"] + generate(args.seed, args.rounds)["rounds"]
    rng = random.Random(args.seed + 1)
    tests = WindowsCases(args, folder, compile_windows)
    for name, case in trials[0]["cases"].items():
        tests.build(name, source_for(name).read_bytes(), "E04" if "reject" in case else None)
        if "reject" in case:
            continue
        for i, trial in enumerate(trials):
            want = trial["cases"][name]["expect"]
            regs, mem, start, size = parse_state(trial["initial"])
            for reg in range(1, 32):
                if reg not in (5, 6, 7, 8):
                    regs[reg] = rng.getrandbits(64)
            pos = start - state.START
            mem[:pos] = rng.randbytes(pos)
            mem[pos + size:] = rng.randbytes(len(mem) - pos - size)
            expected = execute(tests.code, regs, mem)
            check(expected.status == 0, name, expected.status)
            for key, value in want["registers"].items():
                check(expected.regs[int(key[1:])] == int(value, 0), name, key)
            check(expected.regs[28:30] == [int(s, 0) for s in want["probes"]], name, "probes")
            check(expected.regs[30:32] == [int(want["bindings"][n][1:]) for n in ("a", "b")], name, "bindings")
            expected_mem = mem.copy()
            expected_mem[pos:pos + size] = bytes.fromhex(want["memory"])
            check(expected.memory == expected_mem, name, "RAM")
            compare_state(tests.exe, name, regs, mem, expected, pipe=i == 0)
            tests.count += 1
    return {"sources": len(tests.items), "runs": tests.count, "rejected": tests.rejected}
