"""Read the generated PE32+ structures independently, using only the standard library."""
from struct import unpack_from


def check(condition, *where):
    if not condition:
        raise ValueError(("invalid Windows image", *where))


def inspect(image):
    def fields(fmt, offset):
        return unpack_from("<" + fmt, image, offset)

    def dword(offset):
        return fields("I", offset)[0]

    def qword(offset):
        return fields("Q", offset)[0]

    def string(offset):
        return image[offset:image.index(0, offset)].decode("ascii")

    check(image[:2] == b"MZ", "DOS signature")
    coff = dword(60)
    check(image[coff:coff + 4] == b"PE\0\0", "PE signature")
    machine, count, stamp, symbols, entries, length, flags = fields("HHIIIHH", coff + 4)
    check((machine, count, stamp, symbols, entries, length, flags) ==
          (0x8664, 2, 0, 0, 0, 240, 0x22), "COFF")
    header = coff + 24
    check(fields("H", header) == (0x20b,), "PE32+")
    image_base = qword(header + 24)
    page, block = fields("II", header + 32)
    check(image_base == 0x140000000 and (page, block) == (4096, 512), "alignment")
    check(fields("HH", header + 68) == (3, 0x8160), "console, NX and ASLR")
    check(dword(header + 60) == block and dword(header + 108) == 16, "table sizes")
    sections = {}
    end = block
    for i in range(count):
        record = header + length + 40 * i
        name = string(record)
        size, rva, padded, raw = fields("IIII", record + 8)
        check(raw == end and rva == (i + 1) * page, name, "offset")
        check(0 < size <= padded and padded == (size + block - 1) // block * block, name, "padding")
        check(not any(image[raw + size:raw + padded]), name, "nonzero padding")
        sections[name] = (raw, rva, size, padded, dword(record + 36))
        end = raw + padded
    check(end == len(image), "trailing or missing bytes")
    data, data_rva, data_size, data_raw, data_flags = sections[".rdata"]
    code, code_rva, code_size, code_raw, code_flags = sections[".text"]
    check((data_flags, code_flags) == (0x40000040, 0x60000020), "section permissions")
    check(fields("III", header + 4) == (code_raw, data_raw, 0), "code and data sizes")
    check(fields("II", header + 16) == (code_rva, code_rva), "entry point")
    check(code_size < 1 << 24 and dword(header + 56) ==
          code_rva + (code_size + page - 1) // page * page, "image size")

    def offset(rva, size=1):
        check(data_rva <= rva and rva + size <= data_rva + data_size, "data RVA", hex(rva))
        return data + rva - data_rva

    def directory(index, size):
        rva, actual = fields("II", header + 112 + 8 * index)
        check(size == actual, "directory", index, actual)
        return offset(rva, size)

    imports = directory(1, 40)
    lookup, timestamp, chain, dll, iat = fields("IIIII", imports)
    check(timestamp == chain == 0 and not any(image[imports + 20:imports + 40]), "import terminator")
    check(string(offset(dll)) == "KERNEL32.dll", "DLL")
    table = directory(12, 184)
    check(table == offset(iat) and image[table:table + 184] ==
          image[offset(lookup, 184):offset(lookup) + 184], "import tables")
    services = [string(offset(qword(table + 8 * n)) + 2) for n in range(22)]
    check(qword(table + 176) == 0 and services ==
          ["GetStdHandle", "ReadFile", "WriteFile", "GetLastError", "VirtualAlloc", "ExitProcess",
          "CreateTimerQueueTimer", "GetCommandLineW", "GetModuleFileNameW", "WideCharToMultiByte",
          "MultiByteToWideChar", "VirtualFree", "VirtualProtect", "FlushInstructionCache",
          "CreateFileW", "GetFileAttributesW", "CreateDirectoryW", "CloseHandle",
          "MoveFileExW", "DeleteFileW", "GetCurrentProcessId", "GetFileType"], "imports")
    reloc = directory(5, 12)
    base, span, fixup, pad = fields("IIHH", reloc)
    check(base == data_rva and span == 12 and fixup >> 12 == 10 and pad == 0, "DIR64")
    anchor = base + (fixup & 0xfff)
    check(qword(offset(anchor, 8)) == image_base + code_rva, "relocated text anchor")

    first, last, unwind = fields("III", directory(3, 12))
    check(first == code_rva and last == code_rva + code_size, "RUNTIME_FUNCTION bounds")
    info = offset(unwind, 24)
    version, prologue, slots, frame = fields("BBBB", info)
    check((version, slots, frame) == (1, 10, 0), "UNWIND_INFO")
    # Read each unwind code backwards and reconstruct the actual pushes.
    alloc_end, op, words = fields("BBH", info + 4)
    check(alloc_end == prologue and op == 1 and 8 * words == 392, "stack allocation")
    saved = set()
    cursor = code
    for j in reversed(range(8)):
        end, action = fields("BB", info + 8 + 2 * j)
        reg = action >> 4
        push = (b"\x41" if reg >= 8 else b"") + bytes([0x50 + (reg & 7)])
        check(action & 15 == 0 and image[cursor:code + end] == push, "push", reg)
        saved.add(reg)
        cursor = code + end
    check(saved == {3, 5, 6, 7, 12, 13, 14, 15}, "nonvolatile register set")
    check(image[cursor:code + prologue] == b"\x48\x81\xec" + (words * 8).to_bytes(4, "little"),
          "SUB RSP")
    load = code + prologue
    check(image[load:load + 3] == b"\x4c\x8b\x35" and
          code_rva + prologue + 7 + fields("i", load + 3)[0] == anchor, "RIP-relative anchor")
    return {"bytes": len(image), "text_bytes": code_size, "imports": services,
            "architecture": "AMD64", "format": "PE32+", "unwind_bytes": 4 + slots * 2}
