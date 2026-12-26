"""The selectors used for encoding also drive catalog generation."""
from support import execute, target
from transcript import inputs
from catalog import audit

for goal, mode, selected, omitted in (
        ('onlyAdd', 'add', 'Language/Compiler/Machine/ISA.vt', 'RV64I/Choice/Sub.vt'),
        ('onlySub', 'sub', 'RV64I/Choice/Sub.vt', 'Language/Compiler/Machine/ISA.vt')):
    image = target(goal)
    audit(execute(image), mode)
    files = inputs(image.with_suffix('.src'))
    assert selected in files and omitted not in files
    assert f'@/{goal}/Choice/Catalog.vt' in files
