"""Count 2LAL transmission gates and power-clocks the way Zulehner-19 does, and compare with its Table 1.

Zulehner-19: A. Zulehner, M. P. Frank, R. Wille, "Design automation for adiabatic circuits," ASP-DAC 2019
(arXiv 1809.02421). Input: the dc2 AIGs in aig/<name>.aag made by run_abc.py.

The AIG is read as an OR-inverter graph (OIG): every AND node is an OR node with the edge polarities
changed (De Morgan, the paper's section 3). Polarity costs nothing in either style (dual or quad rail),
so only the graph shape matters here. The level of a node is its ASAP depth (inputs at 0); the depth N of
the circuit is the largest output level.

Retractile, straightforward (section 4.1)
    one stage per level, one clock per stage: |phi| = 2N (each clock in two polarities);
    one two-input OR per node: |tg| = 2 * #nodes.
Retractile, advanced (section 4.2, Rules 1-2 applied repeatedly, footnote 5)
    a node read by exactly one node (fanout 1) is merged into its reader; each remaining node is one
    series-parallel network in one stage with one t-gate per leaf (a leaf is an input or a remaining
    node). Stages are assigned bottom-up, child by child:
        input                          1
        remaining node c               stage(c) + 1
        merged node c                  stage(c), + 1 if its sibling has fanout != 1 (Rule 2: "the gate
                                       representing the child with fanout 1 has to be lifted to the
                                       next stage"); an input sibling counts with its own fanout
    and a node's stage is the larger of its two children's values.
Fully pipelined, straightforward (section 5.1)
    every signal is carried from its stage to the last one. Stage i (1..N) costs two t-gates for each
    signal that enters it (buffer, Fig. 7) and two for each OR computed in it (Fig. 8a). The reverse
    cascade doubles that, quad rail multiplies by four: |tg| = 16 * sum_i (entering_i + gates_i).
    |phi| = 4.
Fully pipelined, advanced (section 5.2)
    nodes whose level is a multiple of k are marked; the inputs (level 0) are carried to the end. An
    unmarked node v with readers is decomputed at
        end(v) = max over readers p of (level(p) if p marked else end(p) + 1),  capped at N,
    and enters the stages level(v)+1 .. end(v) (decomputing it in stage end(v) costs a two-t-gate element,
    the same as a buffer, Example 9). Marked nodes, nodes without readers and inputs enter every stage
    up to N. The best k in 2..KMAX (default 10) is reported.

Paper units: |tg| counts compact t-gates (Fig. 1 left) for the retractile style, and compact t-gates
x 4 (quad rail) for the pipelined style, despite the text's claim that dual rail is counted for both.

Where the rules above differ from the paper's text (found by matching Table 1 on the benchmarks whose
dc2 AIG is provably the same as the paper's):
  * Outputs get no special treatment. In 4.2 an output node read by one node is merged into its reader,
    so the output is no longer computed as a signal of its own. In 5.2 an output node is marked only if
    its level is a multiple of k (Example 9 says outputs are "inherently marked"), so an output that is
    also read by a node can be decomputed before the last stage.
  * 4.2's stages include the Rule 2 lift, which a series-parallel stage does not need: 1 + the largest
    leaf stage is enough.
--as-written applies the text instead: outputs are never merged or decomputed early, and stages are
1 + the largest leaf stage.

usage: python count2lal.py [--kmax K] [--as-written] [name ...]
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
import aiger  # noqa: E402
from table1 import TABLE1  # noqa: E402
from tree4l import AIG  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


class OIG:
    """Shape of an AIG as a DAG: inputs 1..ni, nodes ni+1.., outputs as a list of variables (0 = const)."""

    def __init__(self, g):
        self.ni = g.ni
        self.nodes = [lhs >> 1 for lhs, _, _ in g.ands]
        self.kids = {lhs >> 1: (r0 >> 1, r1 >> 1) for lhs, r0, r1 in g.ands}
        self.out_vars = [o >> 1 for o in g.outputs]
        self.level = {v: 0 for v in range(g.ni + 1)}
        for v in self.nodes:
            a, b = self.kids[v]
            self.level[v] = 1 + max(self.level[a], self.level[b])
        self.readers = {v: [] for v in range(g.ni + 1 + len(self.nodes))}
        for v in self.nodes:
            for c in self.kids[v]:
                self.readers[c].append(v)
        self.is_out = set(self.out_vars)
        self.depth = max([self.level[v] for v in self.out_vars] + [0])

    def is_input(self, v):
        return 1 <= v <= self.ni


def retractile_sf(o):
    return 2 * o.depth, 2 * len(o.nodes)


def retractile_adv(o, as_written=False):
    if as_written:
        merged = {v for v in o.nodes if len(o.readers[v]) == 1 and v not in o.is_out}
    else:
        merged = {v for v in o.nodes if len(o.readers[v]) == 1}
    # Each node is a series-parallel network over its leaves; merging c into its reader replaces the
    # reader's leaf c by c's leaves, so |tg| = 2 * #nodes - #merged.
    tg = 2 * len(o.nodes) - len(merged)
    stage = {v: 0 for v in range(o.ni + 1)}
    for v in o.nodes:  # topological
        vals = []
        for c, sib in (o.kids[v], o.kids[v][::-1]):
            if o.is_input(c):
                vals.append(1)
            elif c not in merged:
                vals.append(stage[c] + 1)
            elif as_written:
                vals.append(stage[c])
            else:
                vals.append(stage[c] + (1 if sib not in merged and len(o.readers[sib]) != 1 else 0))
        stage[v] = max(vals)
    n = max([stage[v] for v in o.nodes if v not in merged] + [0])
    return 2 * n, tg


def pipelined(o, k=None, as_written=False):
    """Sum over stages of (entering signals + gates). k=None: straightforward (nothing decomputed early)."""
    n = o.depth
    end = {}
    for v in range(1, o.ni + 1):
        end[v] = n
    marked = set(o.is_out) if as_written else set()
    if k is not None:
        marked |= {v for v in o.nodes if o.level[v] % k == 0}
    for v in reversed(o.nodes):
        if k is None or v in marked or not o.readers[v]:
            end[v] = n
            continue
        e = 0
        for p in o.readers[v]:
            e = max(e, o.level[p] if p in marked else end[p] + 1)
        end[v] = min(e, n)
    total = len(o.nodes)  # gates: every node is computed once in its stage
    for v in list(range(1, o.ni + 1)) + o.nodes:
        total += max(0, end[v] - o.level[v])  # enters stages level+1 .. end
    return total


def pipelined_sf(o):
    return 4, 16 * pipelined(o)


def pipelined_adv(o, kmax, as_written=False):
    best = None
    for k in range(2, kmax + 1):
        tg = 16 * pipelined(o, k, as_written)
        if best is None or tg < best[1]:
            best = (k, tg)
    return best[0], 4, best[1]


def row(name, kmax, as_written=False):
    g = aiger.read(os.path.join(AIG, name + '.aag'))
    o = OIG(g)
    rsp, rst = retractile_sf(o)
    rap, rat = retractile_adv(o, as_written)
    psp, pst = pipelined_sf(o)
    k, pap, pat = pipelined_adv(o, kmax, as_written)
    return (g.ni, g.no, rsp, rst, rap, rat, psp, pst, k, pap, pat), len(o.nodes), o.depth


COLS = ['PI', 'PO', 'rS|phi|', 'rS|tg|', 'rA|phi|', 'rA|tg|', 'pS|phi|', 'pS|tg|', 'k', 'pA|phi|', 'pA|tg|']


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument('--kmax', type=int, default=10)
    ap.add_argument('--as-written', action='store_true', help="the paper's text, not its Table 1 conventions")
    ap.add_argument('names', nargs='*')
    a = ap.parse_args(argv)
    names = a.names or list(TABLE1)
    w = [6, 4, 4, 8, 8, 8, 8, 8, 9, 3, 8, 9]
    print(' '.join(h.rjust(x) for h, x in zip(['name'] + COLS, w)), '   AND depth')
    ratios = {c: [] for c in COLS}
    for name in names:
        ours, nand, depth = row(name, a.kmax, a.as_written)
        theirs = TABLE1[name]
        print(' '.join([name.ljust(w[0])] + [str(x).rjust(y) for x, y in zip(theirs, w[1:])]), '   paper')
        cells = []
        for c, x, y, wd in zip(COLS, ours, theirs, w[1:]):
            mark = '' if x == y else '*'
            cells.append((str(x) + mark).rjust(wd))
            if y and c not in ('k', 'pS|phi|', 'pA|phi|'):
                ratios[c].append(x / y)
        print(' '.join([''.ljust(w[0])] + cells), '  %5d %4d ours' % (nand, depth))
    print('\n* differs from the paper.  Geometric mean ours/paper:')
    for c in COLS:
        r = ratios[c]
        if r and c not in ('PI', 'PO'):
            p = 1.0
            for x in r:
                p *= x
            exact = sum(1 for x in r if x == 1)
            print('  %-8s %.3f   exact in %d of %d' % (c, p ** (1 / len(r)), exact, len(r)))


if __name__ == '__main__':
    main(sys.argv[1:])
