"""count_wide4l.py -- what a 74181 (or any of the benchmarks) costs in 4LAL with one-phase wide gates.

    python synth/count_wide4l.py [NAME] [--K 2 3 4 5 6 7 8] [--orders 3000]

Each LUT (ABC: strash; dc2; if -K K, lutmap.py's) is one gate in one phase, built as gen_wide4l's L4_AO22C is: a network from the clock
for f (y's rails) and one for not f (ny's rails), every switch twinned with its literal two nodes on. The networks here are BDDs (each
node a mux of two switches, edges to the opposite terminal left out), the variable order the best of all orders (n <= 6) or of
--orders random ones. A BDD network has no sneak paths: its conducting edges form a forest rooted at the terminals.
Count, straightforward schedule (synth4l's, nothing decomputed early): built = 16 x signal-stages (L4_BUF, 8 per cascade) + 2 x network
t-gates (the gate and its mirror in the reverse cascade), network t-gates = 2 rails (T, C) x 2 (twins) x (edges of f's net + of not-f's).
The same formula gives synth4l's built count for the AIG ring with 12 per AND (L4_ANDG + L4_ANDGU): checked below.
Twins need the gate's inputs two nodes on; in the straightforward schedule every signal is present to node N and back, so that is free.
"""
import argparse
import itertools
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import AIG, MAPPED  # noqa: E402
import lutmap  # noqa: E402
import aiger  # noqa: E402
from count2lal import OIG, pipelined  # noqa: E402


def bdd_edges(tt, n, order):
    """Edges of the reduced ordered BDD of truth table tt (bit j of the index is input j), variables tested in `order`:
    (edges not to terminal 0, edges not to terminal 1), i.e. the switches of f's network and of not f's."""
    uniq = {}

    def build(sub, depth):           # sub: tuple of values over the remaining variables order[depth:], index bit i = order[depth+i]
        if all(v == sub[0] for v in sub):
            return ('T', sub[0])
        lo = tuple(sub[i] for i in range(len(sub)) if not i & 1)
        hi = tuple(sub[i] for i in range(len(sub)) if i & 1)
        a, b = build(lo, depth + 1), build(hi, depth + 1)
        if a == b:
            return a
        key = (depth, a, b)
        if key not in uniq:
            uniq[key] = ('N', len(uniq))
        return uniq[key]
    # reorder the table so that index bit i is variable order[i]
    sub = tuple(tt[sum(((p >> i) & 1) << order[i] for i in range(n))] for p in range(1 << n))
    root = build(sub, 0)
    if root[0] == 'T':
        return 0, 0, 0
    ef = enf = 0
    for (_, a, b) in uniq:
        for c in (a, b):
            ef += c != ('T', 0)
            enf += c != ('T', 1)
    return ef, enf, len(uniq)


def best_net(tt, n, orders, rng):
    perms = itertools.permutations(range(n)) if n <= 6 else ([tuple(range(n))] + [tuple(rng.sample(range(n), n)) for _ in range(orders)])
    best = None
    for o in perms:
        ef, enf, nodes = bdd_edges(tt, n, o)
        if best is None or ef + enf < best[0] + best[1]:
            best = (ef, enf, nodes)
    return best


def count(name, K, orders, rng, cache):
    p = os.path.join(MAPPED, f'{name}_K{K}.blif')          # the kept mapping, else ABC (Yosys needed)
    ins, outs, luts = lutmap.read_luts(open(p).read() if os.path.exists(p) else lutmap.abc_luts(name, K))
    lev = lutmap.levels(ins, luts)
    n = max(lev[o] for o in outs if o in lev)
    ss = sum(n - lev[v] for v in list(ins) + list(luts))
    net, edges, fanin = 0, 0, []
    for y, (fi, tt) in luts.items():
        key = (len(fi), tuple(tt))
        if key not in cache:
            cache[key] = best_net(tt, len(fi), orders, rng)
        ef, enf, _ = cache[key]
        edges += ef + enf
        net += 2 * 2 * (ef + enf)
        fanin.append(len(fi))
    return dict(K=K, luts=len(luts), depth=n, ss=ss, buf=16 * ss, net=2 * net, built=16 * ss + 2 * net, edges=edges,
                maxfanin=max(fanin))


def aig_check(name):
    g = aiger.read(os.path.join(AIG, name + '.aag'))
    o = OIG(g)
    sig = pipelined(o) - len(o.nodes)
    return len(o.nodes), o.depth, sig, 16 * sig + 12 * len(o.nodes)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name', nargs='?', default='ti74181')
    ap.add_argument('--K', type=int, nargs='*', default=[2, 3, 4, 5, 6, 7, 8])
    ap.add_argument('--orders', type=int, default=3000)
    a = ap.parse_args()
    rng = random.Random(1)
    nand, depth, sig, built = aig_check(a.name)
    print(f'{a.name}: AIG ring (synth4l, straightforward): {nand} ANDs, depth {depth}, {sig} signal-stages, built {built:,} '
          f'= 16 x {sig} + 12 x {nand}')
    print(f'{"K":>2} {"LUTs":>5} {"depth":>5} {"sig-stg":>7} {"buffers":>8} {"networks":>8} {"built":>8} {"vs AIG":>7} {"max fanin":>9}')
    cache = {}
    for K in a.K:
        r = count(a.name, K, a.orders, rng, cache)
        print(f'{K:>2} {r["luts"]:>5} {r["depth"]:>5} {r["ss"]:>7} {r["buf"]:>8,} {r["net"]:>8,} {r["built"]:>8,} '
              f'{built / r["built"]:>6.2f}x {r["maxfanin"]:>9}')


if __name__ == '__main__':
    main()
