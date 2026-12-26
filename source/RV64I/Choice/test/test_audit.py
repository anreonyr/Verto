"""Check the graph emitted by the Verto rules against independent word search."""
from catalog import audit
from instructions import compile_input
from notation import check_notation
from support import target
from transcript import inputs

if __name__ == '__main__':
    audit(compile_input('audit.elf', ''), 'both')
    files = inputs(target('audit').with_suffix('.src'))
    assert {key for key in files if key.startswith('Language/Compiler/')} == {
        'Language/Compiler/Machine/Fields.vt', 'Language/Compiler/Machine/ISA.vt',
    }
    catalog = files['@/audit/Choice/Catalog.vt']
    check_notation('Catalog.vt', catalog)
    assert catalog == b'Catalog () => (Plus,Sub)\n'
    print('PASS generated native operation catalog')
