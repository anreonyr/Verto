set -eu
for goal in onlyAdd onlySub; do
    sh tool/build.sh build/core.elf "$goal" "build/$goal"
    build/run "build/$goal.elf" </dev/null >"build/$goal.bin"
    mode=$(printf %s "${goal#only}" | tr A-Z a-z)
    (cd test/choice && python3 -u audit.py "../../build/$goal.bin" "$mode")
done
python3 - <<'PYTHON'
import sys
sys.path.insert(0, 'test')
from transcript import inputs
for goal, selected, omitted in [('onlyAdd', 'Machine/ISA.vt', 'Choice/Sub.vt'),
                                  ('onlySub', 'Choice/Sub.vt', 'Machine/ISA.vt')]:
    files = inputs(f'build/{goal}.src')
    assert selected in files and omitted not in files
    assert f'{goal}/Choice/Catalog.vt' in files
PYTHON
