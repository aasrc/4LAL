"""compare_gates.py -- basic gates priced every way we have, counted (network t-gates, both electrical rails,
one cascade; the register's buffers left out), with the longest series path from a clock:

  A  clock bolt-on, uniform (every switch twinned)                          gen_bolton.Bolt
  B  clock bolt-on, refined: the first literal of a product sourced from a carried line, no twins on the output's own
     switches when they meet one internal node (count_merge4l.gate_cost, as used for the Table 1 counts)
  S  steered: the output's charge taken from a line on the same clock, routed by networks of the controls (twins where the
     source ends there or an internal node needs one); for an in-place update the old line is the source
  F  the 4L.cir cell in Frank's form, where one exists (datasheet count less its own buffers)

New-line gates keep their inputs (the reader returns the output to rest); in-place gates replace a target (A: compute then decompute,
two bolt-ons; S: one steered unit). Series depth counts the source line's own R1 box for S. In A and B (new lines) the -y network is
the dual of y's or an OR of short products, which can have fewer t-gates in series (MAJ3: 2, where the dual has 3); where
neither is better in both, both are given, the cheaper first.

    python lib/compare_gates.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
import gen_bolton as gb  # noqa: E402
from gen_bolton import L, N, A, O, Bolt, SteerBolt, dual, depth, sop_neg  # noqa: E402
import count_merge4l as cm  # noqa: E402


def shallow(f):
    """the -y network of gen_bolton's neg='shallow': an OR of short products when that has fewer t-gates in series"""
    d, s = dual(f), sop_neg(f)
    return s if depth(s) < depth(d) else d


def best(costs):
    """(t-gates, series) pairs -> 'c / d', or both when neither is better in both (the cheaper first)"""
    costs = sorted(set(costs))
    keep = [c for c in costs if not any(o != c and o[0] <= c[0] and o[1] <= c[1] for o in costs)]
    return ', '.join(f'{c} / {d}' for c, d in keep)


def a_cost(f):
    """uniform: (t-gates, series) with the dual and with the shallow -y network"""
    out = []
    for neg in (None, 'shallow'):
        b = Bolt('x', [('y', f)], neg=neg)
        out.append((b.tgates(), max(depth(g) for _, g, _, _ in b.nets)))
    return out


def b_cost(f):
    """refined (cm.gate_cost(f)[0] for the dual), with the dual and with the shallow -y network"""
    out = []
    for nf in (dual(f), shallow(f)):
        a, b = cm.net_cost(f), cm.net_cost(nf)
        out.append((2 * (a[0] + a[1] + b[0] + b[1]), max(depth(f), depth(nf))))
    return out


def s_inplace(g):
    b = SteerBolt('x', g)
    return b.tgates(), 1 + max(depth(g), depth(dual(g)))


rows = []
# new-line gates
MUX = O(A(N('s'), L('a')), A(L('s'), L('b')))
for name, f, s, fr in (
        ('AND2 (y = a.b)', A(L('a'), L('b')), None, (6, 'L4_ANDG')),
        ('AND3', A(L('a'), L('b'), L('c')), None, None),
        ('AND4', A(L('a'), L('b'), L('c'), L('d')), None, None),
        ('OR2', O(L('a'), L('b')), None, (6, 'L4_ORC less buffers')),
        ('OR3', O(L('a'), L('b'), L('c')), None, (12, 'L4_OR3C less buffers')),
        ('OR4', O(L('a'), L('b'), L('c'), L('d')), None, None),
        ('XOR2 (new line; S: b ? -a : a)', O(A(L('a'), N('b')), A(N('a'), L('b'))), (8, 2), None),
        ('XOR3 (full-adder sum)', O(A(L('a'), L('b'), L('c')), A(L('a'), N('b'), N('c')), A(N('a'), L('b'), N('c')), A(N('a'), N('b'), L('c'))), None, None),
        ('MAJ3 (full-adder carry)', O(A(L('a'), L('b')), A(L('a'), L('c')), A(L('b'), L('c'))), None, None),
        ('MUX (s ? b : a)', MUX, (8, 2), None),
        ('AO22 (ab + cd)', O(A(L('a'), L('b')), A(L('c'), L('d'))), None, None)):
    rows.append((name, 'new line', best(a_cost(f)), best(b_cost(f)), f'{s[0]} / {s[1]}' if s else '-', f'{fr[0]} ({fr[1]})' if fr else '-'))

# in-place gates
t = L('t')


def ip_a(g):                          # two clock bolt-ons on t XOR g
    f = O(A(t, dual(g)), A(N('t'), g))
    c, d = a_cost(f)[0]
    return 2 * c, d


for name, parts, fr, note in (
        ('NOT (rail swap)', [], (0, 'wiring'), ''),
        ('CNOT (t ^= c)', [L('c')], (16, 'L4_CNOT, + the control\'s 8'), ''),
        ('Toffoli (t ^= a.b)', [A(L('a'), L('b'))], None, ''),
        ('Toffoli, 3 controls (t ^= a.b.c)', [A(L('a'), L('b'), L('c'))], None, ''),
        ('Peres (b ^= a; c ^= a.b)', [L('a'), A(L('a'), L('b'))], (64, 'L4_PERES1 (one phase)'), 'one column: both from the original values'),
        ('3-bit increment (a ^= 1; b ^= a; c ^= a.b)', [L('a'), A(L('a'), L('b'))], (64, 'L4_PERES1 + a rail swap'), 'Peres plus a rail swap'),
        ('Fredkin (x <-> y if c)', 'fredkin', (88, 'L4_FRED1'), 'S: two lines steered by c, each new line from x or y'),
        ('MAJ, Cuccaro (a ^= c; b ^= c; then c ^= a.b)', [L('c'), L('c'), A(L('a'), L('b'))], None, 'two columns (the Toffoli reads the new a, b)')):
    if parts == 'fredkin':
        # A: x' = -c.x + c.y and y' = -c.y + c.x made from the clock, then x, y decomputed: four MUX bolt-ons
        mc, md = a_cost(O(A(N('c'), L('x')), A(L('c'), L('y'))))[0]
        a_c, a_d = 4 * mc, md
        s_c, s_d = 32, 2                 # per new line: 2 switches on each of 2 rails, x T and C rails, twinned; two lines
    else:
        a_c = sum(ip_a(g)[0] for g in parts)
        a_d = max([ip_a(g)[1] for g in parts] + [0])
        s_c = sum(s_inplace(g)[0] for g in parts)
        s_d = max([s_inplace(g)[1] for g in parts] + [0])
    rows.append((name, 'in place', f'{a_c} / {a_d}' if parts else '0 / 0', '-', f'{s_c} / {s_d}' if parts else '0 / 0',
                 f'{fr[0]} ({fr[1]})' if fr else '-'))

hdr = '| gate | kind | A clock, uniform | B clock, refined | S steered | F Frank\'s form (4L.cir) |'
out = [hdr, '|---|---|---|---|---|---|'] + [f'| {" | ".join(r)} |' for r in rows]
print('network t-gates / longest series path from a clock (counted; buffers of the register left out)')
print('\n'.join(out))
