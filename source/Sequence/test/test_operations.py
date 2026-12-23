"""Use the real public interface without building any production consumer."""
from pathlib import Path
from shutil import copy, copytree
from subprocess import PIPE, run
from tempfile import TemporaryDirectory
from support import BUILD, ROOT, execute

# Only the adapter is Verto. The inputs and all expected results are Python.
adapter = """
Main xs => Cat(Rev(xs),Cat(Turn(xs,(64)),(Member(Has(65,xs)),Order(Compare(xs,(0))))))
Member ?Yes => 89
Member ?No => 78
Order ?Same => 61
Order ?Deeper => 60
Order ?Less => 62
"""

with TemporaryDirectory() as tmp:
    base = Path(tmp)
    lib = base / 'Sequence'
    copytree('../source', lib / 'source')
    copy('../Project.vt', lib)
    (base / 'Build.vt').write_text('probe () => ("Client","Main",())\n')
    client = base / 'Client'
    (client / 'source').mkdir(parents=True)
    (client / 'Project.vt').write_text(
        'Main () => (("Main.vt"),"Yes No Same Deeper Less",'
        '(("Sequence","Cat Rev Turn Has Compare")),"Main")\n')
    (client / 'source/Main.vt').write_text(adapter)
    image = base / 'probe.elf'
    image.write_bytes(run([BUILD / 'supply', ROOT / 'tool/seed.elf', base, 'probe', base / 'input'],
                          cwd=ROOT, stdout=PIPE, check=True, timeout=30).stdout)
    for data in (b'', b'A', b'Z', b'BA', b'\x00\xff', bytes(range(256))):
        member = b'Y' if b'A' in data else b'N'
        order = b'<' if not data else b'=' if len(data) == 1 else b'>'
        expected = data[::-1] * 2 + b'@' + member + order
        assert execute(image, data) == expected, data
print('PASS all five Sequence exports against Python byte operations')
