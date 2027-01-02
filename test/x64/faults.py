"""Exercise Win64 failure paths in actual native processes."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from native import run
from runtime import variant
from host import execute, save


def build(root):
    variant.prepare(root)
    services = root / "Compiler/Target/System/Windows"
    shutil.copy("test/runtime/Memory/Faults.vt", services)
    variant.replace(services / "Project.vt", '"Memory.vt",', '"Faults.vt", "Memory.vt",')
    variant.replace(services / "Project.vt", 'ShiftLeft StateEof', 'SkipIf ShiftLeft StateEof')
    process = services / "Process.vt"
    variant.replace(process, 'WindowsHandles ~ => [',
                    'WindowsHandles ~ => Append [AcquireHandles ~, ReadSelector ~]\nAcquireHandles ~ => [')
    variant.replace(process, 'TransferFile [service, handle] => [',
                    'TransferFile [service, handle] => Concat [OfferLimit service, [')
    variant.replace(process, 'WindowsCall [service],\n    MoveD', 'WindowsCall [service]], Reported service, [\n    MoveD')
    variant.replace(process, 'CompareByte [Rax, (........)]\n]', 'CompareByte [Rax, (........)]\n]]')
    variant.replace(services / "Memory.vt", 'WindowsCall [VirtualAlloc],\n    CompareByte [Rax, (........)]',
                    'WindowsCall [VirtualAlloc] : Append [AllocationResult ~, [CompareByte [Rax, (........)]]]')
    return variant.build(root)


def verify():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        compiler = build(root)
        echo = save(root / "echo.exe", execute(compiler, b"\nMain x => x\n"))
        state = save(root / "state.exe", execute(compiler, Path("test/machine/Compare.vt").read_bytes()))
        data = bytes(range(256)) * 129
        assert execute(echo, b"\0" + data) == data
        assert execute(echo, b"\x09" + data[:513]) == data[:513]
        for n in (*range(1, 9), 10):
            p = run(echo, bytes([n]) + data)
            assert (p.returncode, p.stdout) == (1, b""), (n, p.returncode, len(p.stdout))
        packet = bytearray(4352)
        packet[64:72] = (0x02000800).to_bytes(8, "little")
        expected = execute(state, b"\0" + packet)
        assert len(expected) == 4352 and execute(state, b"\x09" + packet) == expected
        for n in (1, 5, 6, 7, 8, 10):
            p = run(state, bytes([n]) + packet)
            assert (p.returncode, p.stdout) == (1, b""), (n, p.returncode, len(p.stdout))
    print("PASS native Win64 allocation denials, short transfers and invalid replies")
