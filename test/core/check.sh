set -eu
mkdir -p build
compile() { build/run build/core.elf <"build/$1.vt" >"build/$1.elf"; }
( xargs <test/core/tests/protocol.names; cat test/core/tests/frames.vt test/core/tests/check.vt ) >build/frames.vt
sed 's/A Fail 41/A Fail 99/' build/frames.vt >build/bad.vt
for case in frames bad; do
    compile "$case"
    build/run "build/$case.elf" </dev/null >"build/$case.result"
    cat "build/$case.result"
done
printf 'Accepted\nStillInUse 41\n' >build/frames.expected
printf 'WrongTicket 41\n' >build/bad.expected
cmp build/frames.expected build/frames.result
cmp build/bad.expected build/bad.result
cp test/core/tests/echo.vt build/echo.vt
compile echo
printf 'abc\000\377' | build/run build/echo.elf >build/echo.result
printf '\377\000cba' >build/echo.expected
cmp build/echo.expected build/echo.result
printf '\nMain input => (65,10)\n' >build/one.vt
compile one
build/run build/one.elf </dev/null >build/one.result
printf 'A\n' >build/one.expected
cmp build/one.result build/one.expected
printf '\nMain (0) => ()\n' >build/reject.vt
compile reject
rc=0
build/run build/reject.elf </dev/null >build/reject.result || rc=$?
test "$rc" = 1
test ! -s build/reject.result
echo PASS complete frames results, mutated ticket, reverse with NUL and 255, constant and rejection
cp test/core/tests/bits.vt build/bits.vt
compile bits
build/run build/bits.elf </dev/null >build/bits.result
printf 'ABCDEFGG' | cmp - build/bits.result
for bad in '[10]' '[]' '[*]' '[.' '*]'; do
    printf '\nMain () => %s\n' "$bad" >build/malformed.vt
    rc=0
    compile malformed || rc=$?
    test "$rc" = 1
    test ! -s build/malformed.elf
done
echo PASS empty, nested, compact, spaced, numeric atoms and bracket rejection
python3 -u test/core/check_structure.py
python3 -u test/core/check_form.py
