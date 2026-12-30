"""Run the existing machine suite through all three Linux x64 hosted compilers."""
from pathlib import Path
from struct import Struct
import tempfile

from machine.states import Tests, check
from targets import BUILD, RV, LINUX, WINDOWS, binary, execute


BANK = Struct("<32Q")


class Compatibility(Tests):
    def __init__(self, folder):
        super().__init__(self.compile_source)
        self.linux = folder / "program"
        self.windows = folder / "program.exe"

    def compile_source(self, source, error):
        outputs = {}
        for target in (RV, LINUX, WINDOWS):
            compiler = binary(LINUX, target)
            status, image = execute(LINUX, compiler, source)
            if error:
                check((status, image) == (1, b""), self.name, target, status, len(image))
                status, diagnostic = execute(LINUX, compiler, b"\x02" + source)
                check(status == 0 and diagnostic.startswith(error.encode() + b" "),
                      self.name, target, error, diagnostic[:80])
            else:
                check(status == 0 and image, self.name, target, status)
                outputs[target] = image
        if error:
            return b""
        self.linux.write_bytes(outputs[LINUX])
        self.linux.chmod(0o755)
        self.windows.write_bytes(outputs[WINDOWS])
        return outputs[RV]

    def verify(self, regs, mem, **options):
        packet = BANK.pack(*regs) + bytes(mem)
        result = super().verify(regs, mem, **options)
        expected = result.status, BANK.pack(*result.regs) + result.memory
        for host, program in ((LINUX, self.linux), (WINDOWS, self.windows)):
            actual = execute(host, program, packet)
            check(actual == expected, self.name, host, self.count, actual[0], result.status)
        return result


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=BUILD) as temp:
        suite = Compatibility(Path(temp))
        for run in (suite.pointers, suite.widths, suite.preservation, suite.allocation,
                    suite.literals, suite.branches, suite.sites, suite.constraints, suite.diagnostics):
            run()
        print("PASS all three targets", len(suite.items), "sources", suite.count,
              "full states per x64 system", suite.rejected, "rejections per target")
