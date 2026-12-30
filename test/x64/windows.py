#!/usr/bin/env python3
"""Run the generated PE32+ code under Unicorn with six simulated services.

Use only with local test builds. Set WINE for a second PE implementation
when running the compiler matrix.
"""
from struct import pack, unpack_from
import sys

try:
    import unicorn as uc
    import unicorn.x86_const as x86
except ImportError:
    sys.exit("Install unicorn==2.1.4 to run the optional service checks")

from . import pe


def check(ok, *info):
    if not ok:
        raise ValueError(info)


# Pick independent high addresses. None is the linker's preferred image base.
IMAGE = 0x7ff210000000
SERVICES = 0x7ffa00000000
STACK = 0x200000000
STORAGE = 0x1800000000
INPUT = 0x100000003
OUTPUT = 0x200000005
PAGE = 4096
VOLATILE = (x86.UC_X86_REG_RCX, x86.UC_X86_REG_RDX, x86.UC_X86_REG_R8,
            x86.UC_X86_REG_R9, x86.UC_X86_REG_R10, x86.UC_X86_REG_R11)


class WindowsFixture:
    """Use actual machine instructions between deterministic call completions."""
    def __init__(self, image, data, *, limit=4096, eof=0, fault=None, deny=0):
        self.vm = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_64)
        self.data = memoryview(data)
        self.output = bytearray()
        self.limit, self.eof, self.fault, self.deny = limit, eof, fault, deny
        self.error = 0
        self.status = None
        self.calls = []
        self.allocations = []
        self.accesses = []
        self.install(image)

    def install(self, image):
        vm = self.vm
        services = pe.inspect(image)["imports"]
        opt = unpack_from("<I", image, 60)[0] + 24
        entry = unpack_from("<I", image, opt + 16)[0]
        preferred = unpack_from("<Q", image, opt + 24)[0]
        self.start = IMAGE + entry
        sections = opt + 240
        for n in range(2):
            _, rva, size, offset = unpack_from("<IIII", image, sections + n * 40 + 8)
            vm.mem_map(IMAGE + rva, (size + PAGE - 1) // PAGE * PAGE,
                       uc.UC_PROT_READ | (uc.UC_PROT_EXEC if n else 0))
            vm.mem_write(IMAGE + rva, image[offset:offset + size])
        directory = opt + 112
        reloc = unpack_from("<I", image, directory + 5 * 8)[0]
        page, _, fixup, _ = unpack_from("<IIHH", vm.mem_read(IMAGE + reloc, 12))
        at = IMAGE + page + (fixup & 0xfff)
        old = int.from_bytes(vm.mem_read(at, 8), "little")
        vm.mem_write(at, pack("<Q", old + IMAGE - preferred))
        iat = unpack_from("<I", image, directory + 12 * 8)[0]
        self.lookup = {}
        vm.mem_map(SERVICES, PAGE, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        for index, name in enumerate(services):
            address = SERVICES + 16 * index
            self.lookup[address] = name
            vm.mem_write(address, b"\xc3")  # RET to the address pushed by the Win64 CALL
            vm.mem_write(IMAGE + iat + index * 8, pack("<Q", address))
        self.hook = vm.hook_add(uc.UC_HOOK_CODE, self.service, begin=SERVICES, end=SERVICES + PAGE - 1)
        vm.mem_map(STACK, PAGE, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        vm.reg_write(x86.UC_X86_REG_RSP, STACK + PAGE - 8)

    def allocate(self, address, size, mode, protection):
        check(protection == 4 and size % PAGE == 0, "PAGE_READWRITE", size, protection)
        self.allocations.append((address, size, mode))
        if self.deny == len(self.allocations):
            return 0
        if mode == 0x2000:
            check(not address and size == 1 << 33, "reserve")
            return STORAGE
        if mode == 0x3000:
            check(not address and size == 2 * PAGE, "state allocation")
            address = STORAGE
            ram = address + 256
            self.memory_hook = self.vm.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, self.access,
                             begin=ram, end=ram + 4096 - 1)
        else:
            check(mode == 0x1000 and STORAGE <= address < STORAGE + (1 << 33), "commit")
        self.vm.mem_map(address, size, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        return address

    def access(self, vm, kind, address, width, value, user):
        offset = address - STORAGE - 256 - 4096 // 2
        self.accesses.append(("read" if kind == uc.UC_MEM_READ else "write", offset, width))

    def transfer(self, name, handle, buffer, offered, count, stack):
        read = name == "ReadFile"
        check(handle == (INPUT if read else OUTPUT) and 0 < offered <= 4352 + 1, "handle or offer")
        check(count == stack + 48 and self.vm.mem_read(count, 4) == bytes(4), "count argument")
        check(self.vm.mem_read(stack + 40, 8) == bytes(8), "OVERLAPPED must be NULL")
        if self.fault == name:
            self.error = 5
            return 0
        if self.fault == name + "-large":
            transferred = offered + 1
        elif self.fault == name + "-zero":
            transferred = 0
        elif read and not self.data and self.eof:
            self.error = self.eof
            return 0
        elif read:
            transferred = min(offered, self.limit, len(self.data))
            if transferred:
                self.vm.mem_write(buffer, bytes(self.data[:transferred]))
            self.data = self.data[transferred:]
        else:
            transferred = min(offered, self.limit)
            self.output.extend(self.vm.mem_read(buffer, transferred))
        self.vm.mem_write(count, pack("<I", transferred))
        return 1

    def service(self, vm, address, size, user):
        name = self.lookup[address]
        self.calls.append(name)
        stack = vm.reg_read(x86.UC_X86_REG_RSP)
        check(stack == STACK + PAGE - 8 - 64 - 392 - 8 and stack % 16 == 8, "Win64 stack", name, hex(stack))
        args = [vm.reg_read(r) for r in VOLATILE[:4]]
        if name == "ExitProcess":
            self.status = args[0]
            vm.emu_stop()
            return
        if name == "GetStdHandle":
            result = {0xfffffff6: INPUT, 0xfffffff5: OUTPUT}[args[0]]
        elif name == "VirtualAlloc":
            result = self.allocate(*args)
        elif name == "GetLastError":
            result = self.error
        else:
            result = self.transfer(name, *args, stack)
        # A conforming API may overwrite all shadow space and volatile
        # integer registers. BOOL and DWORD only define the low 32 bits.
        vm.mem_write(stack + 8, b"\xa5" * 32)
        for reg in VOLATILE:
            vm.reg_write(reg, 0xdeaddeaddeaddead)
        if name in ("ReadFile", "WriteFile", "GetLastError"):
            result |= 0xbeef << 48
        vm.reg_write(x86.UC_X86_REG_RAX, result)

    def run(self):
        try:
            self.vm.emu_start(self.start, 0, timeout=900_000_000)
            check(self.status is not None, "PE did not exit")
            return self.status, bytes(self.output)
        finally:
            self.vm.hook_del(self.hook)
            if hasattr(self, "memory_hook"):
                self.vm.hook_del(self.memory_hook)

    def expect(self, status, output):
        self.run()
        check((self.status, self.output) == (status, output), "service outcome",
              self.status, status, len(self.output), len(output), self.calls[-6:])
        return self
