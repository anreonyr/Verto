"""Independent structural checks for the generated static ELF64 PIE."""
from struct import unpack_from


def check(condition, *details):
    if not condition:
        raise ValueError(("invalid x86-64 ELF", *details))


def inspect(image):
    def read(fmt, offset):
        return unpack_from("<" + fmt, image, offset)

    check(image[:16] == b"\x7fELF\2\1\1" + bytes(9), "ELF class and endianness")
    kind, machine, version, entry, ph, sh, flags, ehsize, phsize, count, shsize, sections, strings = read(
        "HHIQQQIHHHHHH", 16)
    check((kind, machine, version, flags) == (3, 62, 1, 0), "ET_DYN and EM_X86_64")
    check((ehsize, ph, phsize, count, shsize, sections, strings) == (64, 64, 56, 4, 64, 5, 4), "header tables")
    check(sh % 8 == entry % 16 == 0 and ph + phsize * count < sh and sh + shsize * sections == entry,
          "section header position")
    segments = []
    for k in range(count):
        tag, perm, off, va, pa, size, mem, align = read("IIQQQQQQ", ph + k * phsize)
        check(va == pa == off and size == mem and off + size <= len(image), "segment range", k)
        check(perm & 3 != 3 and align and not (align & (align - 1)), "permissions and alignment", k)
        segments.append((tag, perm, off, size, align))
    headers, load, dynamic, stack = segments
    check(headers == (6, 4, ph, count * phsize, 8), "PT_PHDR")
    check(load == (1, 5, 0, len(image), 4096), "single RX PT_LOAD")
    check(stack == (0x6474e551, 6, 0, 0, 16), "non-executable PT_GNU_STACK")
    check(dynamic == (2, 4, ph + count * phsize, 64, 8), "PT_DYNAMIC")
    tags = [read("QQ", i) for i in range(dynamic[2], dynamic[2] + dynamic[3], 16)]
    check(tags[0] == (0x6ffffffb, 0x8000000) and tags[1][0] == 5 and
          tags[2:] == [(10, 1), (0, 0)], "DF_1_PIE, empty string table, no dependencies")

    table = [read("IIQQQQIIQQ", sh + k * shsize) for k in range(sections)]
    check(table[0] == (0,) * 10, "null section")
    names = table[strings]
    pool = image[names[4]:names[4] + names[5]]
    check(pool == b"\0.text\0.dynamic\0.dynstr\0.shstrtab\0", "NUL-delimited section names")
    by_name = {}
    for name, typ, attributes, address, offset, size, link, info, alignment, stride in table[1:]:
        label = pool[name:pool.index(0, name)].decode("ascii")
        check(size and offset + size <= len(image) and not info and alignment and
              offset % alignment == 0, "section extent or alignment", label)
        check(address == (offset if attributes & 2 else 0), "section address", label)
        by_name[label] = typ, attributes, offset, size, link, alignment, stride
    text_size = len(image) - entry
    check(0 < text_size < 1 << 24 and by_name[".text"] == (1, 6, entry, text_size, 0, 16, 0),
          "executable extent")
    check(by_name[".dynamic"] == (6, 2, dynamic[2], dynamic[3], 3, 8, 16), "dynamic section")
    start = tags[1][1]
    check(start == dynamic[2] + dynamic[3] and by_name[".dynstr"] == (3, 2, start, 1, 0, 1, 0)
          and image[start] == 0, "empty .dynstr")
    check(by_name[".shstrtab"] == (3, 0, start + 1, len(pool), 0, 1, 0)
          and start + 1 + len(pool) <= sh and not any(image[start + 1 + len(pool):sh]), ".shstrtab")
    if image[entry:entry + 3] == b"\x4c\x8d\x35":
        check(read("i", entry + 3)[0] == -7, "RIP-relative code origin")
        mode = "stream"
    else:
        check(image[entry:entry + 7] == b"\x48\x81\xec\x10\x11\0\0", "state stack buffer")
        mode = "state"
    return {"format": "ELF64", "architecture": "x86_64", "bytes": len(image),
            "entry": entry, "text_bytes": text_size, "static_pie": True,
            "executable_stack": False, "dependencies": [], "mode": mode}
