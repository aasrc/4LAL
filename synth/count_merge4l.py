"""count_merge4l.py -- Zulehner-19's fully pipelined 4LAL circuits with fanout-1 AIG nodes merged
into their readers as series-parallel networks (as Zulehner-19's retractile count merges them), the internal nodes discharged by
twins, at most s t-gates in series on either rail. Counted, not built.

    python synth/count_merge4l.py [--s 2 3 4 5 6 8] [names ...]

A merged gate is a read-once AND/OR formula over its leaf literals: y's network from the clock (AND in series, OR in parallel) and
not-y's, its dual. The rail whose network is a series composition with a leaf at the clock end is sourced from that leaf's carried
copy (Frank's form: one switch and one internal node fewer). Twins: every switch touching an internal node, but not the output's own
switches when they all meet one internal node (nothing then reaches an internal node through the output; Erik's chain rule).
Series count: the longest series path from the clock, the copy's own t-gate included. Built t-gates per cascade: both electrical
rails (T, C) of both networks with their twins; a gate is built twice (forward and mirrored reverse), and again twice where the
schedule decomputes its output early; every other signal-stage is a buffer, 8 per cascade (16).
Lines a gate needs: its source leaf's copy on the gate's output node, its twinned leaves one node further; the schedule (count2lal's,
straightforward or advanced with Zulehner-19's k) extends lines that would end sooner. With merging off (--s 2 --nomerge) the count is
synth4l's built count (checked for ti74181: 12,352 straightforward, 7,676 advanced k = 3).
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import AIG  # noqa: E402
import aiger  # noqa: E402
from count2lal import OIG, pipelined  # noqa: E402
from table1 import TABLE1  # noqa: E402


# formulas: ('L', var, neg) a leaf literal; ('A', [kids]) AND; ('O', [kids]) OR
def neg(f):
    if f[0] == 'L':
        return ('L', f[1], not f[2])
    return ('O' if f[0] == 'A' else 'A', [neg(k) for k in f[1]])


def flat(op, kids):
    out = []
    for k in kids:
        out += k[1] if k[0] == op else [k]
    return (op, out)


def series_len(f):
    """longest series path of f's network (AND in series, OR in parallel)"""
    if f[0] == 'L':
        return 1
    return sum(series_len(k) for k in f[1]) if f[0] == 'A' else max(series_len(k) for k in f[1])


def leaves(f):
    return [f] if f[0] == 'L' else [x for k in f[1] for x in leaves(k)]


def net_cost(f):
    """(switches, twins, source leaf or None, twinned leaves) of f's network from the clock to the output."""
    src = None
    if f[0] == 'A':
        first = next((k for k in f[1] if k[0] == 'L'), None)
        if first is not None:                                   # Frank's form: source from that leaf's copy
            src = first
            rest = [k for k in f[1] if k is not first]
            f = rest[0] if len(rest) == 1 else ('A', rest)
    tw = []

    def walk(t, s_int, t_int):
        if t[0] == 'L':
            if s_int or t_int:
                tw.append(t)
            return 1
        if t[0] == 'O':
            return sum(walk(k, s_int, t_int) for k in t[1])
        n = len(t[1])
        return sum(walk(k, s_int if i == 0 else True, t_int if i == n - 1 else True) for i, k in enumerate(t[1]))
    nsw = walk(f, False, False)
    # the output's own switches need no twin when they all meet one internal node: f a series whose last part is a leaf or
    # a parallel bundle of leaves (nothing then reaches an internal node through the output)
    if f[0] == 'A':
        last = f[1][-1]
        ends = [last] if last[0] == 'L' else (last[1] if last[0] == 'O' and all(k[0] == 'L' for k in last[1]) else [])
        tw = [x for x in tw if not any(x is e for e in ends)]
    return nsw, len(tw), src, tw


def gate_cost(f):
    """t-gates per cascade (both electrical rails) the gate would take if built (counted), and the leaves needing the copy /
    one node more"""
    a = net_cost(f)
    b = net_cost(neg(f))
    per_rail = a[0] + a[1] + b[0] + b[1]
    srcs = [x for x in (a[2], b[2]) if x is not None]
    return 2 * per_rail, srcs, a[3] + b[3]


def build(g, s, merge=True):
    """merge fanout-1 nodes into their readers within the series bound s: roots {var: formula}, level {var}"""
    o = OIG(g)
    lit = {lhs >> 1: (r0, r1) for lhs, r0, r1 in g.ands}
    fan = {v: len(o.readers[v]) + (1 if v in o.is_out else 0) for v in o.readers}
    form, level, absorbed = {}, {v: 0 for v in range(g.ni + 1)}, set()
    for v in o.nodes:                                            # topological
        kids = []
        cand = []
        for l in lit[v]:
            c = l >> 1
            leaf = ('L', c, bool(l & 1))
            kids.append(leaf)
            if merge and c > g.ni and fan[c] == 1:
                fc = form[c]
                cand.append((level[c], len(kids) - 1, neg(fc) if l & 1 else fc, c))
        for _, i, fc, c in sorted(cand, reverse=True):          # the deeper child first
            trial = list(kids)
            trial[i] = fc
            f = flat('A', trial)
            if max(series_len(f), series_len(neg(f))) <= s:
                kids = trial
                absorbed.add(c)
        f = flat('A', kids)
        form[v] = f
        level[v] = 1 + max([level[x[1]] for x in leaves(f)] + [0])
    roots = {v: form[v] for v in o.nodes if v not in absorbed}
    return o, roots, level


def schedule(g, o, roots, level, k, keep_outputs=False):
    """count2lal's schedule on the merged graph, with the lines the gates need; returns the t-gates (counted).
    keep_outputs: every output is marked (kept to the last stage), as [Zulehner-19]'s text says (Example 9); by default,
    count2lal's convention, the one that reproduces their Table 1, under which an output read by a node may be decomputed
    early."""
    N = max([level[v] for v in o.out_vars] + [0])
    readers = {v: [] for v in level}
    need = {}                                                    # leaf var -> min end
    cost, cands = {}, {}
    for v, f in roots.items():
        c, srcs, tw = gate_cost(f)
        cost[v] = c
        for x in leaves(f):
            readers[x[1]].append(v)
        # the source of a Frank-form rail may be any leaf directly in its top-level series (synth4l picks either child)
        cands[v] = [[x[1] for x in h[1] if x[0] == 'L'] for h in (f, neg(f)) if h[0] == 'A']
        cands[v] = [cs for cs in cands[v] if cs]
        for x in tw:
            need[x[1]] = max(need.get(x[1], 0), level[v] + 2)   # present on node level(v)+1
    marked = {v for v in roots if k and level[v] % k == 0}
    if keep_outputs:
        marked |= set(o.out_vars) & set(roots)
    order = sorted(roots, key=lambda v: level[v])
    minend = dict(need)
    while True:
        end = {v: N for v in range(1, g.ni + 1)}
        for v in reversed(order):
            if k is None or v in marked or not readers[v]:
                end[v] = N
                continue
            e = max((level[p] if p in marked else end[p] + 1) for p in readers[v])
            end[v] = min(max(e, minend.get(v, 0)), N)
        early = {v for v in roots if end[v] < N}
        changed = False                                          # a source's copy must be on node level(v) (synth4l's rule)
        for v in order:
            s_ = level[v]
            for cs in cands[v]:
                if not any(x <= g.ni or end[x] > s_ or (end[x] == s_ and x not in early) for x in cs):
                    minend[cs[0]] = max(minend.get(cs[0], 0), s_ + 1)
                    changed = True
                    break
            if changed:
                break
        if not changed:
            break
    ss = sum(max(0, end[v] - level[v]) for v in list(range(1, g.ni + 1)) + order)
    t = sum(2 * cost[v] * (2 if v in early else 1) for v in roots) + 16 * (ss - len(early))
    return t, N, len(roots)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--s', type=int, nargs='*', default=[2, 3, 4, 5, 6, 8])
    ap.add_argument('--kmax', type=int, default=10)
    ap.add_argument('--nomerge', action='store_true')
    ap.add_argument('--keep-outputs', action='store_true',
                    help="keep every output to the last stage, as Zulehner-19's text says (default: count2lal's convention)")
    ap.add_argument('names', nargs='*')
    a = ap.parse_args()
    names = a.names or list(TABLE1)
    hdr = f'{"name":8} {"Z-19 pA":>8} {"ours s=2 nomerge":>16}' + ''.join(f'{"s=" + str(s):>16}' for s in a.s)
    print('counted t-gates, advanced schedule (best k 2..10; straightforward in brackets is not shown); advantage = Z-19 / ours')
    print(hdr)
    gm = {s: 1.0 for s in a.s}
    gm0 = 1.0
    for name in names:
        g = aiger.read(os.path.join(AIG, name + '.aag'))
        z = TABLE1[name][10]                                    # Zulehner-19's pA |tg| (their best k)
        best = lambda o, r, lv: min((schedule(g, o, r, lv, k, a.keep_outputs) + (k,) for k in range(2, a.kmax + 1)),  # noqa
                                    key=lambda x: x[0])
        o0, r0, l0 = build(g, 2, merge=False)
        b0 = best(o0, r0, l0)
        row = f'{name:8} {z:>8,} {b0[0]:>9,} {z / b0[0]:>5.2f}x'
        gm0 *= z / b0[0]
        for s in a.s:
            o, r, lv = build(g, s)
            b = best(o, r, lv)
            row += f' {b[0]:>8,} {z / b[0]:>5.2f}x N{b[1]:<2}'
            gm[s] *= z / b[0]
        print(row, flush=True)
    n = len(names)
    print(f'{"geomean":8} {"":>8} {"":>9} {gm0 ** (1 / n):>5.2f}x' + ''.join(f' {"":>8} {gm[s] ** (1 / n):>5.2f}x    ' for s in a.s))


if __name__ == '__main__':
    main()
