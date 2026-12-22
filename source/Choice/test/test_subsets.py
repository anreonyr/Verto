"""The selectors used for encoding also drive catalog generation."""
from support import execute, target
from transcript import inputs
from test_audit import audit

for goal, mode, selected, omitted in (
        ('onlyAdd', 'add', 'Compiler/Machine/ISA.vt', 'Choice/Sub.vt'),
        ('onlySub', 'sub', 'Choice/Sub.vt', 'Compiler/Machine/ISA.vt')):
    image = target(goal)
    audit(execute(image), mode)
    files = inputs(image.with_suffix('.src'))
    assert selected in files and omitted not in files
    assert f'@/{goal}/Choice/Catalog.vt' in files
