"""Assemble probes that need private evaluator rules in the same scope."""
from pathlib import Path
from tempfile import TemporaryDirectory

from support import ROOT, execute, target


def evaluator_source():
    source = ROOT / 'source'
    units = [source / 'Language/Evaluator/source' / (name + '.vt')
             for name in ('Ordinary', 'Rules')]
    units += [source / 'Library/Table/source/Lookup.vt', source / 'Library/Table/source/Rows.vt',
              source / 'Library/Exact/source/Compare.vt']
    return '\n'.join(unit.read_text() for unit in units)


def probe_context(body, names, expected):
    probe_context_cases(body, names, [(b'', bytes(expected))])


def probe_context_cases(body, names, cases):
    """None expects a failed observation with no partial output."""
    public = 'K V P C Label Anon Yes No Hash Hit Absent Matched Compile Public '
    program = '\n'.join([public + names, body, evaluator_source()])
    with TemporaryDirectory() as tmp:
        image = Path(tmp) / 'context.elf'
        image.write_bytes(execute(target('core'), program.encode()))
        for data, expected in cases:
            result = execute(image, data, reject=expected is None)
            assert result == (b'' if expected is None else expected), (data, expected, result)
