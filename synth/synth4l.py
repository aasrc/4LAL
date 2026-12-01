"""synth4l.py -- Zulehner-19's fully pipelined circuits built in 4LAL from 4L.cir cells, as ring benches.

    python synth/synth4l.py fa|AAG [--k K|sf|paper] [--name NAME] [--m M] [--periods P] [--seed S]
        write the bench to out/synth4l/<NAME>/<NAME>.cir, check it statically, and report counted and built t-gates
    python synth/synth4l.py ... --run [--freq F]     also run it in ngspice (in out/run/<NAME>/)

The source is an AIG (benchmarks/aig/<name>.aag, from tools/make_aig.py, or the built-in full adder 'fa'). The schedule is count2lal.py's, which
reproduces Zulehner-19's Table 1: a node of level s is computed in stage s; signal v enters stages level(v)+1 .. end(v) (inputs
and marked nodes to the last stage N; with --k, an unmarked node is decomputed early, in stage end(v)).
  * A signal entering a stage is buffered (L4_BUF), as Zulehner-19's Fig. 7 buffer, or decomputed there (L4_ANDGU, Fig. 8b).
  * A node y = la.lb (literals; an inverted literal is wiring, its rail pairs exchanged at the ports) is computed by L4_ANDG,
    Fig. 2b's AND in Frank's form: y's product rail from la's buffered copy in the same stage (the paper's Y2 = A, shared with
    the buffer, so nothing strands), its negation rail from the clock (De Morgan: Zulehner-19's OR element is the same cell).
    So a node needs one child with a buffered copy in its stage. Zulehner's rule decomputes a marked node's children in the
    very stage that computes it; when both are, the first is kept one stage longer (reported: built minus counted).
  * --element zulehner builds Zulehner-19's element as drawn and counted instead: L4_ANDZ / L4_ANDZU, Fig. 2b's AND in
    series from the clock, 8 t-gates, its middle node internal (their Y2 = A is not in their count). Built = counted exactly, and
    no child needs a buffered copy. The middle node strands charge; benches are named S4Z_*.
  * Outputs: the schedule that reproduces Table 1 marks an output only when its level is a multiple of k, so with --k an output
    read by a marked node is decomputed before stage N; such outputs are read at their last node (reported).
  * The reverse cascade is the forward one mirrored (Zulehner-19 section 5.1): each stage's cells in reverse order, ANDG and
    ANDGU exchanged (uncompute by renaming), buffers as buffers.
The bench is a ring: forward cascade (nodes 0..N), reverse cascade (N..2N), then a pad of 2 or more phases (to a multiple of 4)
whose first phase scrambles the inputs (an L4_NOT on the first, L4_CNOTs on pairs) so each lap sees a new word. Every 4 phases are
one column subcircuit (COL<j>), so draw4l.py --bench draws each column and checks its composition through the netlist.
Checks: statically, the whole ring through the netlist's cell tables (draw4l's Cell and Column) against the AIG on every input word
(random words beyond 12 inputs), the reverse cascade restoring the inputs; in ngspice, every cycle, the outputs at node N against
the AIG of the inputs read at node 0, every rail pair read complementary, and the inputs back at node 2N.
Counts: t-gates as built (PASS; a PHAS2 is 4) against Zulehner-19's |tg| for the same schedule, 16 x (gates + signal-stages):
L4_BUF is 8 per cascade (2 per rail x 4 rails) as theirs; an element is 6 (L4_ANDG) where theirs is 8.
"""
import argparse
import itertools
import os
import random
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import AIG, COMMON, LIB, OUT, both_values, check_words, cleanup, ngspice, prepare, summary  # noqa: E402
import aiger                                           # noqa: E402
from count2lal import OIG, pipelined                   # noqa: E402
from gen4l import sig4, CLK, bit                       # noqa: E402
# draw4l (it needs Pillow) is imported by the functions that use it, so that synth_wide4l.py, which imports this module
# for its ngspice helpers, runs without Pillow

TG = {'L4_BUF': 8, 'L4_NOT': 8, 'L4_CNOT': 24, 'L4_ANDG': 6, 'L4_ANDGU': 6, 'L4_ANDZ': 8, 'L4_ANDZU': 8}


def full_adder():
    """The built-in test: a, b, c -> s = a^b^c, co = maj(a, b, c), as an AIG (inputs vars 1-3)."""
    a, b, c = 2, 4, 6
    ands = [(8, a, b ^ 1), (10, a ^ 1, b), (12, 9, 11),          # x = a^b = ~(~(a.~b) . ~(~a.b)): lit 13
            (14, 13, c ^ 1), (16, 12, c), (18, 15, 17),         # s = x^c: lit 19
            (20, a, b), (22, c, 13), (24, 21, 23)]              # co = a.b + c.x: lit 25
    return aiger.AIG(3, [19, 25], ands, 'fa'), ['a', 'b', 'c'], ['s', 'co']


class Schedule:
    """count2lal's pipeline for an AIG, with Frank's form's one extra need (a child with a buffered copy where a node is
    computed). level, end, early (decomputed early), src (the child whose copy feeds the node)."""

    def __init__(self, g, k, frank=True):
        self.g, self.k, self.frank = g, k, frank
        self.o = o = OIG(g)
        self.n = n = o.depth
        self.lits = {lhs >> 1: (r0, r1) for lhs, r0, r1 in g.ands}
        self.marked = {v for v in o.nodes if o.level[v] % k == 0} if k else set()
        minend, self.extended = {}, set()
        while True:
            end = {v: n for v in range(1, o.ni + 1)}
            for v in reversed(o.nodes):
                if k is None or v in self.marked or not o.readers[v]:
                    end[v] = n
                    continue
                e = 0
                for p in o.readers[v]:
                    e = max(e, o.level[p] if p in self.marked else end[p] + 1)
                end[v] = min(max(e, minend.get(v, 0)), n)
            early = {v for v in o.nodes if k is not None and v not in self.marked and o.readers[v] and end[v] < n}
            if not frank:                                     # Zulehner-19's series element reads both children: no copy needed
                src = {v: 0 for v in o.nodes}
                break
            src, bad = {}, None
            for v in o.nodes:
                s = o.level[v]
                kids = [r >> 1 for r in self.lits[v]]
                ok = [c for c in kids if c and (c <= o.ni or end[c] > s or (end[c] == s and c not in early))]
                if ok:
                    src[v] = kids.index(ok[0])
                else:
                    bad = (v, kids[0], s)
                    break
            if bad is None:
                break
            v, c, s = bad                                     # keep the first child one stage longer
            minend[c] = s + 1
            self.extended.add(c)
        self.end, self.early, self.src = end, early, src
        self.counted = 16 * pipelined(o, k)                    # Zulehner-19's |tg| for this schedule (k None: straightforward)

    def present(self, v, f):
        """is signal v on forward node f (0..N)?"""
        lv = self.o.level[v]
        return lv <= f <= self.end[v] and not (v in self.early and f == self.end[v])

    def signals(self):
        return list(range(1, self.o.ni + 1)) + self.o.nodes

    def out_node(self, v):
        """the forward node where output signal v is read: N, or its last node when the schedule decomputes it before N (an output
        is marked only when its level is a multiple of k: the rule that reproduces Table 1)"""
        return max(f for f in range(self.n + 1) if self.present(v, f))


def evaluate(g, word):
    """AIG values {var: bit} for an input word (tuple, inputs in order)."""
    val = {0: 0}
    for i, b in enumerate(word):
        val[i + 1] = b
    lit = lambda l: val[l >> 1] ^ (l & 1)                      # noqa: E731
    for lhs, r0, r1 in g.ands:
        val[lhs >> 1] = lit(r0) & lit(r1)
    return val, [lit(l) for l in g.outputs]


class Ring:
    """The ring's cells, node by node. Node names: <signal>_<node>; nodes R..: wrapped to 0."""

    def __init__(self, sch, names=None):
        self.sch, self.g = sch, sch.g
        o, n = sch.o, sch.n
        self.N = n
        self.R = R = 4 * ((2 * n + 2 + 3) // 4)
        ni = o.ni
        self.inames = names or [f'x{i}' for i in range(ni)]
        self.nm = {v: (self.inames[v - 1] if v <= ni else f'g{v}') for v in sch.signals()}
        self.cells = {p: [] for p in range(R)}             # phase -> [(cell, [(sig, node, neg)...] in port order)]
        rn = lambda f: 2 * n - f                             # noqa: E731   forward node f -> its mirror in the reverse cascade
        for s in range(1, n + 1):
            fwd, rev = [], []
            for v in sch.signals():
                if not (o.level[v] < s <= sch.end[v]):
                    continue
                if v in sch.early and s == sch.end[v] and not sch.frank:
                    a, b = self.kids(v)
                    fwd.append(('L4_ANDZU', [(v, s - 1, 0), (a[0], s, a[1]), (b[0], s, b[1])]))
                    rev.append(('L4_ANDZ', [(a[0], rn(s), a[1]), (b[0], rn(s), b[1]), (v, rn(s - 1), 0)]))
                elif v in sch.early and s == sch.end[v]:
                    a, b = self.kids(v)
                    fwd.append(('L4_ANDGU', [(v, s - 1, 0), (a[0], s - 1, a[1]), (a[0], s, a[1]), (b[0], s, b[1])]))
                    rev.append(('L4_ANDG', [(a[0], rn(s), a[1]), (a[0], rn(s - 1), a[1]), (b[0], rn(s), b[1]), (v, rn(s - 1), 0)]))
                else:
                    fwd.append(('L4_BUF', [(v, s - 1, 0), (v, s, 0)]))
                    rev.append(('L4_BUF', [(v, rn(s), 0), (v, rn(s - 1), 0)]))
            for v in o.nodes:
                if o.level[v] == s and not sch.frank:
                    a, b = self.kids(v)
                    fwd.append(('L4_ANDZ', [(a[0], s - 1, a[1]), (b[0], s - 1, b[1]), (v, s, 0)]))
                    rev.append(('L4_ANDZU', [(v, rn(s), 0), (a[0], rn(s - 1), a[1]), (b[0], rn(s - 1), b[1])]))
                elif o.level[v] == s:
                    a, b = self.kids(v)
                    fwd.append(('L4_ANDG', [(a[0], s - 1, a[1]), (a[0], s, a[1]), (b[0], s - 1, b[1]), (v, s, 0)]))
                    rev.append(('L4_ANDGU', [(v, rn(s), 0), (a[0], rn(s), a[1]), (a[0], rn(s - 1), a[1]), (b[0], rn(s - 1), b[1])]))
            self.cells[s - 1] += fwd
            self.cells[rn(s)] += rev
        # the pad: the inputs, scrambled in its first phase so that each lap sees a new word
        self.pad = list(range(2 * n, R))
        first = self.pad[0]
        ins = list(range(1, ni + 1))
        used = set()
        self.cells[first].append(('L4_NOT', [(ins[0], first, 0), (ins[0], first + 1, 0)]))
        used.add(ins[0])
        for i in range(1, ni - 1, 2):
            self.cells[first].append(('L4_CNOT', [(ins[i], first, 0), (ins[i + 1], first, 0),
                                                  (ins[i], first + 1, 0), (ins[i + 1], first + 1, 0)]))
            used |= {ins[i], ins[i + 1]}
        for v in ins:
            if v not in used:
                self.cells[first].append(('L4_BUF', [(v, first, 0), (v, first + 1, 0)]))
        for p in self.pad[1:]:
            for v in ins:
                self.cells[p].append(('L4_BUF', [(v, p, 0), (v, p + 1, 0)]))

    def kids(self, v):
        """(source child, other child) of node v as (var, negated)."""
        r = self.sch.lits[v]
        i = self.sch.src[v]
        return (r[i] >> 1, r[i] & 1), (r[1 - i] >> 1, r[1 - i] & 1)

    def scramble(self, w):
        w = list(w)
        w[0] ^= 1
        for i in range(1, len(w) - 1, 2):
            w[i + 1] ^= w[i]
        return tuple(w)

    def node_name(self, v, node):
        return f'{self.nm[v]}_{node % self.R}'

    def present(self, node):
        """the signals on ring node `node` (0..R)."""
        n, R = self.N, self.R
        node = node % R if node != R else 0
        if node <= n:
            return [v for v in self.sch.signals() if self.sch.present(v, node)]
        if node <= 2 * n:
            return [v for v in self.sch.signals() if self.sch.present(v, 2 * n - node)]
        return list(range(1, self.sch.o.ni + 1))

    def values(self, word, node):
        """{var: bit} on ring node `node` for the lap whose inputs at node 0 were `word`."""
        val, _ = evaluate(self.g, word)
        if node > 2 * self.N:                                 # in the pad: scrambled after its first phase
            if node > self.pad[0]:
                w2 = self.scramble(word)
                val = {i + 1: b for i, b in enumerate(w2)}
        return {v: val[v] for v in self.present(node)}

    def tgates(self):
        return sum(TG[c] for p in range(2 * self.N) for c, _ in self.cells[p])


def ports(ring, pins):
    out = []
    for v, node, neg in pins:
        x = ring.node_name(v, node)
        out.append(f'n{x}T n{x}C {x}T {x}C' if neg else sig4(x))
    return ' '.join(out)


# vectors aa.cir's and aaend.cir's own control code reads (their plots and meters); kept when the bench saves only what it needs
LIB_VECTORS = ('v(16) v(17) v(20) v(21) v(p0) v(p1) v(p2) v(p3) v(q0) v(q1) v(q2) v(q3) v(s0) v(s1) v(s2) v(s3) v(gd) v(inv) '
               + ' '.join(f'v({n})' for n in list(range(110, 123)) + [210, 211, 212, 213] + list(range(310, 318)) + [516]
                          + list(range(710, 718)) + list(range(730, 738)))
               + ' i(v0) i(v1) i(v2) i(v3)')


CHUNK = 40          # check terms per `let` line: 2 operators each, far below ngspice's silent limit of about 500
LET_OPS = 400       # write_bench refuses a control-language `let` with more operators than this


def let_ops(line):
    """Logic and comparison operators in a control-language line (ngspice 47): a `let` with more than about 500 is
    dropped without a word (500 terms of 1 & 1 & ... work, 250 of (a eq 1) & ... ; 501 and 251 do not); sums are not
    limited (750 vectors added work)."""
    return len(re.findall(r'\s(?:eq|ne|gt|lt|ge|le|and|or)\s|[&|]', line.split('=', 1)[-1]))


def missing_vectors(text):
    """The v(x9...) a bench's .save list and .control read that are no net: x9.NAME must be a net of the ring, x9.xcolJ.NAME
    a net of column J (nodes inside a column were read at ring level, and every such check was silently void)."""
    s = text.lower()
    cols = {m_.group(1): set(m_.group(2).split()) for m_ in re.finditer(r'\.subckt (col\d+) (.*?)\n\.ends', s, re.S)}
    ring = set(re.search(r'\.subckt synring\d+ (.*?)\n\.ends', s, re.S).group(1).split())
    read = s[s.index('.control'):] + '\n'.join(re.findall(r'^\.save .*$', s, re.M))
    out = []
    for name in sorted(set(re.findall(r'v\(x9\.([a-z0-9_.]+)\)', read))):
        parts = name.split('.')
        if parts[-1] not in (cols.get(parts[0][1:], ()) if len(parts) == 2 else ring):
            out.append(name)
    return out


def write_bench(ring, name, m, periods, seed, outdir, save_all=False):
    R, N = ring.R, ring.N
    g = ring.g
    ni = ring.sch.o.ni
    rnd = random.Random(seed)
    ncol = R // 4
    words = [tuple(rnd.randint(0, 1) for _ in range(ni)) for _ in range(ncol)]   # the word each column holds at cycle -1
    cols = []
    for j in range(ncol):
        a, b = 4 * j, 4 * j + 4
        pin = ' '.join(sig4(ring.node_name(v, a)) for v in ring.present(a))
        pout = ' '.join(sig4(ring.node_name(v, b)) for v in ring.present(b))
        lines = [f'.SUBCKT COL{j} {pin} {pout} L0 L1 L2 L3 nsub psub']
        for node in range(a, b):                          # .ic: the column's word, mid-flight on its nodes 2 and 3
            vals = ring.values(words[j], node) if node % 4 in (2, 3) else {v: None for v in ring.present(node)}
            for v, x in vals.items():
                t, c = ('{gg}', '{vv}') if x in (None, 0) else ('{vv}', '{gg}')
                nt, nc = ('{gg}', '{vv}') if x in (None, 1) else ('{vv}', '{gg}')
                nn = ring.node_name(v, node)
                lines.append(f'.ic V({nn}T)={t} V({nn}C)={c} V(n{nn}T)={nt} V(n{nn}C)={nc}')
        for p in range(a, b):
            for i, (cell, pins) in enumerate(ring.cells[p]):
                lines.append(f'X{p}_{i} {ports(ring, pins)} {CLK[p % 4]} nsub psub {cell}')
        lines.append(f'.ENDS COL{j}')
        cols.append(('\n'.join(lines), pin, pout))
    top = [f'.SUBCKT SYNRING{m} L0 L1 L2 L3 nsub psub']
    for j, (_, pin, pout) in enumerate(cols):
        top.append(f'XCOL{j} {pin} {pout} L0 L1 L2 L3 nsub psub COL{j}')
    top.append(f'.ENDS SYNRING{m}')

    def node(v, nd, neg=False):           # a column's boundary nodes are the ring's nets; the others are inside the column
        col = '' if nd % 4 == 0 else f'xcol{(nd % R) // 4}.'
        return f'x9.{col}{"n" if neg else ""}{ring.node_name(v, nd)}'.lower()
    ctl = ['.control', f'if floor(pMD+.5) = {m}', 'let tck = pPer/8', 'let utfail = 0', 'let utn = 0']
    lagN, lag2N = N // 4, (2 * N) // 4
    ctl += ['let utk = 0', f'while utk lt 2*prds - {lag2N}',
            '  let utok = 0']                    # a vector that is not there leaves utok 0: a failure, never a silent pass

    def rd(var, v, nd, cyc, neg=False):
        return [f'  let utm = (time ge ({cyc}*4 + {nd % 4 + 1.25})*tck) & (time le ({cyc}*4 + {nd % 4 + 1.75})*tck)',
                f'  let {var} = {bit(node(v, nd))}', f'  let {var}n = {bit(node(v, nd, True))}']
    conds = []
    for i in range(1, ni + 1):
        ctl += rd(f'ui{i}', i, 0, 'utk') + rd(f'ur{i}', i, 2 * N, f'(utk+{lag2N})')
        conds += [f'(ui{i}n ne ui{i})', f'(ur{i}n ne ur{i})', f'(ur{i} eq ui{i})']
    ctl.append('  let uv0 = 0')
    for lhs, r0, r1 in g.ands:                              # the AIG in the control language
        lt = lambda l: (f'(uv{l >> 1} eq 0)' if l & 1 else f'uv{l >> 1}') if l >> 1 > ni else \
            ((f'(ui{l >> 1} eq 0)' if l & 1 else f'ui{l >> 1}') if l >> 1 else ('1' if l & 1 else '0'))   # noqa: E731
        ctl.append(f'  let uv{lhs >> 1} = {lt(r0)} & {lt(r1)}')
    for j, l in enumerate(g.outputs):
        v = l >> 1
        if v == 0:
            continue
        want = f'uv{v}' if v > ni else f'ui{v}'             # the node read is the variable itself; the output's inversion is wiring
        on = ring.sch.out_node(v)
        ctl += rd(f'uo{j}', v, on, f'(utk+{on // 4})')
        conds += [f'(uo{j}n ne uo{j})', f'(uo{j} eq {want})']
    # ngspice drops a `let` of more than about 500 operators without a word (250 terms of (a eq 1) & ...), so the
    # check is taken in chunks, each its own variable, reset every cycle: a chunk that is dropped stays 0, a failure
    chunks = [conds[c:c + CHUNK] for c in range(0, len(conds), CHUNK)]
    ctl += [f'  let utc{c} = 0' for c in range(len(chunks))]
    ctl += [f'  let utc{c} = {" & ".join(ch)}' for c, ch in enumerate(chunks)]
    ctl += [f'  let utok = {" & ".join(f"utc{c}" for c in range(len(chunks)))}', '  let utn = utn + 1', '  if utok eq 0',
            '    let utfail = utfail + 1',
            '    echo "UNIT FAIL ' + name + ' cycle $&utk : in ' + ''.join(f'$&ui{i}' for i in range(1, ni + 1)) + ' n '
            + ''.join(f'$&ui{i}n' for i in range(1, ni + 1)) + ' back ' + ''.join(f'$&ur{i}' for i in range(1, ni + 1))
            + ' out ' + ''.join(f'$&uo{j}$&uo{j}n' for j in range(len(g.outputs))) + '"', '  end', '  let utk = utk + 1', 'end',
            f'echo "UNITTEST {name}  $&utn checks  $&utfail failures"',
            'meas tran utEcy INTEG v(16) from=$&pPer to=$&pW', 'let utEcy = utEcy/$&pPds',
            f'echo "UTENERGY {name} yvar $&pyvar Ecy $&utEcy"',
            'gnuplot $dir4lal$&loop+S4$&pMD', f'+ title "4LAL {name} (synth4l) Md $&pMD, $&pHz Hz, $&pVdd V"',
            '+ v(p0)+22 v(p1)+20 v(p2)+18 v(p3)+16', '+ (integ(v(16))*5e12)+12                                    $ cumulative energy']
    off = 8
    for j, l in enumerate(g.outputs[:4]):
        if l >> 1:
            ctl.append(f'+ v({node(l >> 1, ring.sch.out_node(l >> 1))}T){off:+d}                       $ output {j}')
            off -= 2
    ctl += ['end', '.endc', '', '.inc aaend.cir']
    head = f"""
  Adiabatic Analysis (AA) application $ run interactively or with ngspice -b {name}.cir

.param M={m} CKT=3 Vp=1.9V   Hz=1e6    T=27  TST=2  wX=1  ww=500e-9   ll=150e-9   Cw=.01p     Cb=0       yl=0         yn=-1  yh=0        xl=-5e6     xn=1  xh=-5e6  periods={periods}  $ 4LAL {name} (synth4l.py)

.inc aa.cir
.inc 2L.cir
.inc 4L.cir

* {name}.cir -- M={m}: {g.name} built in 4LAL by synth/synth4l.py, Zulehner-19's fully pipelined style,
* schedule {"straightforward" if ring.sch.k is None else f"advanced, k = {ring.sch.k}"}: N = {N} stages, ring of {R} phases ({ncol} columns): forward cascade nodes 0..{N},
* reverse cascade {N}..{2 * N}, pad {2 * N}..{R} (its first phase scrambles the inputs). t-gates built {ring.tgates()} (both cascades),
* Zulehner-19's count for the same schedule {ring.sch.counted}. Checks every cycle: outputs at node {N} (or their last node, when the schedule
* decomputes them earlier) against the AIG of the inputs at node 0,
* the inputs back at node {2 * N}, every rail pair read complementary. Output written by a tool: regenerate, do not edit.
"""
    if not save_all:                    # a big ring holds every internal node in memory otherwise (i6: 225k nodes, 27 GB)
        need = set()
        rails = lambda v, nd: {f'v({node(v, nd)}t)', f'v({node(v, nd)}c)', f'v({node(v, nd, True)}t)', f'v({node(v, nd, True)}c)'}  # noqa
        for i in range(1, ni + 1):
            need |= rails(i, 0) | rails(i, 2 * N)
        for l in g.outputs:
            if l >> 1:
                need |= rails(l >> 1, ring.sch.out_node(l >> 1))
        vec = sorted(need) + LIB_VECTORS.split()
        head += '\n' + '\n'.join('.save ' + ' '.join(vec[i:i + 8]) for i in range(0, len(vec), 8)) + '\n'
    text = head + '\n' + '\n\n'.join(c for c, _, _ in cols) + '\n\n' + '\n'.join(top) + \
        f'\n\nX9 P0 P1 P2 P3 70 71 SYNRING{m}                                 $ M={m} {name}\n\n' + '\n'.join(ctl)
    missing = missing_vectors(text)
    if missing:                         # ngspice would refuse each read and count no failure: hours for nothing
        raise SystemExit(f'{name}: {len(missing)} vectors read by the checks are no net of the ring or its columns, e.g. {missing[:3]}')
    long_lets = [ln for ln in ctl if ln.lstrip().startswith('let ') and let_ops(ln) > LET_OPS]
    if long_lets:                       # ngspice would drop them silently
        raise SystemExit(f'{name}: {len(long_lets)} let lines with more than {LET_OPS} operators, e.g. {long_lets[0][:80]}')
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, name + '.cir')
    with open(path, 'w', newline='') as f:
        f.write(text.strip('\n').replace('\n', '\r\n') + '\r\n')
    return path, words


def static_check(ring, path, nwords=4096, nsnap=0, name=None):
    """The whole ring through the netlist: draw4l's Column per column subcircuit (which checks its own composition), chained,
    on every input word (beyond max(nwords, 4096) words, the benchmark's directed words and random words of mixed bias,
    tree4l.check_words, and every output must be seen at 0 and at 1): the outputs at node N against the AIG, the inputs at
    node 2N."""
    import draw4l
    subs = draw4l.read_subckts(os.path.join(LIB, '4L.cir'))
    subs.update(draw4l.read_subckts(os.path.join(COMMON, '2L.cir'), want={'PHAS2'}))
    sheet = draw4l.datasheet(os.path.join(LIB, '4L.cir'))
    cols = [draw4l.Column(path, f'COL{j}', subs, sheet) for j in range(ring.R // 4)]
    ni = ring.sch.o.ni
    words, _ = check_words(ni, max(nwords, 4096), 2, name)
    seen = {f'output {j}': set() for j, l in enumerate(ring.g.outputs) if l >> 1}
    key = lambda v, nd: ((f'{ring.node_name(v, nd)}T', f'{ring.node_name(v, nd)}C'),            # noqa: E731
                         (f'n{ring.node_name(v, nd)}T', f'n{ring.node_name(v, nd)}C'))
    inkeys = [[col.lines[L]['keys'][0] for L in col.ins] for col in cols]
    snaps = [[] for _ in cols]                            # the words reaching each column (--draw), its input lines related
    for w in words:
        val = {key(i + 1, 0): b for i, b in enumerate(w)}
        for j, col in enumerate(cols):
            if len(snaps[j]) < nsnap:
                snaps[j].append({k: val[k] for k in inkeys[j]})
            for d in col.insts:
                c, ports_ = d['cell'], d['ports']
                pv = lambda s_: val[ports_[s_][0]] ^ (ports_[s_][1] < 0)                    # noqa: E731
                x = tuple(pv(s[0]) for s in c.gin)
                if x not in d['tab']:
                    raise ValueError(f'{col.col} {d["name"]} ({c.name}) is given {x}, not a legal word, inputs {w}')
                for s, b in zip(c.outs, d['tab'][x]):
                    val[ports_[s[0]][0]] = b ^ (ports_[s[0]][1] < 0)
        _, outs = evaluate(ring.g, w)
        for j, l in enumerate(ring.g.outputs):
            if l >> 1 and val[key(l >> 1, ring.sch.out_node(l >> 1))] ^ (l & 1) != outs[j]:
                raise ValueError(f'output {j} wrong at node {ring.sch.out_node(l >> 1)} for inputs {w}')
            if l >> 1:
                seen[f'output {j}'].add(outs[j])
        back = tuple(val[key(i + 1, 2 * ring.N)] for i in range(ni))
        if back != w:
            raise ValueError(f'the reverse cascade returns {back} for inputs {w}')
        if tuple(val[key(i + 1, 0)] for i in range(ni)) != ring.scramble(w):     # node R is node 0: the pad wrote it
            raise ValueError(f'the pad gives {[val[key(i + 1, 0)] for i in range(ni)]}, not the scramble of {w}')
    both_values(seen)
    return len(words), cols, snaps


def run_ngspice(path, freq=None):
    """Run the bench in ngspice in out/run/<bench>/; returns ngspice's exit status and the result lines of its log."""
    bench = os.path.basename(path)
    work = os.path.join(OUT, 'run', os.path.splitext(bench)[0] + (f'_{freq}' if freq else ''))
    prepare(path, work, freq)
    r = subprocess.run([ngspice(), '-b', bench], cwd=work, capture_output=True, text=True, errors='replace')
    log = r.stdout + r.stderr
    open(os.path.join(work, 'log.txt'), 'w').write(log)
    cleanup(work, bench)
    return r.returncode, summary(log)


def main():
    import draw4l
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('source', help="'fa' (the built-in full adder) or an AIG: a path, or a name in benchmarks/aig")
    ap.add_argument('--k', default='sf', help="'sf' straightforward (default), 'paper' (Table 1's k), or a number")
    ap.add_argument('--name')
    ap.add_argument('--m', type=int, default=805)
    ap.add_argument('--periods', type=int, default=10)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--run', action='store_true', help='run it in ngspice')
    ap.add_argument('--freq')
    ap.add_argument('--save-all', action='store_true', help='let ngspice keep every vector (the GUI; small rings only)')
    ap.add_argument('--words', type=int, default=4096, help='input words for the static check: every word when 2^inputs <= max(N, 4096), else N random words')
    ap.add_argument('--element', choices=('frank', 'zulehner'), default='frank',
                    help="the AND element: 'frank' (L4_ANDG, 6 t-gates, default) or 'zulehner' (L4_ANDZ, Zulehner-19's series AND, 8)")
    ap.add_argument('--draw', nargs='?', const='all', help="draw the ring's columns with draw4l (all, or a list: 0,3); 'ring': the whole ring in one picture "
                                                                 "(draw4l.draw_ring, opt-in, *_ring.png)")
    ap.add_argument('--draw-style', choices=('qc', 'gates'), default='qc',
                    help="with --draw: draw4l's style; 'gates' (opt-in, *_g.png) draws as G_FA_qc reads (draw4l.py --style)")
    a = ap.parse_args()
    names = None
    if a.source == 'fa':
        g, names, _ = full_adder()
    else:
        p = a.source if os.path.isfile(a.source) else os.path.join(AIG, a.source + '.aag')
        g = aiger.read(p)
        g.name = os.path.splitext(os.path.basename(p))[0]
    if a.k == 'sf':
        k = None
    elif a.k == 'paper':
        from table1 import TABLE1
        k = TABLE1[g.name][8]
    else:
        k = int(a.k)
    sch = Schedule(g, k, a.element == 'frank')
    ring = Ring(sch, names)
    name = a.name or f'S4{"Z" if a.element == "zulehner" else ""}_{g.name.upper()}' + ('' if k is None else f'_K{k}')
    outdir = os.path.join(OUT, 'synth4l', name)
    path, words = write_bench(ring, name, a.m, a.periods, a.seed, outdir, a.save_all)
    built = ring.tgates()
    print(f'{name}: {g.ni} inputs, {len(g.outputs)} outputs, {len(sch.o.nodes)} nodes, N = {sch.n}, ring {ring.R} phases; '
          f't-gates built {built}, counted (Zulehner-19, same schedule) {sch.counted}, built/counted {built / sch.counted:.3f}'
          + (f'; kept one stage longer for Frank\'s form: {len(sch.extended)} nodes' if sch.extended else ''))
    early = [j for j, l in enumerate(g.outputs) if l >> 1 and sch.out_node(l >> 1) < sch.n]
    if early:
        print(f'  {len(early)} of {len(g.outputs)} outputs decomputed before node {sch.n} by the schedule (an output is marked only at a level '
              f'that is a multiple of k, as Table 1 counts it): read at their last nodes {sorted({sch.out_node(g.outputs[j] >> 1) for j in early})}')
    print(f'  wrote {os.path.relpath(path, ROOT)}')
    n, cols, snaps = static_check(ring, path, a.words, 256 if a.draw else 0, g.name)
    print(f'  static: {n} input words through the netlist (every cell switch-level, chained column by column; every output seen at 0 '
          f'and at 1): outputs at node {ring.N}'
          f'{" (or their last)" if early else ""} = AIG, '
          f'inputs restored at node {2 * ring.N}, pad = scramble')
    if a.draw == 'ring':                        # the whole ring in one picture (draw4l.draw_ring)
        outdir_d = os.path.join(OUT, 'draw4l', 'synth')
        view = draw4l.RingView(cols)
        key = lambda v, nd: ((f'{ring.node_name(v, nd)}T', f'{ring.node_name(v, nd)}C'),            # noqa: E731
                             (f'n{ring.node_name(v, nd)}T', f'n{ring.node_name(v, nd)}C'))
        outs = [(j, l, view.key2line[key(l >> 1, sch.out_node(l >> 1))], sch.out_node(l >> 1))
                for j, l in enumerate(g.outputs) if l >> 1]
        marks = {}
        for j, l, gl, nd in outs:
            marks.setdefault(nd, []).append((gl, f'out{j} = ' + ('-' if l & 1 else '') + view.lines[gl]['name']))
        names_in = [view.lines[x]['name'] for x in view.inputs]
        if names_in != ring.inames[:len(names_in)]:
            raise SystemExit(f'the ring view\'s input lines are {names_in}, not the ring\'s inputs')
        rnd = random.Random(3)
        ws = list(itertools.product((0, 1), repeat=g.ni)) if 2 ** g.ni <= a.words else \
            [tuple(rnd.randint(0, 1) for _ in range(g.ni)) for _ in range(a.words)]
        for w in ws:                            # the drawing's gates against the AIG, the scramble, and every return to rest
            snaps, end = view.eval(w, {nd for j, l, gl, nd in outs})
            _, want = evaluate(g, w)
            for j, l, gl, nd in outs:
                if snaps[nd][gl] ^ (l & 1) != want[j]:
                    raise SystemExit(f'ring view: output {j} wrong for inputs {w}')
            if sorted(end) != sorted(view.inputs) or tuple(end[x] for x in view.inputs) != ring.scramble(w):
                raise SystemExit(f'ring view: the lines at the end are not the scramble of the inputs, inputs {w}')
        R = ring.R
        secs = [(0, ring.N, f'forward cascade, nodes 0-{ring.N}'), (ring.N, 2 * ring.N, f'reverse cascade, nodes {ring.N}-{2 * ring.N}')]
        if R > 2 * ring.N:
            secs.append((2 * ring.N, R, 'pad'))
        png = draw4l.draw_ring(view, outdir_d, name,
                               title=f'{name}: the whole ring in one picture, {R} phases, {view.nrows} rows '
                                     f'({len(view.lines)} lines), {ring.tgates()} t-gates',
                               marks=marks, sections=secs,
                               notes=[f'the outputs are read at node {ring.N}; every line but the inputs is back at rest by node '
                                      f'{2 * ring.N}; the pad scrambles the inputs for the next lap',
                                      f'checked: the gates drawn give the AIG\'s outputs on {len(ws)} input words, every line '
                                      'is returned to rest by the function drawn, and the inputs end scrambled as the pad does'])
        print(f'  ring: {len(view.ops)} operations, {len(view.lines)} lines in {view.nrows} rows; {len(ws)} words agree -> '
              f'{os.path.relpath(png, ROOT)}')
    elif a.draw:                                # draw4l --bench's pictures, each column checked on the words that reach it
        outdir_d = os.path.join(OUT, 'draw4l', 'synth')
        for j, col in enumerate(cols):
            if a.draw != 'all' and str(j) not in a.draw.split(','):
                continue
            samples = col.check(snaps[j])
            H_, W_ = col.size()
            png = draw4l.draw_column(col, samples, outdir_d, True, a.draw_style)
            print(f'  COL{j}: {len(col.insts)} cells, {len(col.rows)} lines, {H_} x {W_}; {len(samples)} words agree -> '
                  f'{os.path.relpath(png, ROOT)}')
    if a.run:
        rc, lines = run_ngspice(path, a.freq)
        print(f'  ngspice exit {rc}')
        for ln in lines:
            print('   ', ln)


if __name__ == '__main__':
    main()
