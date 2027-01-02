"""Build native test variants from a temporary copy of the source tree."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from host import COMPILER, HOST, WINDOWS, OUT, SUFFIX, project, save

TRACER = OUT / ("observe" + SUFFIX)
OBSERVED = OUT / ("observed-compiler" + SUFFIX)
SYSTEM = "System/Windows" if HOST == WINDOWS else "System/Linux"


def prepare(root):
    shutil.copy("Build.vt", root)
    for folder in ("Compiler", "Sequence", "Process"):
        shutil.copytree(folder, root / folder)


def compiler(root, file, body):
    prepare(root)
    target = root / file
    if not target.is_file():
        raise ValueError("missing target", target)
    target.write_bytes(body)
    return build(root)


def build(root, driver=COMPILER, goal=HOST):
    image = project(driver, goal, root)[0]
    return save(root / ("compiler" + SUFFIX), image)


def replace(path, old, new):
    text = path.read_text(encoding="utf8")
    if text.count(old) != 1:
        raise ValueError("expected one occurrence", path, old)
    path.write_bytes(text.replace(old, new).encode())


def observe(root):
    prepare(root)
    instrument(root)
    save(TRACER, project(COMPILER, HOST, root)[0])
    save(OBSERVED, project(TRACER, HOST)[0])


def instrument(root):
    base = root / "Compiler/Target"
    isa = base / "ISA/X64"
    abi = base / "ABI/X64"
    services = base / SYSTEM
    # Extend test-only instances using the existing project vocabulary.
    replace(isa / "Project.vt", '"Assembly.vt",', '"Assembly.vt", "Observe.vt", "Trace.vt",')
    shutil.copy("test/runtime/Observe.vt", isa)
    shutil.copy("test/machine/Trace.vt", isa)
    replace(isa / "Project.vt", ' Abort AddByte', ' ClaimedSlot FromFrontier FromFree Release Scan LivingSlot '
            'GrowRegion AllocationFailure InputNext OpenDelay RestoreDelay InspectValue CurrentLimit '
            'SlotReady DistinctSlot SkipForce SkipPublish SkipInspect EndPath StopProcess Abort AddByte')
    replace(isa / "Project.vt", "StackBound StackOffset", "SpillAddress StackBound StackOffset")
    replace(isa / "Stream/Control.vt", "[[Label : key]]", "[[Label : key] : Observe key]")
    replace(isa / "Stream/Control.vt", "    [?Request : service]",
            "    [?Request, ?StopProcess, done] => Append [FinishTrace done, SelectService [StopProcess, done]]\n"
            "    [?Request : service]")
    stream = services / "Stream.vt"
    stop = "StopWindows" if HOST == WINDOWS else "StopLinux"
    replace(stream, "=> " + stop + " Branch [succeeded, (........), (*.......)]",
            "=> Append [Report ~, " + stop + " Branch [succeeded, (........), (*.......)]]")
    if HOST == WINDOWS:
        report = """
Report ~ => [
    ImmediateD [Rcx, [(..*.****), (********), (********), (********)]], WindowsCall [GetStdHandle],
    MoveQ [Rcx, Rax], Effective [Rdx, DirectAt [R15, [(........), (*...*...), (........), (.*......)]]],
    ImmediateD [R8, [(......**), (........), (........), (........)]], ClearQ [Rax], StoreQ [Rax, PointerAt [Rsp, (.....*..)]],
    Effective [R9, PointerAt [Rsp, (...*.*..)]], WindowsCall [WriteFile]
]
"""
    else:
        report = """
Report ~ => Append [[
    ImmediateD [Rdi, [(.*......), (........), (........), (........)]], Effective [Rsi, DirectAt [R15, [(........), (*...*...), (........), (.*......)]]],
    ImmediateD [Rdx, [(......**), (........), (........), (........)]]
], LinuxCall SysWrite]
"""
        replace(services / "Process.vt", "[(....*...), (*...*...), (........), (........)]", "[(........), (*..**...), (........), (........)]")
    with stream.open("ab") as file:
        file.write(report.encode())
    replace(isa / "State/Build.vt", "ReadStatePacket ~,",
            "ReadStatePacket ~, [Effective [R11, DirectAt [Rbx, [(........), (*...*...), (........), (........)]]]],")
    replace(isa / "State/Selection.vt", "Append [SelectState [row, t, index], StateRows",
            "Concat [SelectState [row, t, index], TraceRow row, StateRows")
    replace(abi / "Packet.vt", "ImmediateD [count, StateBytes ~],\n    Label [SendState]",
            "MoveQ [count, R11], SubtractQ [count, Rbx],\n    Label [SendState]")
    replace(abi / "Project.vt", "SubtractDword Suspend", "SubtractDword SubtractQ Suspend")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        observe(Path(tmp))
