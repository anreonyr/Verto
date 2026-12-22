set -eu
case "$1" in
    all) for suite in project core native addi choice layout; do sh "$0" "$suite"; done ;;
    project) python3 -u test/project.py; python3 -u test/demand.py ;;
    core) sh test/core/check.sh ;;
    native) python3 -u test/check_native.py ;;
    addi) cd test/addi; python3 -u check.py ;;
    choice)
        (cd test/choice && python3 -u audit.py && python3 -u check.py && python3 -u check_pairs.py)
        sh test/choice/subsets.sh ;;
    layout)
        for name in verify check_tree check_form check_branch check_loop check_keys check_image \
            check_literals check_syntax check_export check_layout check_grain check_identity \
            probe_content check_content check_projection check_composition; do
            sh "$0" "layout-$name"
        done
        python3 -u test/check_triple.py ;;
    layout-*) cd test/layout; python3 -u "${1#layout-}.py" ;;
    *) exit 2 ;;
esac
