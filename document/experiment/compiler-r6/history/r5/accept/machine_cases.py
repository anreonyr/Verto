"""普通 RV64I 机器绑定的测试向量。下述 ABI 仅供验收，可映射至实际平台。
本工具只计算预期结果。操作说明不定义 Verto 语法，也不代替编译或执行。

python3 machine_cases.py --self-test
python3 machine_cases.py --seed 42 --rounds 4 > cases.json
python3 machine_cases.py > fresh.json

同一操作只编译一次，在入口注入不同轮次的初值，用独立执行器读取出口。
操作说明里的读取默认指更新前的值。地址均为相对于 x8 的字节偏移。
"""
import argparse
import json
import random
import secrets
import sys

MASK = (1 << 64) - 1

def word(value):
    return f"0x{value & MASK:016x}"

def cases(rng, index):
    a, b, live = [rng.getrandbits(64) for _ in range(3)]
    if index == 0:
        a, b = MASK, 0x0123456789ABCDEF  # 加一回绕，检查字节序
    if a == b:
        b ^= 1
    buf = bytes(rng.getrandbits(8) for _ in range(24))
    load = int.from_bytes(buf[:8], 'little')

    def state(x5=a, x6=b, writes=(), names=('x5', 'x6')):
        mem = bytearray(buf)
        for offset, size, value in writes:
            mem[offset:offset+size] = value.to_bytes(size, 'little')
        registers = dict(x5=word(x5), x6=word(x6), x7=word(live))
        return dict(registers=registers, memory=mem.hex(),
                    bindings=dict(zip(('a', 'b'), names)),
                    probes=[registers[name] for name in names])

    entries = {}
    def add(name, detail, **changes):
        entries[name] = dict(action=detail, expect=state(**changes))

    add('rr', 'x5 取 x6 内容', x5=b)
    add('mr', 'x5 取偏移 0 的 64 位内容', x5=load)
    add('rm', '偏移 8 的 64 位取 x5 内容', writes=[(8, 8, a)])
    add('mm', '偏移 8 的 64 位取偏移 0 的 64 位，保持 x7 活跃',
        writes=[(8, 8, load)])
    for imm in (-2048, 2047, 4096):
        add(f'imm_{imm}', f'x5 取常量 {imm}', x5=imm)
    add('increment', 'x5 原位加一，按 64 位回绕', x5=a+1)
    add('alias', '源与目标均为偏移 0 的同一 64 位位置，复制原值')
    add('snapshot', '绑定偏移 0 的旧 64 位 Cell，生成该处存 x6 的新状态，'
        '再首次观察旧内容至 x5，经同址别名观察新内容至偏移 8',
        x5=load, writes=[(0, 8, b), (8, 8, b)])
    add('swap_form', '交换 a 和 b 的内容，绑定不动', x5=b, x6=a)
    add('swap_site', '交换 a 和 b 的位置，原内容分别随各自名称迁移',
        x5=b, x6=a, names=('x6', 'x5'))
    add('swap_cell', '交换 a 和 b 的完整绑定，保留各位置的旧内容',
        names=('x6', 'x5'))
    add('broadcast', '偏移 0 的 64 位内容同时写入 x5 和偏移 16',
        x5=load, writes=[(16, 8, load)])

    wide, high = 0x1122334455667788, 0x11223344
    add('adjacent', '偏移 0 写 64 位 x5，偏移 8 写 64 位 x6',
        writes=[(0, 8, a), (8, 8, b)])
    for rev in (False, True):
        for conflict in (False, True):
            sub = high + int(conflict)
            ops = [f'偏移 0 写 64 位 {wide:#x}', f'偏移 4 写 32 位 {sub:#x}']
            name = ('conflict' if conflict else 'compatible') + ('_reverse' if rev else '')
            detail = '联合替换，' + '，'.join(ops[::-1] if rev else ops)
            if conflict:
                entries[name] = dict(action=detail, reject='静态冲突，编译期拒绝且不产生可运行产物')
            else:
                add(name, detail, writes=[(0, 8, wide)])
    return dict(initial=state(), cases=entries)

def generate(seed, rounds):
    rng = random.Random(seed)
    return dict(seed=seed, abi=[
        '建议验收约定。普通可写小端内存，x8 指向 8 字节对齐的 24 字节区间，出口仍指向该区间。',
        'memory 按地址递增记录十六进制字节。x5、x6、x7 和整个区间均在出口核对，x7 全程有后续用途。',
        'bindings 是名称到 Site 的逻辑关系。probes 是通过结果名称 a、b 依次观察的内容，可由额外消费者导出。',
        '未指定修改的受测位置保持原值。其他临时位置由实际平台约定。测试不限定指令序列。',
        '拒绝用例应可诊断为重叠冲突。不能把语法错误、崩溃或执行超时算作正确拒绝。'
    ], rounds=[cases(rng, i) for i in range(rounds)])

def self_test():
    data = generate(42, 3)
    assert json.loads(json.dumps(data)) == generate(42, 3)
    assert data['rounds'][0]['cases']['increment']['expect']['registers']['x5'] == word(0)
    for trial in data['rounds']:
        source, tests = trial['initial'], trial['cases']
        assert len(tests) == 19 and sum('reject' in c for c in tests.values()) == 2
        for test in tests.values():
            if 'expect' in test:
                out = test['expect']
                assert out['registers']['x7'] == source['registers']['x7']
                assert len(bytes.fromhex(out['memory'])) == 24
        def result(name):
            return tests[name]['expect']
        assert result('swap_site')['registers'] == result('swap_form')['registers']
        assert result('swap_site')['probes'] == source['probes']
        assert result('swap_cell')['probes'] == source['probes'][::-1]
        assert result('mm')['memory'][16:32] == source['memory'][:16]
        assert result('compatible') == result('compatible_reverse')
        assert result('compatible')['memory'].startswith('8877665544332211')
        assert result('snapshot')['memory'][:16] == result('snapshot')['memory'][16:32]
    print('PASS 19 cases x 3 rounds (reference vectors only)')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int)
    parser.add_argument('--rounds', type=int, default=4)
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    if args.self_test:
        self_test()
    else:
        if args.rounds < 1:
            parser.error('--rounds must be positive')
        seed = args.seed if args.seed is not None else secrets.randbits(53)
        json.dump(generate(seed, args.rounds), sys.stdout, ensure_ascii=False, indent=2)
        print()
