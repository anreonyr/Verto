"""Optional independent assembly check using the LLVM C API, in a short-lived process."""
import ctypes as c
import ctypes.util


def assemble(xlen, source, library=None):
    name = library or ctypes.util.find_library("LLVM-19")
    if not name:
        raise RuntimeError("Pass the path of libLLVM-19 as the first argument.")
    llvm = c.CDLL(name)
    ptr, string, number = c.c_void_p, c.c_char_p, c.c_int

    def api(name, result, *args):
        f = getattr(llvm, "LLVM" + name)
        f.restype, f.argtypes = result, args
        return f

    for part in ["TargetInfo", "Target", "TargetMC", "AsmPrinter", "AsmParser"]:
        api("InitializeRISCV" + part, None)()
    triple = f"riscv{xlen}-unknown-elf".encode()
    target, error, buf = ptr(), string(), ptr()
    get_target = api("GetTargetFromTriple", number, string, ptr, ptr)
    if get_target(triple, c.byref(target), c.byref(error)):
        raise RuntimeError(error.value)
    machine = api("CreateTargetMachine", ptr, ptr, string, string, string, number, number, number)(
        target, triple, f"generic-rv{xlen}".encode(), b"-c,-relax", 0, 0, 0)
    if not machine:
        raise RuntimeError("Missing LLVM target machine")
    module = api("ModuleCreateWithName", ptr, string)(b"check")
    api("SetTarget", None, ptr, string)(module, triple)
    asm = (".text\n.option norvc\n.option norelax\n" + source + "\n").encode()
    api("SetModuleInlineAsm2", None, ptr, string, c.c_size_t)(module, asm, len(asm))
    emit = api("TargetMachineEmitToMemoryBuffer", number, ptr, ptr, number, ptr, ptr)
    if emit(machine, module, 1, c.byref(error), c.byref(buf)):
        raise RuntimeError(error.value)
    obj = api("CreateObjectFile", ptr, ptr)(buf)
    sections = api("GetSections", ptr, ptr)(obj)
    result = None
    while not api("IsSectionIteratorAtEnd", number, ptr, ptr)(obj, sections):
        if api("GetSectionName", string, ptr)(sections) == b".text":
            size = api("GetSectionSize", c.c_uint64, ptr)(sections)
            result = c.string_at(api("GetSectionContents", ptr, ptr)(sections), size)
            break
        api("MoveToNextSection", None, ptr)(sections)
    for what, handle in [("SectionIterator", sections), ("ObjectFile", obj),
                         ("Module", module), ("TargetMachine", machine)]:
        api("Dispose" + what, None, ptr)(handle)
    if result is None:
        raise RuntimeError("Missing .text")
    return result
