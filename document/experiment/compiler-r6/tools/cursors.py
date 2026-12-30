"""Check address sharing, carries and first faults in the production layout rules."""
import argparse
from pathlib import Path
import subprocess

from common import FLAGS, GUEST, RELEASE, ROOT, compile_file, record, require, run
from legacy import internal_path
from meter import qword


def rules(folder):
    """Use the actual packet, address, name and lookup definitions."""
    def part(rel, begin, end):
        text = (ROOT/'src'/rel).read_text()
        require(text.count(begin) == text.count(end) == 1, 'rule boundary changed', rel)
        return text[text.index(begin):text.index(end)]

    header, tree = (ROOT/'src/Structure/Tree.vt').read_text().split('\n', 1)
    address = (folder/'Address.vt').read_text()
    _, relocate = (folder/'Relocation.vt').read_text().split('\n', 1)
    def suffix(rel, begin):
        text = (ROOT/'src'/rel).read_text()
        require(text.count(begin) == 1, 'rule boundary changed', rel)
        return text[text.index(begin):]

    return ('Yes No Label Jal Beq Bne Bltu Extent Entry Pointer Data Store WriteJump GetCode GetSymbol '
            'Literal TestWord PairFrom Recur Reloc Word RelativeEdge Address WhenNil FarNil WhenNonempty '
            'FarNonempty CheckTag WhenPair Inspect FarPair CheckNil Reject Far ' + header + '\n' + tree
            + (ROOT/'src/Structure/Name.vt').read_text() + (ROOT/'src/Target/Layout/Atoms.vt').read_text()
            + part('Project/Fragment.vt', '\nCodeRange ', '\nText\n')
            + part('Syntax/Token.vt', '\nIncrement\n', '\nRank\n')
            + part('Target/Image/Stream.vt', '\nFileSize ', '\nImage ')
            + suffix('Target/Image/Stream.vt', '\nPlaceCode ')
            + suffix('Target/ISA/RV64I/Packet.vt', '\nWiden\n')
            + address[:address.index('\nSplice ')] + relocate[:relocate.index('\nRelativeWord ')])


# Select suffixes of the real Origin, preserving the two shared reset lists.
# This reaches the final packet without allocating a multi-megabyte file.
FIXTURE = """
AtOffset [a, b, c] => SelectPage [a, b, c, Origin ~]
SelectPage [a, b, c, [lo, mid, hi, reset]]
    => [From [a, lo], From [b, mid], Pages [c, hi], reset]
From
    [a, rest :: [[a : _] : _]] => rest
    [a, [_ : xs]] => From [a, xs]
Pages
    [a, rest :: [[[a, _] : _] : _]] => rest
    [a, [_ : xs]] => Pages [a, xs]
Last ~ => AtOffset [248, 255, 254]
Eight ~ => [1, 2, 3, 4, 5, 6, 7, 8]
Fault [_, [0]] => ~
A ~ => Fault [~, [65]]
B ~ => Fault [~, [66]]
Present [_ : _] => [89]
Finish [pc, _, _] => FileSize [pc]
Target [bytes, _] => bytes
Unpack [pc, _, _] => pc
Late ~ => Unpack Locate [[Entry], ., Last ~, ~, ~]
BadData ~ => Unpack Locate [[[Data, A ~]], ., Origin ~, ~, ~]
LastData ~ => Unpack Locate [[[Data, Eight ~]], ., Last ~, ~, ~]
Partial [_, labels, _] => FirstBits PositionOf [[65], labels]
FirstBits [., * : _] => [1]
Bits
    ~ => ~
    [. : more] => [0 : Bits more]
    [* : more] => [1 : Bits more]
Earliest [_, labels, _] => Bits PositionOf [[65], labels]
Saved [_, labels, _] => Target PositionOf [[65], labels]
Edge [_, _, [[?Recur, _, from] : _]] => Bits from
Fused [_, _, [[?WriteJump, _, _, from] : _]] => Bits from
BranchAt [_, _, [[?Reloc, _, from] : _]] => Bits from
Labels [pc, labels, rows] => Concat [
    FileSize [pc],
    Bits PositionOf [[65], labels],
    Bits PositionOf [[66], labels],
    Bits PositionOf [[67], labels],
    Bits PositionOf [[65], labels]
]
Start ~ => Unpack Locate [[[Data, Eight ~]], ., AtOffset [248, 255, 0], ~, ~]
Reuse start => Concat [
    Finish Continue [[Word], start],
    Edge Continue [[Recur [65]], start],
    Finish Continue [[[Literal, [49]]], start]
]
Continue [rows, start] => PlaceCode [rows, start]
Near lo => Unpack Locate [[[Data, Eight ~]], ., AtOffset [lo, 255, 15], ~, ~]
Layout [ops, start] => LayoutCode [PlaceCode [ops, start], ops, start]
"""


def fixture(folder):
    # Feed Locate's first result directly to Measure. Only independent
    # starts need a fresh position. For Broken use the same terminal
    # shape as a real overflow, with a distinct failing head.
    source = rules(folder)
    if '\nAddresses pc =>' in source:
        return source + FIXTURE + """
PlaceRows [rows, pc] => Snapshot Locate [rows, ., pc, ~, ~]
Snapshot [points, labels, rows] => [AdvanceData points, labels, rows]
Pack [rows, pc] => Continue [rows, [~ : Addresses pc]]
Broken ~ => [~ : RepeatPC A ~]
"""
    return source + FIXTURE + """
PlaceRows [rows, pc] => Locate [rows, ., pc, ~, ~]
Pack [rows, pc] => Continue [rows, pc]
Broken ~ => A ~
"""


def octets(n):
    return n.to_bytes(8, 'little')


def word(n):
    """WordAt uses the low bit of a word index first."""
    return bytes((n >> i) & 1 for i in range(2, 21))


def cases():
    yield 'origin', 'FileSize [Origin ~]', octets(0)
    yield 'empty-data', 'Finish PlaceRows [[[Data, ~]], Last ~]', octets(0xfefff8)
    yield 'virtual-last', 'Target Virtual [Last ~]', octets(0xfffff8)
    for base in (0, 240, 248, 0xfff8, 0x1ffff8, 0xfdfff8, 0xfefff0):
        lo, mid, hi = octets(base)[:3]
        pc = f'AtOffset [{lo}, {mid}, {hi}]'
        yield f'next-{base}', f'FileSize [NextPC [{pc}]]', octets(base+8)
        yield f'data-{base}', f'Finish PlaceRows [[[Data, Eight ~]], {pc}]', octets(base+8)
        yield f'pair-{base}', f'Finish PlaceRows [[Word, Word], {pc}]', octets(base+8)
    yield 'reset-again', 'Finish PlaceRows [[Entry, Extent, Pointer [65]], AtOffset [248, 255, 0]]', octets(65552)
    yield 'shared-after-carry', (
        'Labels PlaceRows [[Label [65], Word, Label [66], Word, Label [67]], AtOffset [248, 255, 0]]'
    ), octets(65536) + word(65528) + word(65532) + word(65536) + word(65528)
    yield 'consecutive-labels', (
        'Labels PlaceRows [[Label [65], Label [66], [Data, Eight ~], Label [67]], AtOffset [248, 0, 0]]'
    ), octets(256) + word(248) + word(248) + word(256) + word(248)
    yield 'two-packet-literal', 'Finish Pack [[[Literal, [65]]], AtOffset [248, 255, 0]]', octets(65544)
    yield 'saved-edge', 'Edge Pack [[Recur [65]], AtOffset [248, 255, 0]]', word(65532)
    yield 'saved-fused', 'Fused Pack [[[Store, 1], Recur [65]], AtOffset [248, 255, 0]]', word(65532)
    yield 'saved-reloc', 'BranchAt Pack [[Reloc [65]], AtOffset [248, 255, 0]]', word(65528)
    yield 'edge-after-literal', 'Edge Pack [[[Literal, [49]], Recur [65]], AtOffset [248, 255, 0]]', word(65548)
    yield 'skipped-then-word', 'Finish Pack [[Recur [65], Word], AtOffset [248, 255, 0]]', octets(65544)
    yield 'old-virtual', 'Saved Pack [[[Label, [65]], Word], Last ~]', octets(0xfffff8)
    yield 'old-word', 'Earliest PlaceRows [[Label [65], Entry, Entry], AtOffset [248, 255, 31]]', word(0x1ffff8)
    yield 'early-label-final-packet', 'Partial PlaceRows [[Label [65], Entry], Last ~]', b'\x01'
    yield 'early-label-bad-data', 'Earliest PlaceRows [[Label [65], [Data, A ~]], Origin ~]', word(0)
    yield 'raw-across-page', (
        'Finish PlaceRows [[[Data, Append [Eight ~, Eight ~]]], AtOffset [248, 255, 0]]'
    ), octets(65544)
    yield 'last-word', 'Bits WordAt [AtOffset [248, 255, 31], *]', word(0x1ffffc)
    yield 'unread-high-bits', 'Target Virtual [AtOffset [0, 0, 32]]', octets(0x210000)
    yield 'skip-high-bits', 'Finish PlaceRows [[Label [65], Entry], AtOffset [0, 0, 32]]', octets(0x200008)
    yield 'unused-key', 'Finish PlaceRows [[[Label : A ~], Entry], Origin ~]', octets(8)
    yield 'unused-pointer', 'Finish PlaceRows [[[Pointer : A ~]], Origin ~]', octets(8)
    yield 'unused-octet', 'Finish PlaceRows [[[Data, [A ~,2,3,4,5,6,7,8]]], Origin ~]', octets(8)
    yield 'unused-data', 'Present PlaceRows [[[Data, A ~]], Last ~]', b'Y'
    yield 'unused-next', 'Present PlaceRows [[Entry, Entry, Entry], Last ~]', b'Y'
    yield 'unused-measured', 'Present Pack [[Word], Last ~]', b'Y'
    yield 'over-edge-unused', 'Present Pack [[Word, Recur [65]], Last ~]', b'Y'
    yield 'over-literal-unused', 'Present Pack [[Word, [Literal, [49]]], Last ~]', b'Y'
    yield 'late-edge-unused', 'Present Continue [[Recur [65]], Late ~]', b'Y'
    yield 'late-literal-unused', 'Present Continue [[[Literal, [49]]], Late ~]', b'Y'

    # The no-successor and exhausted-bit rules each fail on a singleton
    # argument (empty tail). Distinct competing faults end at A or B.
    yield 'fault-a', 'A ~', 65
    yield 'fault-b', 'B ~', 66
    yield 'word-overflow', 'Bits WordAt [AtOffset [0, 0, 32], .]', 0
    yield 'next-overflow', 'FileSize [NextPC [Last ~]]', 0
    yield 'data-overflow', 'Finish PlaceRows [[[Data, Eight ~]], Last ~]', 0
    yield 'word-pair-overflow', 'Finish PlaceRows [[Word, Word], Last ~]', 0
    yield 'row-before-next', 'Finish PlaceRows [[Entry : B ~], Last ~]', 66
    yield 'row-before-data', 'Finish PlaceRows [[[Data, A ~] : B ~], Last ~]', 66
    yield 'data-before-next', 'Finish PlaceRows [[Entry, [Data, A ~]], Last ~]', 65
    yield 'later-data-first', 'Finish PlaceRows [[[Data, A ~], [Data, B ~]], Origin ~]', 66
    yield 'later-data-reversed', 'Finish PlaceRows [[[Data, B ~], [Data, A ~]], Origin ~]', 65
    yield 'raw-tail-first', 'Finish PlaceRows [[[Data, [1,2,3,4,5,6,7,8 : A ~]]], Last ~]', 65
    yield 'data-after-overflow', 'Finish PlaceRows [[Entry, [Data, [1,2,3,4,5,6,7,8 : A ~]]], Last ~]', 65
    yield 'measured-before-tail', 'Finish Pack [[Word, Word : B ~], Last ~]', 0
    yield 'edge-tail-first', 'Finish Pack [[Recur [65], Recur [65] : B ~], Last ~]', 66

    # With Last as a valid starting address the first Word exhausts the
    # cursor. Each following special row must still inspect the next row
    # or key before reading that address. A following ordinary row must
    # observe its input position first. B marks an injected row/key fault.
    for name, op in [('label', '[Label, [65]]'), ('edge', 'Recur [65]'),
                     ('reloc', 'Reloc [65]'), ('fused', '[Store, 1], Recur [65]'),
                     ('test', '[TestWord, [49]]'), ('literal', '[Literal, [49]]'),
                     ('pair', '[PairFrom, [Literal, [49]], 1]'), ('lookahead', '[Store, 1]')]:
        yield f'over-{name}', f'Finish Pack [[Word, {op} : B ~], Last ~]', 66
        # The fixed runtime prefix passed by Machine fits. Supply an
        # already exhausted Locate result as a separate, synthetic input.
        yield f'late-{name}', f'Finish Continue [[{op} : B ~], Late ~]', 66
    yield 'over-literal-key', 'Finish Pack [[Word, [Literal, B ~]], Last ~]', 66
    yield 'over-to-word', 'Finish Pack [[Word, Recur [65], Word : B ~], Last ~]', 0
    yield 'over-to-literal', 'Finish Pack [[Word, [Literal, [49]], Word : B ~], Last ~]', 0
    yield 'late-word', 'Finish Continue [[Word : B ~], Late ~]', 0
    yield 'late-to-word', 'Finish Continue [[Recur [65], Word : B ~], Late ~]', 0
    yield 'late-read', 'Finish Continue [[Recur [65]], Late ~]', 0
    yield 'fault-edge', 'Finish Continue [[Recur [65] : B ~], Broken ~]', 66
    yield 'fault-word', 'Finish Continue [[Word : B ~], Broken ~]', 65
    yield 'fault-literal', 'Finish Continue [[[Literal, B ~]], Broken ~]', 66

    # A malformed Data spine cannot come from the fixed runtime prefix.
    # Inject one anyway to distinguish premature width inspection from
    # the first ordinary row's required address read. LastData uses a
    # complete packet and leaves only the deferred overflow.
    yield 'bad-data-edge', 'Finish Continue [[Recur [65] : B ~], BadData ~]', 66
    yield 'bad-data-label', 'Finish Continue [[[Label, [65]] : B ~], BadData ~]', 66
    yield 'bad-data-literal', 'Finish Continue [[[Literal, B ~]], BadData ~]', 66
    yield 'bad-data-word', 'Finish Continue [[Word : B ~], BadData ~]', 65
    yield 'bad-data-unused', 'Present Continue [[Recur [65]], BadData ~]', b'Y'
    yield 'last-data-literal', 'Finish Continue [[[Literal, B ~]], LastData ~]', 66
    yield 'last-data-label', 'Finish Continue [[[Label, [65]] : B ~], LastData ~]', 66
    yield 'last-data-edge', 'Finish Continue [[Recur [65] : B ~], LastData ~]', 66

    # One prefix crosses a page. Reuse its first result across three layouts.
    yield 'prefix-enter', 'Finish Continue [[Word], Start ~]', octets(65544)
    yield 'prefix-skip-then-enter', 'Finish Continue [[Recur [65], Word], Start ~]', octets(65552)
    yield 'prefix-literal-enter', 'Finish Continue [[[Literal, [49]], Word], Start ~]', octets(65560)
    yield 'prefix-label', 'Saved Continue [[[Label, [65]], Word], Start ~]', octets(131072)
    yield 'prefix-edge', 'Edge Continue [[Recur [65]], Start ~]', word(65540)
    yield 'prefix-shared', 'Reuse Start ~', octets(65544) + word(65540) + octets(65552)
    # At 0xffff0 the fused edge fits. At 0xffff8 its end is on page 16.
    # Widen then emits Store, Recur, Address and rebases the following label.
    fused = '[[Store, 1], Recur [65], [Label, [65]]]'
    yield 'short-end', f'Finish Layout [{fused}, Near 232]', octets(0xffff8)
    yield 'short-label', f'Saved Layout [{fused}, Near 232]', octets(0x10fff8)
    yield 'wide-end', f'Finish Layout [{fused}, Near 240]', octets(0x100010)
    yield 'wide-label', f'Saved Layout [{fused}, Near 240]', octets(0x110010)
    yield 'last-data-word', 'Finish Continue [[Word : B ~], LastData ~]', 0
    yield 'last-data-edge-word', 'Finish Continue [[Recur [65], Word : B ~], LastData ~]', 0
    yield 'bad-data-edge-word', 'Finish Continue [[Recur [65], Word : B ~], BadData ~]', 65
    yield 'bad-data-edge-label', 'Finish Continue [[Recur [65], [Label, [65]] : B ~], BadData ~]', 66
    yield 'bad-data-before-early', 'Present Continue [[Recur [65], Recur [65], Recur [65]], BadData ~]', b'Y'


def verify(out, compiler=RELEASE, vm=GUEST, prior=None):
    out.mkdir(parents=True, exist_ok=True)
    folder = prior or ROOT/'src/Target/Image'
    src, elf, probe = out/'Cursor.vt', out/'Cursor.elf', out/'marker-path'
    tests = list(cases())
    arms = ''.join(f'Main [{i}] => {expr}\n' for i, (_, expr, _) in enumerate(tests))
    src.write_text(fixture(folder) + arms, encoding='ascii')
    build = compile_file(compiler, src, elf, vm=vm)
    del build['seconds']
    subprocess.run(['gcc', *FLAGS, '-DMARKER_PATH', ROOT/'tools/Guest.c', '-o', probe], check=True)
    image = elf.read_bytes()
    pool, nil = qword(image, 216), qword(image, 208)
    report = dict(build=build, cases={})
    for i, (name, _, expected) in enumerate(tests):
        success = isinstance(expected, bytes)
        data = bytes([i])
        result, stats = run(elf, data, vm=vm, status=int(not success), expect=expected if success else b'')
        row = report['cases'][name] = dict(selector=i, result=result.hex(), guest=stats)
        if not success:
            path = internal_path(probe, elf, data, stats)
            if expected:
                require(path[-1] == pool + 256*expected, name, path, expected)
            else:
                require(path[1:] == [nil, 0, 0, 0], name, path)
            row.update(path=path, expected=expected)
    record(out/'result.json', report)
    print('PASS', len(tests), 'cursor cases, including',
          sum(isinstance(v, int) for _, _, v in tests), 'failure paths')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--compiler', type=Path, default=RELEASE)
    parser.add_argument('--vm', type=Path, default=GUEST)
    parser.add_argument('--prior', type=Path, help='folder holding R5 Address.vt and Relocation.vt')
    args = parser.parse_args()
    verify(args.out, args.compiler, args.vm, args.prior)
