"""Cross the wire in both directions with plain eight-element lists."""
from pathlib import Path
from tempfile import TemporaryDirectory

from host import COMPILER, SUFFIX, execute, save
from native import run


def octet(n):
    return '(' + format(n, '08b')[::-1].translate(str.maketrans('01', '.*')) + ')'


def main():
    with TemporaryDirectory() as tmp:
        image = Path(tmp) / ('octets' + SUFFIX)

        def program(src):
            return execute(COMPILER, ('\n' + src + '\n').encode())

        def check(src, data, expected):
            p = run(save(image, program(src)), data)
            assert (p.returncode, p.stdout, p.stderr) == (int(expected is None), expected or b'', b''), (src[:80], p.returncode, p.stdout[:32])

        data = bytes(range(256))
        check('Main _ => [' + ','.join(map(octet, data)) + ']', b'', data)
        check('Main xs => xs', data * 4096, data * 4096)
        check("""Main
    ~ => ~
    [[a,b,c,d,e,f,g,h] : more] => [[h,g,f,e,d,c,b,a] : Main more]""",
              data, bytes(int(format(x, '08b')[::-1], 2) for x in data))
        assert program('Main _ => "A"') == program("Main _ => ['A']") == program("Main _ => [(*.....*.)]")
        check("""Main [[a : t]] => Test [[a : t], 'A']
Test [x, x] => "YES"
Test _ => "NO" """, b'A', b'YES')
        check("""Main [[a : t]] => Test [a : t]
Test 'A' => "YES"
Test _ => "NO" """, b'Z', b'NO')
        # The same failing tail must be reached only after a matching bit.
        for bit, expected in [('.', b'N'), ('*', None)]:
            check(f"""Main _ => Select [{bit} : Fail ~]
Select 'A' => "Y"
Select _ => "N"
Fail [_] => ~""", b'', expected)
        for invalid in ['~', '.', '*', '(.......)', '(.........)', '[.,.,.,.,.,.,.,~]', '[.,.,.,.,.,.,.,. : *]', '[. : Fail ~]']:
            check("Main _ => ['X', " + invalid + "]\nFail [_] => ~", b'', None)
        for spelling in ('0', '00', '5', '05', '-1', '255', '256', '18446744073709551615'):
            for row in ('Main _ => [' + spelling + ']', 'Main [' + spelling + '] => ~'):
                result = run(COMPILER, ('\n' + row + '\n').encode())
                assert (result.returncode, result.stdout) == (1, b''), row
        check("Main x => Echo2 x\nEcho2 x => x", b'2', b'2')
    print("PASS 256 closed octets, 1 MiB echo, structural reversal, ordered failures and decimal rejection")


if __name__ == '__main__':
    main()
