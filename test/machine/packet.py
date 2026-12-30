"""Run the native packet ABI. Only the test variant appends an event stream."""
from dataclasses import dataclass
from hashlib import sha256
from struct import Struct
from tempfile import TemporaryDirectory
from pathlib import Path

from native import SUFFIX, run, save

MASK = (1 << 64) - 1
RW, WINDOW = 0x02000000, 4096
BASE = RW + WINDOW // 2
BANK = Struct("<32Q")
SIZE = BANK.size + WINDOW
EVENT = Struct("<3Q")


@dataclass
class State:
    status: int
    regs: list
    memory: bytes
    trace: list


def events(data):
    for tag, address, value in EVENT.iter_unpack(data):
        mode, width = tag & 255, tag >> 8
        if mode == 0:
            yield dict(register=width, value=value)
        else:
            assert mode in (1, 2) and width in (1, 2, 4, 8)
            yield dict(access="read" if mode == 1 else "write", width=width,
                       address=address, value=value & ((1 << (8 * width)) - 1))


class Programs:
    def __init__(self, root):
        self.root = root
        self.digest = sha256()
        self.images = {}

    def install(self, image, trace=None):
        if image not in self.images:
            stem = str(len(self.images))
            normal = save(self.root / (stem + SUFFIX), image)
            observed = save(self.root / (stem + "-trace" + SUFFIX), trace) if trace else None
            self.images[image] = normal, observed
        return image

    def execute(self, image, regs, memory, *, trace=False):
        normal, observed = self.images[image]
        payload = BANK.pack(*regs) + bytes(memory)
        result = run(normal, payload)
        output = result.stdout
        if len(output) != SIZE or result.stderr or not 0 <= result.returncode <= 255:
            raise ValueError("packet", normal, result.returncode, len(output), result.stderr[:80])
        assert result.returncode == output[80] and BANK.unpack_from(output)[17] == 93
        self.digest.update(payload + bytes([result.returncode]) + output)
        log = []
        if trace:
            trial = run(observed, payload)
            assert trial.returncode == result.returncode and trial.stdout[:SIZE] == output
            log = list(events(trial.stdout[SIZE:]))
        return State(result.returncode, list(BANK.unpack_from(output)), output[BANK.size:], log)


def initial(image):
    regs = [0] * 32
    regs[8] = BASE
    with TemporaryDirectory() as tmp:
        programs = Programs(Path(tmp))
        return programs.execute(programs.install(image), regs, bytes(WINDOW))
