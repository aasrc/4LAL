"""gen_and4.py -- the s = 4 merged cell of count_merge4l.py in ngspice: a 4-input AND in one phase.

    python lib/gen_and4.py            # writes 4Lw2.cir and UT_W4_AND4.cir, UT_W4_AND4S.cir here
    python lib/gen_wide4l.py run --bench UT_W4_AND4.cir UT_W4_AND4S.cir [--freq ...]

L4_AND4TC (a, b, c, d) -> (a, b, c, d, y = a.b.c.d): y's rails a chain from a's carried copy through b, c, d (Frank's form; internal
nodes m1 = a.b, m2 = a.b.c); b and c twinned with their copies two nodes on (bq, cq); d, the output's own switch, not twinned (nothing
reaches m2 through y, and y's reader returns y to rest); -y's rails four switches in parallel from the clock. 18 network t-gates + 8 PHAS2.
L4_AND4TU is its inverse by renaming (as L4_ANDU), its twins gated one node before its inputs (bp, cp). L4_AND4SC/SU: the same without
twins (control: m1 and m2 have no way back to rest). Bench: compute at phase 1 (y on node 2), y buffered at phase 2, uncompute at phase 3.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
import gen_wide4l as gw  # noqa: E402
from gen_wide4l import Col, sig4, CELLS, cover, bench, write_here, SCRAMBLES  # noqa: E402
import gen4l  # noqa: E402

LANES = ['a', 'b', 'c', 'd']


def cell_c(name, twins):
    ports = ' '.join(sig4(f'{x}i') for x in LANES) + ' ' + ' '.join(sig4(f'{x}o') for x in LANES) + ' ' + sig4('yo') + ' ' \
        + sig4('bq') + ' ' + sig4('cq')
    ab, abc = 'va*vb', 'va*vb*vc'
    out = [f'.SUBCKT {name} {ports} L0 L1 L2 L3 nsub psub mw=1 icf=0 icr=0 va=0 vb=0 vc=0 vd=0 rst=0']
    ic = f'.ic V(m1T)={{gg+(vv-gg)*icf*{ab}}} V(m1C)={{vv-(vv-gg)*icf*{ab}}} V(m2T)={{gg+(vv-gg)*icf*{abc}}} V(m2C)={{vv-(vv-gg)*icf*{abc}}}'
    fets = []
    for m, v in (('m1', ab), ('m2', abc)):          # a reset transistor to the rail each internal node starts at
        fets += [f'.if (icf*{v} > 0.5)', gen4l.rst_fet(f'{m}T', True), gen4l.rst_fet(f'{m}C', False), '.else',
                 gen4l.rst_fet(f'{m}T', False), gen4l.rst_fet(f'{m}C', True), '.endif']
    out += gen4l.rst_guard(ic, fets).split('\n')
    for x in LANES:
        out.append(f'X{x} {x}iT {x}iC {x}oT {x}oC L0 L1 L2 L3 nsub psub PHAS2 mw={{mw}}')
        out.append(f'Xn{x} n{x}iT n{x}iC n{x}oT n{x}oC L0 L1 L2 L3 nsub psub PHAS2 mw={{mw}}')
    k = 0

    def p(d, g, s, note=''):
        nonlocal k
        k += 1
        out.append(f'XP{k} {d} {g}T {g}C {s} nsub psub PASS mw={{mw}}' + (f'   $ {note}' if note else ''))
    for r, clk in (('T', 'L1'), ('C', 'L3')):
        p(f'm1{r}', 'bi', f'ao{r}', f'{r}: y = a.b.c.d, a chain from a\'s carried copy')
        if twins:
            p(f'm1{r}', 'bq', f'ao{r}', 'twin')
        p(f'm2{r}', 'ci', f'm1{r}')
        if twins:
            p(f'm2{r}', 'cq', f'm1{r}', 'twin')
        p(f'yo{r}', 'di', f'm2{r}', 'the output\'s own switch: no twin')
        for x in LANES:
            p(f'nyo{r}', f'n{x}i', clk, f'{r}: -y = -a + -b + -c + -d from the clock' if x == 'a' else '')
    out.append(f'.ENDS {name}')
    return '\n'.join(out)


def cell_u(name, cname):
    ports = ' '.join(sig4(f'{x}i') for x in LANES) + ' ' + sig4('yi') + ' ' + ' '.join(sig4(f'{x}o') for x in LANES) + ' ' \
        + sig4('bp') + ' ' + sig4('cp')
    inner = ' '.join(sig4(f'{x}o') for x in LANES) + ' ' + ' '.join(sig4(f'{x}i') for x in LANES) + ' ' + sig4('yi') + ' ' \
        + sig4('bp') + ' ' + sig4('cp')
    out = [f'.SUBCKT {name} {ports} L0 L1 L2 L3 nsub psub mw=1 icf=0 icr=0 va=0 vb=0 vc=0 vd=0 rst=0',
           f'X0 {inner} L1 L0 L3 L2 nsub psub {cname} mw={{mw}} icf={{icr}} va={{va}} vb={{vb}} vc={{vc}} vd={{vd}} rst={{rst}}']
    for x in LANES + ['y']:
        for w in (f'{x}iT', f'{x}iC', f'n{x}iT', f'n{x}iC'):
            out.append(f'C{w} {w} nsub 4f')
    out.append(f'.ENDS {name}')
    return '\n'.join(out)


f4 = lambda a, b, c, d: a & b & c & d                                       # noqa: E731
for nm in ('T', 'S'):
    CELLS[f'L4_AND4{nm}C'] = (4, 5, lambda a, b, c, d: (a, b, c, d, f4(a, b, c, d)))
    CELLS[f'L4_AND4{nm}U'] = (5, 4, lambda a, b, c, d, y: (a, b, c, d) if y == f4(a, b, c, d) else None)
    gen4l.ICPAR[f'L4_AND4{nm}C'] = ['va', 'vb', 'vc', 'vd']
    gen4l.ICPAR[f'L4_AND4{nm}U'] = ['va', 'vb', 'vc', 'vd', None]


def make(name, m, nm, what):
    colA = Col('UTCOLA', LANES, {1: [(f'L4_AND4{nm}C', LANES, LANES + ['y'], [('b', 3), ('c', 3)])],
                                 3: [(f'L4_AND4{nm}U', LANES + ['y'], LANES, [('b', 2), ('c', 2)])]})
    ins = [('UTCOLA', x, 1) for x in LANES]
    for sc in SCRAMBLES:
        cols = {'UTCOLA': colA, 'UTCOLB': Col('UTCOLB', LANES, sc)}
        order = [('UTCOLA', x) for x in LANES] + [('UTCOLB', x) for x in LANES]
        try:
            init = cover(order, cols, ins, 16, ncyc=20)
            break
        except SystemExit:
            continue
    else:
        raise SystemExit('no scramble covers 16 words')
    ring = ('r', order, cols, init)
    bench(name, m, f'L4_AND4{nm}C/U',
          f'Generated by lib/gen_and4.py. {what} Phase 1: L4_AND4{nm}C (4Lw2.cir) '
          f'computes y = a.b.c.d on node 2 (twins from node 3); phase 2: y buffered; phase 3: L4_AND4{nm}U uncomputes y (twins from node 2). '
          f'Column B scrambles with CNOTs so all 16 words reach column A.', [ring],
          [dict(label=f'L4_AND4{nm}C', ring=ring, ins=ins, outs=[('UTCOLA', x, 2) for x in LANES] + [('UTCOLA', 'y', 2)],
                want=['i0', 'i1', 'i2', 'i3', 'i0 & i1 & i2 & i3']),
           dict(label=f'L4_AND4{nm}U', ring=ring, ins=[('UTCOLA', x, 3) for x in LANES] + [('UTCOLA', 'y', 3)],
                outs=[('UTCOLA', x, 4) for x in LANES], want=['i0', 'i1', 'i2', 'i3'])],
          [('UTCOLA', 'a', 1), ('UTCOLA', 'b', 1), ('UTCOLA', 'c', 1), ('UTCOLA', 'd', 1), ('UTCOLA', 'y', 2), ('UTCOLA', 'y', 3)],
          periods=10)
    p = os.path.join(HERE, name + '.cir')
    s = open(p, newline='').read()
    s = s.replace('.inc 4L.cir\r\n', '.inc 4L.cir\r\n.inc 4Lw2.cir\r\n', 1)
    s = s.replace("* Generated by lib/gen4l.py (Claude, 2026-11-18, at Erik's request): edit that, not this.",
                  '* Generated by lib/gen_and4.py with gen4l.bench: edit that, not this.')
    open(p, 'w', newline='').write(s)


if __name__ == '__main__':
    write_here('4Lw2.cir', '* 4Lw2.cir -- Generated by lib/gen_and4.py.\n'
                  + cell_c('L4_AND4TC', True) + '\n\n' + cell_u('L4_AND4TU', 'L4_AND4TC') + '\n\n'
                  + cell_c('L4_AND4SC', False) + '\n\n' + cell_u('L4_AND4SU', 'L4_AND4SC'))
    make('UT_W4_AND4', 935, 'T', 'Unit test of the s = 4 merged cell: a 4-input AND in one phase, middle switches twinned.')
    make('UT_W4_AND4S', 945, 'S', 'Control: the same 4-input AND chain without twins (its middle nodes strand charge).')
    print('wrote 4Lw2.cir, UT_W4_AND4.cir, UT_W4_AND4S.cir')
