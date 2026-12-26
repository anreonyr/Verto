"""Check the same Core cases in the interpreter and the generated RV64I program."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

from support import BUILD, target

assert __debug__

def execute(image, data, reject=False):
    p = run([BUILD / 'run', image], input=data, capture_output=True, timeout=180)
    assert p.returncode == int(reject) and (not reject or not p.stdout), (
        image, data[:200], p.stdout[:60], p.stderr[-500:])
    return p.stdout

def inspect(cases, helper, interpreter):
    row = '(' + ','.join(expr for expr, _ in cases) + ')' if cases else '~'
    src = ('Main ~ => ' + row + '\n' + helper).encode()
    expected = bytes(want for _, want in cases)
    with TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'suite.elf'
        exe.write_bytes(execute(target('core'), b'\n' + src))
        actual = execute(exe, b'')
    interpreted = bytes(map(int, execute(interpreter, src).splitlines()))
    for results in (actual, interpreted):
        assert len(results) == len(cases), (len(results), len(cases))
        assert results == expected, [(expr, got, want) for (expr, want), got in zip(cases, results) if got != want][:10]
    return len(cases)
