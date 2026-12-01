"""schem_wide4l.py -- the forward cascade of a bolt-on 4LAL ring (synth_wide4l.py) drawn as a schematic:
data flowing left to right, one sand column per phase, each bolt-on drawn as AND / OR / XOR gates with
bubbles, wires routed through channels at the nodes between the phases (trunks with a dot at each branch).

    python draw/schem_wide4l.py [NAME] [--K 5] [--ticks] [--no-xor]
        ->  out/draw/W4_<NAME>_K<K>_schem[_ticks].png

A bolt-on is built as two twinned networks from its phase's clock (BDDs, series-parallel only by accident), so its drawing is a
rewrite of its function, not of its t-gates: the smallest formula found over AND, OR and XOR (XOR left out with --no-xor), every
inversion free (a bubble: in 4LAL the rail pairs exchanged). Formulas come from disjoint-support decomposition (f = g(X) op h(Y)),
with a minimal sum of products of f or not f where none exists; the fewest literals win, then the fewest gates, then the fewest
bubbles. The reverse cascade mirrors the forward one and is not drawn (it is checked by synth_wide4l and in ngspice).
--buffers: a small buffer triangle on a wire in each phase it only passes through: the line carried across that phase on a buffer (L4_BUF, 8
t-gates). Lines carried on past their last reader to node N (the straightforward schedule) are counted in the notes, not drawn.

Checked before drawing: each gate's drawn formula against its subcircuit in the bench's .cir, switch level, as wired by its
forward instance (every fanin word, switches alone and twins alone: switch_check); the drawing as routed (each pin evaluated from
the wire it is drawn on) against the benchmark's BLIF on every input word.
"""
import argparse
import itertools
import json
import os
import random
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import BENCHMARKS, BLIF, OUT  # noqa: E402
from synth_wide4l import WRing, switch_check  # noqa: E402
import synth_wide4l  # noqa: E402
from draw_wide4l import sop  # noqa: E402
import lutmap  # noqa: E402
import gates4l as D  # noqa: E402
from gates4l import Canvas, and_shape, or_shape, or_back, body_h, P, GW, LW, TP, LINE, BLUE  # noqa: E402
from draw4l import TINTS, GREY, wrap  # noqa: E402

XORGAP = 7                    # the XOR symbol's second back curve, left of the OR body


# --------------------------------------------------------------------------------------------------------------- formulas
# ('L', signal, neg) | (op, [children], neg), op in AND, OR, XOR; neg: a bubble on the output (a leaf: at the pin)

def ev(f, val):
    if f[0] == 'L':
        return val[f[1]] ^ f[2]
    vs = [ev(c, val) for c in f[1]]
    r = all(vs) if f[0] == 'AND' else any(vs) if f[0] == 'OR' else sum(vs) % 2
    return int(r) ^ f[2]


def leaves(f):
    return [f] if f[0] == 'L' else [x for c in f[1] for x in leaves(c)]


def ngates(f):
    return 0 if f[0] == 'L' else 1 + sum(ngates(c) for c in f[1])


def nbub(f):
    return int(f[2]) + (0 if f[0] == 'L' else sum(nbub(c) for c in f[1]))


def depth(f):
    return 0 if f[0] == 'L' else 1 + max(depth(c) for c in f[1])


def neg(f):
    return f[:2] + (not f[2],)


def flatten(f):
    if f[0] == 'L':
        return f
    flat = []
    for c in (flatten(c) for c in f[1]):
        flat.extend(c[1] if c[0] == f[0] and not c[2] else [c])
    return (f[0], flat, f[2])


def realize(f, p):
    """f's value XOR p drawn with the fewest bubbles: each AND / OR as itself or as its De Morgan dual, each XOR with its
    bubbles gathered where they cost least. Returns (bubbles, gates after flattening, formula)."""
    if f[0] == 'L':
        g = ('L', f[1], bool(f[2] ^ p))
        return (int(g[2]), 0, g)
    op, kids, c = f[0], f[1], bool(f[2] ^ p)
    if op == 'XOR':
        # a kid delivered as its value XOR q; the output's bubble b makes up the parity: b = c XOR (sum of q)
        ks, qs, free = [], [], []
        for k in kids:
            if k[0] == 'L':                                 # a leaf enters plain; its inversion joins the parity
                ks.append(('L', k[1], False))
                qs.append(int(k[2]))
                continue
            r0, r1 = realize(k, 0), realize(k, 1)
            q = int(r1[:2] < r0[:2])
            if r0[:2] == r1[:2]:
                free.append(len(ks))
            ks.append((r1 if q else r0)[2])
            qs.append(q)
        b = (c + sum(qs)) % 2
        if b and free:                                      # a kid that costs the same either way takes the bubble
            j = free[0]
            ks[j] = realize(kids[j], 1 - qs[j])[2]
            b = 0
        g = flatten(('XOR', ks, bool(b)))
        return (nbub(g), ngates(g), g)
    dual = {'AND': 'OR', 'OR': 'AND'}[op]
    opts = []
    for o, q, b in ((op, 0, c), (dual, 1, not c)):
        g = flatten((o, [realize(k, q)[2] for k in kids], bool(b)))
        opts.append((nbub(g), ngates(g), o != op, g))
    best = min(opts, key=lambda t: t[:3])
    return (best[0], best[1], best[3])


def normalize(f):
    """Flatten like operators and place every bubble where the fewest are needed (De Morgan, XOR parity)."""
    g = realize(f, 0)[2]
    return g


def text(f, top=True, nm=lambda s: s):
    if f[0] == 'L':
        return ('-' if f[2] else '') + nm(f[1])
    sep = {'AND': '.', 'OR': ' + ', 'XOR': ' XOR '}[f[0]]
    s = sep.join(text(c, False, nm) for c in f[1])
    if f[2]:
        return f'-({s})'
    return s if top or f[0] == 'AND' else f'({s})'


def cost(f):
    return (len(leaves(f)), ngates(f), nbub(f), depth(f))


def reduce_support(tt, vs):
    n = len(vs)
    keep = [j for j in range(n) if any(tt[w] != tt[w ^ (1 << j)] for w in range(1 << n))]
    if len(keep) == n:
        return tuple(tt), tuple(vs)
    t2 = tuple(tt[sum(((w >> i) & 1) << j for i, j in enumerate(keep))] for w in range(1 << len(keep)))
    return t2, tuple(vs[j] for j in keep)


MEMO = {}


def formula(tt, vs, xor=True):
    """The best formula found for truth table tt over signals vs (bit j of the index is vs[j])."""
    tt, vs = reduce_support(tt, vs)
    key = (tt, vs, xor)
    if key in MEMO:
        return MEMO[key]
    n = len(vs)
    if n == 0:
        raise ValueError('a constant gate')
    if n == 1:
        return ('L', vs[0], tt[1] == 0)
    cands = []
    for comp in (0, 1):                                     # sums of products of f and of not f
        cubes = sop([b ^ comp for b in tt], n)
        terms = []
        for c in cubes:
            lits = [('L', vs[j], v == 0) for j, v in enumerate(c) if v is not None]
            terms.append(lits[0] if len(lits) == 1 else ('AND', lits, False))
        cands.append(normalize(terms[0] if len(terms) == 1 and comp == 0 else
                               (terms[0][:2] + (not terms[0][2],)) if len(terms) == 1 else ('OR', terms, bool(comp))))
    for mask in range(1, (1 << n) - 1, 2):                  # disjoint decompositions f = g(X) op h(Y), var 0 in X
        X = [j for j in range(n) if mask >> j & 1]
        Y = [j for j in range(n) if not mask >> j & 1]
        rows = []
        for ax in range(1 << len(X)):
            rows.append(tuple(tt[sum(((ax >> i) & 1) << j for i, j in enumerate(X)) |
                                 sum(((ay >> i) & 1) << j for i, j in enumerate(Y))] for ay in range(1 << len(Y))))
        dist = sorted(set(rows))
        if len(dist) != 2:
            continue
        a, b = dist
        gx = tuple(int(r == b) for r in rows)
        sub = lambda t, idx: formula(t, tuple(vs[j] for j in idx), xor)         # noqa: E731
        if all(p != q for p, q in zip(a, b)):
            if xor:
                cands.append(normalize(('XOR', [sub(gx, X), sub(a, Y)], False)))
        elif not any(a):
            cands.append(normalize(('AND', [sub(gx, X), sub(b, Y)], False)))
        elif all(b):
            cands.append(normalize(('OR', [sub(gx, X), sub(a, Y)], False)))
    best = min(cands, key=cost)
    for w in range(1 << n):
        assert ev(best, {v: (w >> j) & 1 for j, v in enumerate(vs)}) == tt[w], (vs, best)
    MEMO[key] = best
    return best


# ----------------------------------------------------------------------------------------------------- the netlist check

def netlist_check(ring, cir, forms):
    """Each forward instance in the bench: its subcircuit as written, switch level, against the drawn formula, as wired."""
    src = open(cir, errors='replace').read()
    subs = {}
    for m in re.finditer(r'^\.SUBCKT\s+(\S+)(.*?)^\.ENDS', src, re.S | re.M | re.I):
        subs[m.group(1).upper()] = m.group(0)
    insts = [ln.split() for ln in src.splitlines() if re.match(r'^XW', ln, re.I)]
    sig_of = {}
    for v in ring.sigs:
        for node in range(ring.R):                          # node R is node 0 (a ring)
            sig_of[(ring.node_name(v, node) + 'T').upper()] = (v, node)
    nw = 0
    for v, f in forms.items():
        model = f'W_{ring.nm[v]}'.upper()
        text_ = subs[model]
        ports = text_.split('\n')[0].split()[2:]
        s = ring.lev[v]
        found = None
        for ins in insts:
            if ins[-1].upper() != model:
                continue
            pm = dict(zip(ports, ins[1:-1]))
            if sig_of.get(pm['yoT'].upper()) == (v, s):
                found = pm
        if found is None:
            raise SystemExit(f'{v}: no forward instance writing node {s} in {cir}')
        n = len(ring.luts[v][0])
        fan = []
        for j in range(n):
            sv, node = sig_of[found[f'f{j}iT'].upper()]
            sq, nq = sig_of[found[f'f{j}qT'].upper()]
            if node != s - 1 or (sq, nq) != (sv, s + 1):
                raise SystemExit(f'{v}: fanin {j} wired to {sv}@{node} and twin {sq}@{nq}')
            fan.append(sv)
        tt = [ev(f, {x: (w >> j) & 1 for j, x in enumerate(fan)}) for w in range(1 << n)]
        switch_check(text_.replace('\r', ''), n, tt)
        nw += 1 << n
    return nw


# ------------------------------------------------------------------------------------------------------------------- layout

class Tree:
    """One bolt-on's formula placed as gates: depth 0 the root (rightmost)."""

    def __init__(self, v, f):
        self.v, self.f = v, f
        self.gates = []           # (depth, y, op, neg, pins[(y, 'L'|'G', payload)])
        self.leaves = []          # (y, signal, neg, gate index)
        self.depth = 1

    def band(self, f):
        if f[0] == 'L':
            return P
        return sum(self.band(c) for c in f[1]) + 0.3 * P * (len(f[1]) - 1)

    def place(self, top):
        self.gates, self.leaves = [], []
        self.top = top
        self.y = self._place(self.f, top, 0)[0]
        return self

    def _place(self, f, top, d):
        self.depth = max(self.depth, d + 1)
        gi = len(self.gates)
        self.gates.append(None)
        cur, pins = top, []
        for c in f[1]:
            if c[0] == 'L':
                y = cur + P / 2
                pins.append((y, 'L', c))
                self.leaves.append((y, c[1], c[2], gi))
                cur += P
            else:
                cy, ci = self._place(c, cur, d + 1)
                pins.append((cy, 'G', ci))
                cur += self.band(c)
            cur += 0.3 * P
        y = (pins[0][0] + pins[-1][0]) / 2
        self.gates[gi] = (d, y, f[0], f[2], pins)
        return y, gi


def gate_x(colright, d):
    return colright - (d + 1) * LW + (LW - GW) - 12


def pin_x(xb, op, gy, py, bh):
    if op == 'OR':
        return or_back(xb, gy, py, bh)
    if op == 'XOR':
        return or_back(xb - XORGAP, gy, py, bh)
    return xb


def route_channel(nets):
    """nets: {signal: (left y, [right ys])}. Tracks left to right, PC-board style: trunks that do not overlap share a track;
    where a net leaves at the height another arrives at, the leaving one's track is to the left. Returns {signal: track or
    None (straight), a track, or (left track, right track, jog height) for a net doglegged to break a cycle of these
    constraints}, number of tracks."""
    tol = P * 0.3
    track, parts = {}, {}                                 # part id -> (left y, right ys, owner)
    for s, (yl, yrs) in nets.items():
        if len(yrs) == 1 and abs(yrs[0] - yl) < 0.5:
            track[s] = None
        else:
            parts[(s, 'W')] = (yl, list(yrs), s)
    every_y = [y for yl, yrs in nets.values() for y in [yl] + list(yrs)]
    span = lambda p: (min([parts[p][0]] + parts[p][1]), max([parts[p][0]] + parts[p][1]))   # noqa: E731

    def before_of():
        """p must be left of each q in before[p]: p leaves at the height q arrives at"""
        return {p: {q for q in parts if parts[q][2] != parts[p][2] and any(abs(parts[p][0] - yr) < tol for yr in parts[q][1])}
                for p in parts}
    before = before_of()
    placed, tracks = {}, []
    left = set(parts)
    while left:
        ready = sorted([p for p in left if not any(p in before[q] for q in left if q != p)], key=span)
        if not ready:                                       # a cycle: dogleg one net, its jog at a height no other wire uses
            p = min((q for q in left if q[1] == 'W'), key=lambda q: span(q)[1] - span(q)[0])
            yl, yrs, s = parts.pop(p)
            left.discard(p)
            mine = [yl] + yrs
            others = [y for y in every_y if y not in mine]
            ym = next(yl + sg * d for d in range(int(tol) + 1, 20 * P) for sg in (1, -1)
                      if all(abs(yl + sg * d - y) >= tol for y in others))
            parts[(s, 'L')], parts[(s, 'R')] = (yl, [ym], s), (ym, yrs, s)
            left |= {(s, 'L'), (s, 'R')}
            before = before_of()
            continue
        k = len(tracks)
        tracks.append([])
        for p in ready:
            lo, hi = span(p)
            if all(hi < a - tol or lo > b + tol for a, b in tracks[k]):
                tracks[k].append((lo, hi))
                placed[p] = k
                left.discard(p)
            # the rest wait for a later track (their constraints still hold, they only move right)
    for (s, kind), k in placed.items():
        if kind == 'W':
            track[s] = k
        elif kind == 'L':
            track[s] = (k, placed[(s, 'R')], parts[(s, 'L')][1][0])
    return track, len(tracks)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name', nargs='?', default='ti74181')
    ap.add_argument('--K', type=int, default=5)
    ap.add_argument('--buffers', '--ticks', dest='ticks', action='store_true',
                    help='a small buffer triangle in each phase a wire only passes through')
    ap.add_argument('--words', type=int, default=20000, help='random input words for the check beyond 16 inputs')
    ap.add_argument('--no-xor', action='store_true', help='AND and OR only')
    ap.add_argument('--sweeps', type=int, default=24)
    ap.add_argument('--maxgap', type=float, default=0.5 * P,
                    help='the most white space between neighbors in a column, px (default half a pin pitch); --aligned: no limit')
    ap.add_argument('--aligned', dest='maxgap', action='store_const', const=None,
                    help='each item as near its wires as the column order allows (the first layout: gaps where alignment wants them)')
    ap.add_argument('--keep', action='store_true',
                    help="also write the picture beside the ring's deck, benchmarks/W4_<NAME>_K<K>/W4_<NAME>_K<K>_schem.png "
                         '(the copy the benchmark table links to; default options only)')
    a = ap.parse_args()
    ring = WRing(a.name, a.K)
    N, ins, outs, lev, luts = ring.N, ring.ins, ring.outs, ring.lev, ring.luts
    short = {v: (v if v in ins or v in outs else v.replace('new_', '').rstrip('_')) for v in ring.sigs}
    name = f'W4_{a.name.upper()}_K{a.K}'
    cir = os.path.join(BENCHMARKS, name, name + '.cir')
    if not os.path.exists(cir):
        raise SystemExit(f'{cir} not found: build the ring first (synth_wide4l.py {a.name} --K {a.K})')

    # each bolt-on as a formula over its fanins, checked against its subcircuit as the bench wires it
    forms = {v: formula(tuple(tt), tuple(fi), not a.no_xor) for v, (fi, tt) in luts.items()}
    forms = {v: (f if f[0] != 'L' else ('AND', [f], False)) for v, f in forms.items()}
    nsw = netlist_check(ring, cir, forms)

    # series switches and t-gates of each bolt-on's networks (from its BDD: an edge is a switch, its twin in parallel)
    def longest(c, live, nodes):
        if c[0] == 'T':
            return 0 if c[1] == live else -99
        v_, lo, hi = nodes[c[1]]
        return 1 + max(longest(lo, live, nodes), longest(hi, live, nodes))
    series = {v: max(longest(g['root'], 1, g['nodes']), longest(g['root'], 0, g['nodes'])) for v, g in ring.gates.items()}

    # columns: -1 inputs, 0..N-1 the phases (a gate of level s in phase s-1), N outputs
    col = {v: -1 if v in ins else lev[v] - 1 for v in ring.sigs}
    readers = {v: set() for v in ring.sigs}
    for v, (fi, tt) in luts.items():
        for x in fi:
            readers[x].add(col[v])
    for o in outs:
        readers[o].add(N)
    last = {v: max(readers[v]) if readers[v] else col[v] for v in ring.sigs}     # an input nothing reads ends where it starts
    # items per column: ('G', v) a gate, ('F', v) a wire passing through, ('I', v) an input, ('O', v) an output pin
    items = {-1: [('I', v) for v in ins], N: [('O', o) for o in outs]}
    for k in range(N):
        items[k] = [('G', v) for v in sorted(luts) if col[v] == k] + \
                   [('F', v) for v in ring.sigs if col[v] < k < last[v]]
    trees = {v: Tree(short[v], forms[v]) for v in luts}

    # vertical spacing (Erik, 2026-11-25: bundles of horizontal wires as tight as the vertical tracks, no empty gaps): a wire passing
    # through a phase FH tall, an input or output IH (room for its name), gaps GAPG next to a bolt-on, GAPF between wires
    GAPG, GAPF, FH, IH = 0.45 * P, 0.15 * P, 0.45 * P, 0.5 * P

    def heights(it):
        return trees[it[1]].band(forms[it[1]]) if it[0] == 'G' else FH if it[0] == 'F' else IH

    def gap(k, i):
        return GAPG if (items[k][i][0] == 'G' or items[k][i - 1][0] == 'G') else GAPF if items[k][i][0] == 'F' else 0.25 * P

    def stacked():
        """each item's top, stacked in order, every column centered on the tallest"""
        tops, hs = {}, {}
        for k in range(-1, N + 1):
            y = 0.0
            for i, it in enumerate(items[k]):
                y += gap(k, i) if i else 0
                tops[(k, it)] = y
                y += heights(it)
            hs[k] = y
        H = max(hs.values())
        return {(k, it): t + (H - hs[k]) / 2 for (k, it), t in tops.items()}

    def geometry(tops=None):
        tops = tops or stacked()
        pos = {}                                            # (column, item) -> the y of the wire it drives
        for (k, it), t in tops.items():
            pos[(k, it)] = trees[it[1]].place(t).y if it[0] == 'G' else t + heights(it) / 2
        H = max(t + heights(it) for (k, it), t in tops.items())
        return pos, H

    def src_item(v, k):
        """the item in column k-1 that carries v to column k"""
        return ('I', v) if col[v] == -1 and k == 0 else ('G', v) if col[v] == k - 1 else ('F', v)

    def channel_nets(k, pos):
        """channel k (left of column k): {v: (left y, [right ys], [(item, pin index)])}"""
        nets = {}
        for it in items[k]:
            if it[0] == 'G':
                tr = trees[it[1]]
                for li, (ly, sname, ng, gi) in enumerate(tr.leaves):
                    v = next(x for x in luts[it[1]][0] if short[x] == sname or x == sname)
                    nets.setdefault(v, [None, [], []])
                    nets[v][1].append(ly)
                    nets[v][2].append((it, li))
            else:
                v = it[1]
                nets.setdefault(v, [None, [], []])
                nets[v][1].append(pos[(k, it)])
                nets[v][2].append((it, None))
        for v in nets:
            nets[v][0] = pos[(k - 1, src_item(v, k))]
        return nets

    def score(pos):
        tot = 0.0
        for k in range(0, N + 1):
            for v, (yl, yrs, _) in channel_nets(k, pos).items():
                tot += max([yl] + yrs) - min([yl] + yrs)
        return tot

    # ordering: barycenter sweeps (Sugiyama), keeping the best by total trunk length
    best = None
    for sweep in range(a.sweeps):
        pos, _ = geometry()
        sc = score(pos)
        if best is None or sc < best[0] - 1e-6:
            best = (sc, {k: list(v) for k, v in items.items()})
        rng = range(0, N + 1) if sweep % 2 == 0 else range(N - 1, -2, -1)
        for k in rng:
            pos, _ = geometry()
            bary = {}
            for it in items[k]:
                ys = []
                if sweep % 2 == 0:                         # toward the drivers (column k-1)
                    nets = channel_nets(k, pos)
                    for v, (yl, yrs, who) in nets.items():
                        if any(w[0] == it for w in who):
                            ys.append(yl)
                else:                                       # toward the readers (column k+1)
                    if k + 1 <= N:
                        for v, (yl, yrs, who) in channel_nets(k + 1, pos).items():
                            if src_item(v, k + 1) == it:
                                ys += yrs
                bary[it] = sum(ys) / len(ys) if ys else pos.get((k, it), 0)
            items[k].sort(key=lambda it: bary[it])
    items = best[1]

    # heights: each column in its order, every item as near as it can be to the wires it meets (an isotonic fit with spacing)
    def pava(t):
        blocks = []                                         # [sum, count]
        for x in t:
            blocks.append([x, 1])
            while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
                s, c = blocks.pop()
                blocks[-1][0] += s
                blocks[-1][1] += c
        out = []
        for s, c in blocks:
            out += [s / c] * c
        return out

    def wants(k, tops):
        pos, _ = geometry(tops)
        want = {it: [] for it in items[k]}
        if k >= 0:
            for v, (yl, yrs, who) in channel_nets(k, pos).items():
                for yr, (it, li) in zip(yrs, who):
                    want[it].append(yl - (yr - tops[(k, it)]))
        if k + 1 <= N:
            for v, (yl, yrs, who) in channel_nets(k + 1, pos).items():
                it = src_item(v, k + 1)
                for yr in yrs:
                    want[it].append(yr - (yl - tops[(k, it)]))
        return want

    tops = stacked()
    pos, _ = geometry(tops)
    best = (score(pos), dict(tops))
    for sweep in range(40):
        ks = list(range(-1, N + 1)) if sweep % 2 == 0 else list(range(N, -2, -1))
        for k in ks:
            want = wants(k, tops)
            s, acc = [], 0.0
            for i, it in enumerate(items[k]):
                acc += (gap(k, i) + heights(items[k][i - 1])) if i else 0
                s.append(acc)
            t = [(sum(want[it]) / len(want[it]) if want[it] else tops[(k, it)]) - s[i] for i, it in enumerate(items[k])]
            z = pava(t)
            for i, it in enumerate(items[k]):
                tops[(k, it)] = z[i] + s[i]
            if a.maxgap is not None:                        # close the gaps beyond maxgap, then place the column as a whole
                for i in range(1, len(items[k])):
                    need = tops[(k, items[k][i - 1])] + heights(items[k][i - 1]) + gap(k, i)
                    tops[(k, items[k][i])] = min(tops[(k, items[k][i])], need + a.maxgap)
                res = sorted(sum(want[it]) / len(want[it]) - tops[(k, it)] for it in items[k] if want[it])
                if res:
                    sh = res[len(res) // 2]
                    for it in items[k]:
                        tops[(k, it)] += sh
        pos, _ = geometry(tops)
        sc = score(pos)
        if sc < best[0] - 1e-6:
            best = (sc, dict(tops))
    tops = best[1]

    # no two nets' horizontals at one height in a channel: collinear wires read as one. Move the reading item a little.
    SEP = P * 0.3                   # = the router's tolerance: a pair left closer only constrains the tracks' order

    def clashes(pos):
        """(column, item) pairs with a wire collinear with another net's in a channel: its pin (channel k) or its output
        (channel k+1)"""
        bad = []
        for k in range(0, N + 1):
            nets = channel_nets(k, pos)
            lefts = [(yl, v) for v, (yl, yrs, who) in nets.items()]
            for v, (yl, yrs, who) in nets.items():
                for yr, (it, li) in zip(yrs, who):
                    if any(v2 != v and abs(yr - yl2) < SEP for yl2, v2 in lefts):
                        bad.append((k, it))
        return list(dict.fromkeys(bad))

    def nclash(pos):
        n = 0
        for k in range(0, N + 1):
            nets = channel_nets(k, pos)
            lefts = [(yl, v) for v, (yl, yrs, who) in nets.items()]
            n += sum(1 for v, (yl, yrs, who) in nets.items() for yr in yrs for yl2, v2 in lefts if v2 != v and abs(yr - yl2) < SEP)
        return n

    # One pass, left to right: an item's pins in channel k meet only column k-1's wires, which are settled by then. Each item
    # takes the smallest move that clears its pins, within its room; failing that, the smallest move down, pushing the rest.
    def pin_offsets(k, it):
        if it[0] != 'G':
            return [(heights(it) / 2, it[1])]
        tr = trees[it[1]].place(tops[(k, it)])
        return [(ly - tops[(k, it)], next(x for x in luts[it[1]][0] if x == s)) for ly, s, ng, gi in tr.leaves]
    for k in range(0, N + 1):
        pos, _ = geometry(tops)
        lefts = [(pos[(k - 1, src_item(v, k))], v) for v in channel_nets(k, pos)]
        col_ = items[k]
        for pass_ in range(10):
            moved = False
            for i, it in enumerate(col_):
                offs = pin_offsets(k, it)
                clear = lambda t: all(v2 == v or abs(t + o - yl2) >= SEP for o, v in offs for yl2, v2 in lefts)  # noqa: E731
                t0 = tops[(k, it)]
                if clear(t0):
                    continue
                lo_ = tops[(k, col_[i - 1])] + heights(col_[i - 1]) + gap(k, i) if i else -1e9
                hi_ = tops[(k, col_[i + 1])] - gap(k, i + 1) - heights(it) if i + 1 < len(col_) else 1e9
                # within the item's room if possible, else the smallest move either way, its neighbors pushed along
                d = next((d for d in sorted(range(-4 * P, 4 * P + 1), key=abs) if lo_ <= t0 + d <= hi_ and clear(t0 + d)), None)
                if d is None:
                    d = next((d for d in sorted(range(-P, P + 1), key=lambda d: (abs(d), d < 0)) if clear(t0 + d)), None)
                    if d is None:
                        continue                                 # left: the router orders the tracks
                tops[(k, it)] = t0 + d
                for j in range(i + 1, len(col_)):
                    need = tops[(k, col_[j - 1])] + heights(col_[j - 1]) + gap(k, j)
                    tops[(k, col_[j])] = max(tops[(k, col_[j])], need)
                for j in range(i - 1, -1, -1):
                    lim = tops[(k, col_[j + 1])] - gap(k, j + 1) - heights(col_[j])
                    tops[(k, col_[j])] = min(tops[(k, col_[j])], lim)
                moved = True
            if not moved:
                break
    left_ = clashes(geometry(tops)[0])
    if left_:
        print(f'  {len(left_)} items keep a wire nearer than {SEP:.0f} px to another net (their tracks are ordered so the two do not overlap)')
    lo = min(tops.values())
    tops = {key: t - lo for key, t in tops.items()}
    pos, Hc = geometry(tops)

    # horizontal geometry: [labels][inputs] channel 0 [phase 0] channel 1 ... [phase N-1] channel N [outputs]
    probe = Canvas(10, 10)
    routes = {k: route_channel({v: (yl, yrs) for v, (yl, yrs, _) in channel_nets(k, pos).items()}) for k in range(N + 1)}
    labw = max(probe.tw(x) for x in ins) + 12
    x = 20 + labw + 30
    xR = {-1: x}
    labc = {}
    xL = {}
    for k in range(N + 1):
        ntr = routes[k][1]
        x += 14 + ntr * TP + 10
        xL[k] = x
        if k < N:
            dmax = max([trees[it[1]].depth for it in items[k] if it[0] == 'G'], default=1)
            labc[k] = max(max(probe.tw(short[it[1]], probe.fb), probe.tw(f'{series[it[1]]} in series', probe.fs)) for it in items[k] if it[0] == 'G')
            x += dmax * LW + 12 + labc[k] + 14
            xR[k] = x
    xout = xL[N]
    W = xout + max(probe.tw(o, probe.fb) for o in outs) + 60

    # header
    heads = []
    for k in range(N):
        t = [f'{short[it[1]]} = {text(forms[it[1]], nm=lambda s: short[s])}' for it in items[k] if it[0] == 'G']
        hs = wrap(t, 150, ';   ')
        heads += [f'node {k + 1}:  ' + hs[0]] + ['              ' + h for h in hs[1:]]
    nbuf_fwd = sum(1 for p in range(N) for kd, _ in ring.cells[p] if kd == 'L4_BUF')
    nbuf_drawn = sum(1 for k in range(N) for it in items[k] if it[0] == 'F')
    tg_g = sum(g['tg'] for g in ring.gates.values())
    if len(ins) <= 16:
        wordlist = list(itertools.product((0, 1), repeat=len(ins)))
        wtxt = f'all {len(wordlist):,} input words'
    else:
        rng = random.Random(1)
        wordlist = [tuple(rng.randint(0, 1) for _ in ins) for _ in range(a.words)]
        wtxt = f'{a.words:,} random input words (of 2^{len(ins)})'
    words = len(wordlist)
    notes = [f'{len(luts)} bolt-ons (ABC {a.K}-input LUTs), at most {max(series.values())} switches in series; each drawn as the smallest formula found '
             f'for its function over AND, OR{"" if a.no_xor else ", XOR"} (a bubble: an inversion, the rail pairs exchanged, no t-gates); '
             f'built as two twinned networks from its clock (y and -y), {tg_g:,} network t-gates in the forward cascade',
             f'forward cascade only (nodes 0-{N}); the reverse cascade mirrors it, each bolt-on read the other way, and returns every line to rest',
             f'{nbuf_fwd} buffers (L4_BUF, 8 t-gates each) carry lines across the forward phases: {nbuf_drawn} where a wire passes through a phase to a later '
             f'reader{" (triangles)" if a.ticks else ""}, the rest at the readers\' own phases (the twins read their inputs at node k+1) '
             f'and past each line\'s last reader to node {N}',
             f'checked: every drawn gate against its subcircuit in {name}.cir as wired, switch level ({nsw} fanin words, switches and twins); the drawing as '
             f'routed against {a.name}.blif on {wtxt}']
    top = 34 + 18 * (len(heads) + len(notes)) + 24
    band = top + 56
    y0 = band + 24
    Ht = y0 + Hc + 40 + 18 * 3
    if W * Ht > 25e6:                               # a large picture: gates4l's lean mode (no supersampling, a palette image)
        D.lean()
        print(f'  {W:.0f} x {Ht:.0f}: drawn lean (no supersampling)')
    cv = Canvas(W, Ht)
    cv.text(20, 30, f'{name}: {a.name}, the forward cascade of its bolt-on 4LAL ring as a schematic, '
                    f'{N} phases, {len(luts)} gates', font=cv.ft)
    yy = 30
    for t in heads:
        yy += 18
        cv.text(20, yy, t, font=cv.fs)
    for t in notes:
        yy += 18
        cv.text(20, yy, t, font=cv.fs, fill=GREY)
    yb = y0 + Hc + 14
    boxes = []                                      # each bolt-on's region, for gallery_wide4l.py (written beside the picture)
    for k in range(N):
        x0, x1 = xL[k] - 8, xR[k]
        cv.line([(x0, band - 8), (x1, band - 8), (x1, yb), (x0, yb), (x0, band - 8)], 1, TINTS[1])
        for it in items[k]:                         # each bolt-on's own region: white between bolt-ons
            if it[0] == 'G':
                tr = trees[it[1]]
                box = (x0, y0 + tr.top - 0.15 * P, x1, y0 + tr.top + tr.band(forms[it[1]]) + 0.15 * P)
                cv.rect(*box, TINTS[k % 2])
                boxes.append(dict(node=k + 1, gate=short[it[1]].rstrip('_'), box=[round(c) for c in box]))
        cv.text((x0 + x1) / 2, band + 6, f'bolt-ons at node {k + 1}', font=cv.fb, anchor='ms')
        cv.text((x0 + x1) / 2, band + 20, f'read nodes {k} and {k + 2}', font=cv.fs, anchor='ms', fill=GREY)
    for k in range(N + 1):
        xc = ((xR[k - 1] if k - 1 in xR else xR[-1]) + xL[k] - 8) / 2
        cv.text(xc, band + 6, f'node {k}', font=cv.fs, anchor='ms', fill=GREY)
    Y = lambda y: y0 + y                                                        # noqa: E731

    val_src = {}                # for the check: (column, item) -> function giving the value carried out of that item
    # channels
    pin_of = {}                 # (column, item, leaf index) -> the signal whose wire reaches it
    for k in range(N + 1):
        nets = channel_nets(k, pos)
        trk, ntr = routes[k]
        xa = xR[k - 1] if k - 1 in xR else xR[-1]
        xb = xL[k] - 8
        xt = lambda t: xa + 14 + t * TP                                         # noqa: E731
        for v, (yl, yrs, who) in nets.items():
            for w in who:
                pin_of[(k,) + w] = v
            t = trk[v]
            if t is None:
                cv.line([(xa, Y(yl)), (xb, Y(yl))])
                continue
            if isinstance(t, tuple):                        # a dogleg: left track to the jog, across, the right track on
                tl, tr_, ym = t
                cv.line([(xa, Y(yl)), (xt(tl), Y(yl)), (xt(tl), Y(ym)), (xt(tr_), Y(ym))])
                yl, t = ym, tr_
            x_ = xt(t)
            cv.line([(xa, Y(yl)), (x_, Y(yl))]) if not isinstance(trk[v], tuple) else None
            lo, hi = min([yl] + yrs), max([yl] + yrs)
            cv.line([(x_, Y(lo)), (x_, Y(hi))])
            for yr in yrs:
                cv.line([(x_, Y(yr)), (xb, Y(yr))])
            for yy_ in set([round(yl, 1)] + [round(r, 1) for r in yrs]):
                nseg = sum(1 for r in [yl] + yrs if abs(r - yy_) < 0.2) + (yy_ > lo + 0.2) + (yy_ < hi - 0.2)
                if nseg >= 3:
                    cv.circle(x_, Y(yy_), 3, True)
    # inputs
    for it in items[-1]:
        y = Y(pos[(-1, it)])
        cv.line([(20 + labw, y), (xR[-1], y)])
        cv.text(20 + labw - 6, y + 4, it[1], font=cv.fb, anchor='rs')
    # outputs
    for it in items[N]:
        y = Y(pos[(N, it)])
        cv.line([(xL[N] - 8, y), (xout + 10, y)], LINE, BLUE)
        cv.text(xout + 16, y + 5, it[1], font=cv.fb, anchor='ls', fill=BLUE)
    # phases: feedthroughs (with ticks) and gates
    for k in range(N):
        colright = xR[k] - labc[k] - 14                     # measured before any switch to lean mode
        for it in items[k]:
            if it[0] == 'F':
                y = Y(pos[(k, it)])
                cv.line([(xL[k] - 8, y), (xR[k], y)])
                if a.ticks:                         # a buffer: a small triangle pointing right
                    xm = (xL[k] + xR[k]) / 2
                    cv.poly([(xm - 7, y - 6), (xm - 7, y + 6), (xm + 7, y)], 1.6)
                continue
            v = it[1]
            tr = trees[v]
            gx = {gi: gate_x(colright, g[0]) for gi, g in enumerate(tr.gates)}
            for gi, (d, gy, op, ng, pins) in enumerate(tr.gates):
                xb_ = gx[gi]
                bh = body_h([p[0] for p in pins])
                shape = and_shape(xb_, Y(gy), bh) if op == 'AND' else or_shape(xb_, Y(gy), bh)
                cv.poly(shape, LINE)
                if op == 'XOR':
                    r = bh / 2
                    cv.line([(or_back(xb_ - XORGAP, gy, gy + r - j * bh / 16, bh), Y(gy + r - j * bh / 16)) for j in range(17)])
                xo = xb_ + GW
                if ng:
                    cv.circle(xo + 4.5, Y(gy), 4.5, False)
                    xo += 9
                if d == 0:
                    cv.line([(xo, Y(gy)), (xR[k], Y(gy))], LINE, BLUE if v in outs else 'black')
                    cv.text(colright + 4, Y(gy) - 5, short[v], font=cv.fb if v in outs else cv.fs, anchor='ls',
                            fill=BLUE if v in outs else '#333333')
                    cv.text(colright + 4, Y(gy) + 14, f'{series[v]} in series', font=cv.fs, anchor='ls', fill=GREY)
                for py, kind, pay in pins:
                    xp = pin_x(xb_, op, gy, py, bh)
                    if kind == 'G':
                        d2, y2, op2, ng2, p2 = tr.gates[pay]
                        cv.line([(gx[pay] + GW + (9 if ng2 else 0), Y(y2)), (xp, Y(py))])
            for li, (ly, sname, ng, gi) in enumerate(tr.leaves):
                d, gy, op, _, pins = tr.gates[gi]
                bh = body_h([p[0] for p in pins])
                xp = pin_x(gx[gi], op, gy, ly, bh)
                if ng:
                    cv.line([(xL[k] - 8, Y(ly)), (xp - 9, Y(ly))])
                    cv.circle(xp - 4.5, Y(ly), 4.5, False)
                else:
                    cv.line([(xL[k] - 8, Y(ly)), (xp, Y(ly))])

    # the check: the drawing as routed, every pin's value from the wire drawn to it, against the BLIF
    bi, bo, cubes = synth_wide4l.read_sop(open(os.path.join(BLIF, a.name + '.blif')).read())    # cubes: i2 and des have 32-fanin nodes
    for w in wordlist:
        carried = {(-1, ('I', v)): b for v, b in zip(ins, w)}
        for k in range(N + 1):
            here = {}
            for v in {pin_of[key] for key in pin_of if key[0] == k}:
                here[v] = carried[(k - 1, src_item(v, k))]
            out = {}
            for it in items[k]:
                if it[0] in ('F', 'O'):
                    out[(k, it)] = here[pin_of[(k, it, None)]]
                else:
                    tr = trees[it[1]]
                    lv = [here[pin_of[(k, it, li)]] for li in range(len(tr.leaves))]
                    cnt = iter(range(len(lv)))

                    def evl(f):
                        if f[0] == 'L':
                            return lv[next(cnt)] ^ f[2]
                        vs = [evl(c) for c in f[1]]
                        r = all(vs) if f[0] == 'AND' else any(vs) if f[0] == 'OR' else sum(vs) % 2
                        return int(r) ^ f[2]
                    out[(k, it)] = evl(forms[it[1]])
            carried.update(out)
        ref = synth_wide4l.eval_sop(cubes, bi, w)
        for o in outs:
            if carried[(N, ('O', o))] != ref[o]:
                raise SystemExit(f'the drawing gives {o} wrong on {w}')

    yl_ = yb + 30
    legend = [('gates: AND, OR, XOR; a bubble is an inversion (the rail pairs exchanged, no t-gates); a dot where a wire branches; '
               'blue: the outputs at node %d' % N),
              ('each bolt-on is one gate in one phase: its two networks (y and -y) from the phase\'s clock, every switch twinned with '
               'the same line two nodes later: a bolt-on at node k reads node k-1 (switches) and node k+1 (twins); "k in series": the most '
               'switches in series in either network')]
    legend.append('sand: one bolt-on each (its gates are one network pair in one phase); white: wiring only'
                  + ('; a small triangle: the line carried across that phase on a buffer (L4_BUF, 8 t-gates)' if a.ticks else ''))
    for t in legend:
        cv.text(20, yl_, t, font=cv.fs, fill=GREY)
        yl_ += 18
    outdir = os.path.join(OUT, 'draw')
    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, f'{name}_schem{"_aligned" if a.maxgap is None else ""}{"_buf" if a.ticks else ""}{"_noxor" if a.no_xor else ""}.png')
    cv.save(out)
    with open(out[:-4] + '.boxes.json', 'w') as f:
        json.dump(boxes, f)
    if a.keep:
        assert os.path.basename(out) == f'{name}_schem.png', '--keep is for the default picture only'
        shutil.copyfile(out, os.path.join(BENCHMARKS, name, os.path.basename(out)))
    print(f'{name}: {nsw} fanin words switch-level, {wtxt} agree; tracks per channel '
          f'{[routes[k][1] for k in range(N + 1)]}; {W:.0f} x {Ht:.0f} -> {os.path.relpath(out, ROOT)}')
    for t in heads:
        print('  ' + t)


if __name__ == '__main__':
    main()
