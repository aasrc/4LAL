"""draw4l.py -- 4LAL cells drawn as reversible gates.

The target format: reversible gates drawn quantum style
(targets, control dots), the logic that feeds them as AND/OR gates, every line running straight through, the reverse half
folded above the forward half. This first step draws the 4LAL library's cells whose every line is a pass-through, a target
whose controls are one AND of lines (a cube, or a sum of single lines), a new line, or a controlled swap: BUF, NOT, CNOT, AND
with copy and its uncompute, the half adder and its uncompute, Peres (one phase), Fredkin (one phase). Cells that need an
AND/OR plane (ORC, OR3C: an OR onto a new line) are the next step and are skipped with a note.

The netlist is the source of truth. Each cell is flattened to its PASS t-gates (PHAS2 from 2L.cir, nested L4_ cells with
their clocks as passed) and evaluated switch-level over every word:
  forward half   the inputs given (value rail xiT = x, negation rail nxiT = -x), the setter/retractor taps (p, q) at rest,
                 L1 the source: a node is 1 when a conducting path joins it to L1 through nodes the cell computes;
  reverse half   the outputs given (every output word the forward half produces), L0 the source.
Checks, before anything is drawn: every C-rail t-gate mirrors a T-rail one (L1 -> L3, L0 -> L2); every output's value rail
is the complement of its negation rail; no conducting t-gate joins a computed node at 1 to one at 0 (Frank's rule, 4L.cir);
the reverse half returns exactly the inputs the forward half was given; every t-gate belongs to one half; and the drawn
gates, simulated, give the netlist's function on every word, in both halves.

Lines: one wire per 4LAL line (its four rails). A line whose output equals its input passes straight through; an output
that is its line's input XOR f(other lines) is a target; an output on no input line is a new line, starting at 0; two
lines exchanged under a condition are a controlled swap. Rows follow the cell's input ports, new lines below.

    python draw/draw4l.py [CELL ...] [--outdir DIR] [--check]
        no names: every L4_ cell in 4L.cir. --check: run the checks, draw nothing.
        Output: <outdir>/4L_<CELL>_qc.png (default out/draw4l)
"""
import argparse
import itertools
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import COMMON, LIB, OUT  # noqa: E402
import gates4l as g4                                         # noqa: E402
from gates4l import Canvas, SAND                             # noqa: E402

ROW = 26                    # line pitch
GP = 38                     # gate pitch along a line
GREY = '#555555'


# ---------------------------------------------------------------------------------------------------------
# the library

def read_subckts(path, want=None):
    """{name: {'ports', 'body' (token lists), 'title'}} for the subcircuits in path (continuation lines joined, '$' comments
    and .ic lines dropped). want: only these names (2L.cir's PHAS2: that file's .if blocks are not needed here)."""
    lines = []
    with open(path, newline='') as f:
        for raw in f.read().splitlines():
            if raw.startswith('+') and lines:
                lines[-1] += ' ' + raw[1:]
            else:
                lines.append(raw)
    subs, cur, titles = {}, None, {}
    for ln in lines:
        m = re.match(r'^\* (L4_\w+) -- (.*)$', ln)
        if m:
            titles[m.group(1)] = m.group(2)
        s = re.split(r'\s\$', ln)[0].strip()
        if not s or s.startswith('*'):
            continue
        t = s.split()
        if t[0].upper() == '.SUBCKT':
            cur = None
            if want is None or t[1] in want:
                cur = dict(name=t[1], ports=[x for x in t[2:] if '=' not in x], body=[])
                subs[t[1]] = cur
        elif t[0].upper() == '.ENDS':
            cur = None
        elif cur is not None and not t[0].startswith('.'):
            cur['body'].append(t)
    for n, c in subs.items():
        c['title'] = titles.get(n, '')
    return subs


def datasheet(path):
    """{cell: (dimensions, area, t-gates, function)} from 4L.cir's generated DATASHEET table (fixed columns, located by its header)."""
    out, cols = {}, None
    with open(path, newline='') as f:
        for ln in f.read().splitlines():
            if cols is None:
                if ln.startswith('*') and 'dimensions' in ln and 't-gates' in ln:
                    cols = [ln.index(k) for k in ('cell', 'dimensions', 'area', 't-gates', 'function')]
                continue
            m = re.match(r'^\*\s+(L4_\w+)\s', ln)
            if m:
                f_ = [ln[a:b].strip() for a, b in zip(cols, cols[1:] + [None])]
                out[f_[0]] = (f_[1], f_[2], f_[3], f_[4])
            elif not ln.startswith('*') or not ln.strip('* '):
                if out:
                    break
    return out


def flatten(subs, name, conn=None, prefix=''):
    """The PASS t-gates of a cell, hierarchy flattened: [(a, gT, gC, b)], channel a-b gated by the pair gT/gC."""
    c = subs[name]
    m = dict(zip(c['ports'], conn or c['ports']))
    out = []
    for t in c['body']:
        if not t[0].upper().startswith('X'):
            continue
        pos = [x for x in t[1:] if '=' not in x]
        sub, args = pos[-1], [m.get(x, prefix + x) for x in pos[:-1]]
        if sub.upper() == 'PASS':
            out.append(tuple(args[:4]))
        elif sub in subs:
            out += flatten(subs, sub, args, prefix + t[0] + '.')
        elif sub in ('nFET', 'pFET') and t[0].upper().startswith('XRS'):
            continue                    # a reset transistor (gen4l's rst=1 alternative to the .ic): not part of the cell's logic
        else:
            raise ValueError(f'{name}: {t[0]} instantiates {sub}, which is not in 4L.cir or 2L.cir PHAS2')
    return out


def signals(cell):
    """[(stem, base, role)] from a cell's ports: four ports per signal, xT xC nxT nxC, stem x = base + role (i input,
    o output, p / q setter / retractor tap, r a line read as a gate and carried by another cell, c another cell's copy of a
    line read here as a source: L4_ANDG), then the clocks L0 L1 L2 L3."""
    ports = cell['ports']
    out, k = [], 0
    while ports[k] != 'L0':
        x = ports[k][:-1]
        if ports[k:k + 4] != [x + 'T', x + 'C', 'n' + x + 'T', 'n' + x + 'C'] or x[-1] not in 'iopqrc':
            raise ValueError(f"{cell['name']}: ports {ports[k:k + 4]} are not a 4LAL signal")
        out.append((x, x[:-1], x[-1]))
        k += 4
    if ports[k:k + 4] != ['L0', 'L1', 'L2', 'L3']:
        raise ValueError(f"{cell['name']}: clocks are not L0 L1 L2 L3")
    return out


# ---------------------------------------------------------------------------------------------------------
# switch level

def split_rails(chans):
    """(T-rail t-gates as (a, g, b), C-rail t-gates): a node is a C rail when it ends in C and its T twin exists."""
    nodes = {n for a, gT, gC, b in chans for n in (a, b)}
    isC = lambda n: n in ('L2', 'L3') or (n.endswith('C') and n[:-1] + 'T' in nodes)   # noqa: E731
    T = [(a, gT, b) for a, gT, gC, b in chans if not isC(a) and not isC(b)]
    C = [(a, gT, b) for a, gT, gC, b in chans if isC(a) and isC(b)]
    if len(T) + len(C) != len(chans):
        raise ValueError('a t-gate joins a T rail to a C rail')
    cmap = lambda n: {'L1': 'L3', 'L0': 'L2'}.get(n, n[:-1] + 'C')                       # noqa: E731
    want = sorted((tuple(sorted((cmap(a), cmap(b)))), g) for a, g, b in T)
    have = sorted((tuple(sorted((a, b))), g) for a, g, b in C)
    if want != have:
        raise ValueError('the C-rail t-gates do not mirror the T-rail ones')
    return T, C


def solve(T, fixed, comp, src, more=()):
    """Values of the computed nodes: 1 when a conducting path joins the node to src (or to a node of `more`: another cell's
    copy of a line at 1, role c) through computed nodes. Gates read the current values, iterated to a fixpoint. Returns
    (values, faults): a fault is a conducting t-gate between computed nodes at 1 and 0 (Frank's rule)."""
    val = dict(fixed)
    val.update({n: 0 for n in comp})
    val[src] = 1
    srcs = {src} | set(more)
    for _ in range(50):
        adj = {}
        for a, g, b in T:
            if val.get(g, 0):
                adj.setdefault(a, []).append(b)
                adj.setdefault(b, []).append(a)
        reach, todo = set(srcs), list(srcs)
        while todo:
            x = todo.pop()
            for y in adj.get(x, ()):
                if y in comp and y not in reach:
                    reach.add(y)
                    todo.append(y)
        new = {n: int(n in reach) for n in comp}
        if all(val[n] == new[n] for n in comp):
            break
        val.update(new)
    else:
        raise ValueError('no fixpoint')
    faults = [(a, g, b) for a, g, b in T if val.get(g, 0) and a in comp and b in comp and val[a] != val[b]]
    return val, faults


class Cell:
    """A 4LAL cell read from the library: both halves evaluated over every word."""

    def __init__(self, subs, name, sheet):
        c = subs[name]
        self.name, self.title, self.sheet = name, c['title'], sheet.get(name)
        self.sigs = signals(c)
        self.ins = [s for s in self.sigs if s[2] == 'i']
        self.outs = [s for s in self.sigs if s[2] == 'o']
        self.taps = [s for s in self.sigs if s[2] in 'pq']
        self.reads = [s for s in self.sigs if s[2] == 'r']      # read as gates, carried by another cell: given in both halves
        self.copies = [s for s in self.sigs if s[2] == 'c']     # another cell's copy of a line read here: a source when 1
        self.gin, self.gout = self.ins + self.reads, self.outs + self.reads   # the words of the tables: reads pass through
        base = {s[1]: s[0] for s in self.ins + self.reads}
        base.update({s[1]: s[0] for s in self.reads})
        self.copy_of = {}
        for s in self.copies:
            if s[1] not in base:
                raise ValueError(f'{name}: copy {s[0]} has no line {s[1]} read or consumed here')
            self.copy_of[s[0]] = base[s[1]]
        chans = flatten(subs, name)
        self.ntg = len(chans)
        self.T, self.C = split_rails(chans)
        nodes = {n for a, g, b in self.T for n in (a, b)} | {g for a, g, b in self.T}
        rail = lambda s: (s[0] + 'T', 'n' + s[0] + 'T')                                      # noqa: E731
        tapfix = {r: 0 for s in self.taps for r in rail(s)}
        insn = {r for s in self.ins for r in rail(s)}
        outn = {r for s in self.outs for r in rail(s)}
        held = {r for s in self.reads + self.copies for r in rail(s)}
        clocks = {'L0', 'L1'}
        free = nodes - clocks - set(tapfix) - held
        self.fwd, self.rev = [], []                   # [(given word, computed word)], words as tuples of bits
        fwd_hi, rev_hi = set(), set()

        def put(fixed, sigs, word):
            for s, b in zip(sigs, word):
                fixed[s[0] + 'T'], fixed['n' + s[0] + 'T'] = b, 1 - b

        def copies(fixed, vals):
            """the copies at their lines' values; those at 1 are sources (they pulse with the carrier's clock)"""
            more = []
            for s in self.copies:
                v = vals[self.copy_of[s[0]]]
                fixed[s[0] + 'T'], fixed['n' + s[0] + 'T'] = v, 1 - v
                more.append(s[0] + 'T' if v else 'n' + s[0] + 'T')
            return more

        def reverse(go):
            """outputs and reads given (a word over gout) -> the inputs (a word over ins)"""
            fixed = dict(tapfix, L1=1)
            put(fixed, self.gout, go)
            vals = {s[0]: b for s, b in zip(self.gout, go)}
            if any(self.copy_of[s[0]] not in vals for s in self.copies):
                raise NotImplementedError(f'{name}: a copy of a consumed input, in the reverse half')
            more = copies(fixed, vals)
            val, faults = solve(self.T, fixed, free - outn, 'L0', more)
            if faults:
                raise ValueError(f'{name}: reverse, outputs {go}: a conducting t-gate joins 1 to 0: {faults[:3]}')
            return val, tuple(self.bit(val, s, 'reverse', go) for s in self.ins)
        # the legal input words: those the reverse half returns for some output word (every word for a compute cell;
        # for an uncompute cell, the words whose last line is the function of the others), with the reads as given
        nr = len(self.reads)
        domain = sorted({reverse(go)[1] + go[len(go) - nr:] for go in itertools.product((0, 1), repeat=len(self.gout))})
        self.nwords = (len(domain), 2 ** len(self.gin))
        for w in domain:
            fixed = dict(tapfix, L0=1)
            put(fixed, self.gin, w)
            more = copies(fixed, {s[0]: b for s, b in zip(self.gin, w)})
            val, faults = solve(self.T, fixed, free - insn, 'L1', more)
            if faults:
                raise ValueError(f'{name}: forward, inputs {w}: a conducting t-gate joins 1 to 0: {faults[:3]}')
            fwd_hi |= {n for n in free - insn if val[n]}
            o = tuple(self.bit(val, s, 'forward', w) for s in self.outs) + w[len(w) - nr:]
            self.fwd.append((w, o))
            val, back = reverse(o)
            rev_hi |= {n for n in free - outn if val[n]}
            if back + w[len(w) - nr:] != w:
                raise ValueError(f'{name}: the reverse half returns inputs {back} for outputs {o}, not {w}')
            self.rev.append((o, w))
        # every t-gate in one half: forward ones touch a node the forward half drives, reverse ones a node the reverse drives
        nf = nr = 0
        for a, g, b in self.T:
            f_, r_ = bool({a, b} & (fwd_hi | outn)), bool({a, b} & (rev_hi | insn))
            if f_ == r_:
                raise ValueError(f'{name}: t-gate {a}-{b} [{g}] belongs to {"both halves" if f_ else "neither half"}')
            nf, nr = nf + f_, nr + r_
        self.nfwd, self.nrev = 2 * nf, 2 * nr        # with the C rails, which mirror the T rails

    def bit(self, val, s, half, w):
        v, n = val.get(s[0] + 'T', 0), val.get('n' + s[0] + 'T', 0)
        if v == n:
            raise ValueError(f'{self.name}: {half}, word {w}: {s[0]} has value rail {v} and negation rail {n}')
        return v


# ---------------------------------------------------------------------------------------------------------
# recognition: lines and reversible gates

def cubes(rows):
    """Every AND of literals over rows, fewest literals first: [((row, polarity), ...)]; () is the constant 1."""
    out = []
    for choice in itertools.product((None, 1, 0), repeat=len(rows)):
        out.append(tuple((r, p) for r, p in zip(rows, choice) if p is not None))
    return sorted(out, key=len)


def cube_val(cube, g):
    return int(all(g[r] == p for r, p in cube))


def find_expr(samples, rows):
    """f over the given rows as one cube, or as an XOR of single positive lines (with the constant): a list of cubes
    (one gate each), or None. samples: [(given {row: bit}, f bit)]."""
    if all(f == 0 for g, f in samples):
        return []
    for cb in cubes(rows):
        if all(cube_val(cb, g) == f for g, f in samples):
            return [cb]
    lits = [()] + [((r, 1),) for r in rows]
    for n in range(2, len(lits) + 1):
        for combo in itertools.combinations(lits, n):
            if all(sum(cube_val(cb, g) for cb in combo) % 2 == f for g, f in samples):
                return list(combo)
    return None


def assign_rows(cell):
    """Row of every input and output line: inputs in port order; each output on the input line it equals, else in a swap
    pair, else the line it is a target on (its input XOR a function of the others), else a new row below."""
    ins = [s[0] for s in cell.gin]
    rows = {('i', x): k for k, x in enumerate(ins)}
    col = {('i', s[0]): k for k, s in enumerate(cell.gin)}
    W = [dict(zip(ins, w)) | {('o', s[0]): b for s, b in zip(cell.gout, o)} for w, o in cell.fwd]
    used, out_row = set(), {}

    def same_base_first(o, cands):
        b = o[:-1]
        return sorted(cands, key=lambda i: (i[:-1] != b, ins.index(i)))
    outs = [s[0] for s in cell.gout]
    for o in outs:                                                     # pass-through
        for i in same_base_first(o, [i for i in ins if i not in used]):
            if all(w[('o', o)] == w[i] for w in W):
                out_row[o], _ = rows[('i', i)], used.add(i)
                break
    rest = [o for o in outs if o not in out_row]
    for o1, o2 in itertools.combinations(rest, 2):                     # controlled swap
        for i1, i2 in itertools.permutations([i for i in ins if i not in used], 2):
            if all((w[('o', o1)], w[('o', o2)]) in ((w[i1], w[i2]), (w[i2], w[i1])) for w in W) and \
                    any(w[('o', o1)] != w[i1] for w in W):
                out_row[o1], out_row[o2] = rows[('i', i1)], rows[('i', i2)]
                used |= {i1, i2}
                break
        else:
            continue
        break
    for o in [o for o in outs if o not in out_row]:                     # target
        for i in same_base_first(o, [i for i in ins if i not in used]):
            flip = lambda w: {k: (1 - v if k == i else v) for k, v in w.items() if k in ins}   # noqa: E731
            h = {tuple(w[k] for k in ins): w[('o', o)] ^ w[i] for w in W}
            pairs = [(h[k1], h[k2]) for w in W for k1, k2 in [(tuple(w[k] for k in ins), tuple(flip(w)[k] for k in ins))]
                     if k2 in h]                       # pairs of legal words that differ in line i alone
            if pairs and all(u == v for u, v in pairs):
                out_row[o] = rows[('i', i)]
                used.add(i)
                break
    nxt = len(ins)
    for o in outs:                                                     # new line
        if o not in out_row:
            out_row[o], nxt = nxt, nxt + 1
    return {x: rows[('i', x)] for x in ins}, out_row, nxt


def gate_val(gt, v):
    return g4.evalf(gt['plane'], v) if gt.get('plane') else cube_val(gt['cube'], v)


def gate_reads(gt):
    return {lf[1] for lf in leaves(gt['plane'])} if gt.get('plane') else {r for r, p in gt['cube']}


def leaves(f):
    return [f] if f[0] == 'L' else [x for c in f[1] for x in leaves(c)]


def plane_network(cell, out_node, src, given_rails, copies, label):
    """The AND/OR formula of one computed rail, read from its t-gates and reduced series-parallel (gates4l's reduce_network). A t-gate counts when its control is a given rail (a tap at rest, or a rail of the other half, is
    off); the network runs from the rail through internal nodes to the clock src, or to a carried copy, which is the clock
    reached through its line (Frank's form: a branch from a carried line is that line ANDed in)."""
    ports = {r for s in cell.sigs for r in (s[0] + 'T', 'n' + s[0] + 'T')}
    edges, seen, todo, used = [], {out_node}, [out_node], set()
    while todo:
        x = todo.pop()
        for k, (a, g, b) in enumerate(cell.T):
            if x not in (a, b) or k in used or g not in given_rails:
                continue
            y = b if a == x else a
            if y != src and y not in copies and (y in ports or y in ('L0', 'L1')):
                continue                                       # another port, or the other clock: not this network
            used.add(k)
            edges.append([x, y, ('L',) + given_rails[g] + (f'{a}-{b}',)])
            if y in seen or y == src:
                continue
            seen.add(y)
            if y in copies:
                edges.append([src, y, ('L',) + copies[y] + (f'{y} (carried)',)])
            else:
                todo.append(y)
    return g4.reduce_network(edges, src, out_node, label)


def recognize(given, comp, samples, label, plane_of=None):
    """The reversible gates of one half. given / comp: {row: name}; samples: [({row: bit} given, {row: bit} computed)].
    Returns [gate]: {'kind': 'x', 'row', 'cube'} (a target), {'kind': 'x', 'row', 'plane'} (a target fed by an AND/OR
    plane), or {'kind': 'swap', 'rows', 'cube'}. plane_of(row): the formula of a new line's network, read from the netlist."""
    gates, done = [], set()
    rows_g = sorted(given)
    both = sorted(set(given) & set(comp))
    for r1, r2 in itertools.combinations(both, 2):                     # swaps
        if all(c[r1] == g[r1] for g, c in samples) or all(c[r2] == g[r2] for g, c in samples):
            continue
        ok = all((c[r1], c[r2]) in ((g[r1], g[r2]), (g[r2], g[r1])) for g, c in samples)
        if not ok:
            continue
        others = [r for r in rows_g if r not in (r1, r2)]
        cond = [(g, int(c[r1] != g[r1])) for g, c in samples if g[r1] != g[r2]]
        e = find_expr(cond, others)
        if e is None or len(e) != 1:
            continue
        gates.append(dict(kind='swap', rows=(r1, r2), cube=e[0]))
        done |= {r1, r2}
    for r in sorted(comp):
        if r in done:
            continue
        if r in given:
            s = [(g, c[r] ^ g[r]) for g, c in samples]
            e = find_expr(s, [x for x in rows_g if x != r])
        else:
            e = find_expr([(g, c[r]) for g, c in samples], rows_g)
        if e is None and r not in given and plane_of:
            f = plane_of(r)
            bad = [(g, c[r]) for g, c in samples if g4.evalf(f, g) != c[r]]
            if bad:
                raise ValueError(f'{label}: line {comp[r]}: the network read as {fstr(f, given)} gives '
                                 f'{1 - bad[0][1]} for {bad[0][0]}, the switch level {bad[0][1]}')
            gates.append(dict(kind='x', row=r, cube=(), plane=f))
            continue
        if e is None:
            raise NotImplementedError(f'{label}: line {comp[r]} is its line XOR an AND/OR function (not drawn yet)')
        gates += [dict(kind='x', row=r, cube=cb) for cb in e]
    # order: a gate whose controls read a line comes before any gate that changes that line
    reads = gate_reads
    writes = lambda gt: {gt['row']} if gt['kind'] == 'x' else set(gt['rows'])           # noqa: E731
    order, left = [], list(gates)
    while left:
        for gt in left:
            if not any(h is not gt and writes(gt) & reads(h) for h in left):
                order.append(gt)
                left.remove(gt)
                break
        else:
            raise NotImplementedError(f'{label}: the gates read each other\'s lines (no order)')
    for g, c in samples:                                               # the drawn gates against the netlist
        v = {r: g.get(r, 0) for r in set(given) | set(comp)}
        for gt in order:
            if gate_val(gt, v):
                if gt['kind'] == 'x':
                    v[gt['row']] ^= 1
                else:
                    a, b = gt['rows']
                    v[a], v[b] = v[b], v[a]
        if any(v[r] != c[r] for r in comp):
            raise ValueError(f'{label}: the drawn gates give {v} where the netlist gives {c} (given {g})')
    return order


def plan(cell):
    """Rows and both halves' gates."""
    in_row, out_row, nrows = assign_rows(cell)
    name_i = {in_row[s[0]]: s[1] for s in cell.gin}
    name_o = {out_row[s[0]]: s[1] for s in cell.gout}
    fw = [({in_row[s[0]]: b for s, b in zip(cell.gin, w)}, {out_row[s[0]]: b for s, b in zip(cell.gout, o)})
          for w, o in cell.fwd]
    rv = [({out_row[s[0]]: b for s, b in zip(cell.gout, o)}, {in_row[s[0]]: b for s, b in zip(cell.gin, w)})
          for o, w in cell.rev]
    stem_i = {in_row[s[0]]: s[0] for s in cell.gin}
    stem_o = {out_row[s[0]]: s[0] for s in cell.gout}

    def planes(given_stem, comp_stem, samples, src, label):
        rails = lambda stems: {k: v for r, x in stems.items() for k, v in ((x + 'T', (r, 1)), ('n' + x + 'T', (r, 0)))}  # noqa
        carried = {r: x for r, x in comp_stem.items() if r in given_stem and all(c[r] == g[r] for g, c in samples)}
        cp = rails(carried)
        for c_, b_ in cell.copy_of.items():                # another cell's copy of a line read here is that line's source
            row = next(r for r, x in given_stem.items() if x == b_)
            cp.update({c_ + 'T': (row, 1), 'n' + c_ + 'T': (row, 0)})
        return lambda r: plane_network(cell, comp_stem[r] + 'T', src, rails(given_stem), cp,
                                       f'{label}: line {comp_stem[r]}')
    fg = recognize(name_i, name_o, fw, cell.name + ' forward', planes(stem_i, stem_o, fw, 'L1', cell.name + ' forward'))
    rg = recognize(name_o, name_i, rv, cell.name + ' reverse', planes(stem_o, stem_i, rv, 'L0', cell.name + ' reverse'))
    for gt in rg:                                      # the reverse half's planes sit left of its gates, which run right
        if gt.get('plane') and any(h['kind'] == 'x' and h['row'] in gate_reads(gt) or      # to left: they must read lines
                                   h['kind'] == 'swap' and set(h['rows']) & gate_reads(gt) for h in rg):   # no gate changes
            raise NotImplementedError(f'{cell.name} reverse: a plane reads a line that a reverse gate changes')
    return dict(cell=cell, nrows=nrows, name_i=name_i, name_o=name_o, fwd=fg, rev=rg, in_row=in_row, out_row=out_row)


def lit(cube, names):
    return '.'.join(('' if p else '-') + names[r] for r, p in cube) or '1'


def fstr(f, names, top=True):
    """A plane's formula as text: '.' AND, ' + ' OR, '-' NOT."""
    if f[0] == 'L':
        return ('' if f[2] else '-') + names[f[1]]
    s = ('.' if f[0] == 'AND' else ' + ').join(fstr(c, names, False) for c in f[1])
    return s if top or f[0] == 'AND' else f'({s})'


def equations(p):
    """Forward equations for the title, e.g. 's <- b XOR a', 'c <- a.b'."""
    out, ni, no = [], p['name_i'], p['name_o']
    by_row = {}
    for gt in p['fwd']:
        if gt['kind'] == 'swap':
            a, b = gt['rows']
            out.append(f"{no[a]}, {no[b]} <- {ni[b]}, {ni[a]} when {lit(gt['cube'], ni)}, else {ni[a]}, {ni[b]}")
        elif gt.get('plane'):
            by_row.setdefault(gt['row'], []).append(fstr(gt['plane'], ni))
        else:
            by_row.setdefault(gt['row'], []).append(lit(gt['cube'], ni))
    for r in sorted(by_row):
        terms = ' XOR '.join(by_row[r])
        out.append(f"{no[r]} <- {ni[r]} XOR {terms}" if r in ni else f"{no[r]} <- {terms}")
    return out


# ---------------------------------------------------------------------------------------------------------
# drawing (gates4l's canvas and conventions)

def draw_x(cv, x, rowy, gt):
    ys = [rowy[r] for r, p in gt['cube']]
    if gt['kind'] == 'x':
        yt = rowy[gt['row']]
        if not gt['cube'] and not gt.get('plane'):     # NOT: an inversion bubble on the line; wiring, no device (Erik)
            cv.circle(x, yt, 5.5, False)
            return
        if ys:
            cv.line([(x, min(ys + [yt])), (x, max(ys + [yt]))])
        for r, p in gt['cube']:
            cv.circle(x, rowy[r], 4.5, p == 1)
        cv.circle(x, yt, 8, False)
        cv.line([(x - 8, yt), (x + 8, yt)], 1.6)
        cv.line([(x, yt - 8), (x, yt + 8)], 1.6)
    else:
        yy = [rowy[r] for r in gt['rows']]
        cv.line([(x, min(ys + yy)), (x, max(ys + yy))])
        for r, p in gt['cube']:
            cv.circle(x, rowy[r], 4.5, p == 1)
        for y in yy:
            cv.line([(x - 6, y - 6), (x + 6, y + 6)], 2)
            cv.line([(x - 6, y + 6), (x + 6, y - 6)], 2)


def plane_layout(gates):
    """The AND/OR planes of one half: [(gate index, top offset, first track)], tracks, width, height. Each plane is a tree
    (gates4l's Tree: gates pointing right, one pin per literal); every literal has its own track from its line."""
    out, h, ntr, depth = [], 0, 0, 0
    for k, gt in enumerate(gates):
        if gt.get('plane'):
            t = g4.Tree(gt['row'], gt['plane'])
            out.append((k, h, ntr))
            h += t.place(0) + 14
            ntr += len(t.leaves)
            depth = max(depth, t.depth)
    width = ntr * g4.TP + 14 + depth * g4.LW + 12 if out else 0
    return out, ntr, width, max(h - 14, 0)


def draw_tree(cv, t, xt0, xbase, rowy, xtarget, ytarget):
    """One plane: leaf tracks from the lines (a dot where a line is read), the gates, and the output to the target's
    column, where it is the target's control (as G_FA's m2)."""
    X = lambda d: xbase + (t.depth - 1 - d) * g4.LW                                        # noqa: E731
    track = {id(lf[4]): xt0 + k * g4.TP for k, lf in enumerate(t.leaves)}
    for gi, (d, y, kind, pins) in enumerate(t.gates):
        bh = g4.body_h([py for py, ck, pay in pins])
        x0 = X(d)
        for py, ck, pay in pins:
            xin = g4.or_back(x0, y, py, bh) if kind == 'OR' else x0
            if ck == 'G':
                cd, cy = t.gates[pay][0], t.gates[pay][1]
                cv.line([(X(cd) + g4.GW, cy), (xin, py)])
            else:
                tx, yr = track[id(pay)], rowy[pay[1]]
                cv.line([(tx, yr), (tx, py), (xin - (9.5 if pay[2] == 0 else 0), py)])
                cv.circle(tx, yr, 3, True)
                if pay[2] == 0:
                    cv.circle(xin - 5, py, 4.5, False)
        cv.poly(g4.and_shape(x0, y, bh) if kind == 'AND' else g4.or_shape(x0, y, bh))
    yo = t.gates[0][1]
    cv.line([(X(0) + g4.GW, yo), (xtarget, yo), (xtarget, ytarget)])
    cv.circle(xtarget, yo, 4.5, True)


def panel(cv, p, rev, geo, y0):
    """One half: the shaded phase column, every line, the planes, the gates. Forward flows left to right, reverse right to
    left; plane gates point right in both, below the lines in the forward half and above them in the reverse."""
    c = p['cell']
    xl, xc0, xc1, xr = geo['xl'], geo['xc0'], geo['xc1'], geo['xr']
    gates = p['rev'] if rev else p['fwd']
    left, right = (p['name_i'], p['name_o'])           # inputs at the left, outputs at the right, in both halves
    given, comp = (right, left) if rev else (left, right)
    head = (f'reverse half: {c.name}   ({c.nrev} t-gates; the outputs return the inputs to rest, right to left)' if rev
            else f'forward half: {c.name}   ({c.nfwd} t-gates)')
    cv.text(20, y0 + 14, head, font=cv.fb)
    top = y0 + 24
    planes, ntr, pw, ph = plane_layout(gates)
    rows_top = top + 58 + (ph + 26 if rev and planes else 0)
    rowy = {r: rows_top + k * ROW for k, r in enumerate(range(p['nrows']))}
    ylast = rows_top + (p['nrows'] - 1) * ROW
    plane_top = top + 52 if rev else ylast + 30
    bot = (ylast + 30 + ph + 14) if (planes and not rev) else ylast + 22
    cv.rect(xc0, top, xc1, bot, SAND)
    xm = (xc0 + xc1) / 2
    cv.text(xm, top + 18, 'reversible gates', font=cv.fb, anchor='ms')
    cv.text(xm, top + 34, '(L1 -> L0)' if rev else '(L0 -> L1)', font=cv.fs, anchor='ms')
    xg0 = xc0 + 14 + geo['pw'] + (24 if geo['pw'] else 10)
    xg = [xc1 - 24 - k * GP for k in range(len(gates))] if rev else [xg0 + k * GP for k in range(len(gates))]
    first = {}                                         # where a new line starts: its first gate
    for x, gt in zip(xg, gates):
        for r in ([gt['row']] if gt['kind'] == 'x' else gt['rows']):
            first.setdefault(r, x)
    for r, y in rowy.items():
        a = xl if r in left else None
        b = xr if r in right else None
        if r not in given:                             # a new line in this half: from 0 at its first gate
            if rev:
                b = first[r] + 16
                cv.text(b + 4, y + 4, '0', anchor='ls')
            else:
                a = first[r] - 16
                cv.text(a - 4, y + 4, '0', anchor='rs')
        if r not in comp:                              # a given line this half does not compute: it ends in the column
            if rev:
                a = xc0 + 8
            else:
                b = xc1 - 8
            xe = a if rev else b
            cv.line([(xe, y - 7), (xe, y + 7)], 2)
        cv.line([(a, y), (b, y)])
        if r in left:
            cv.text(xl - 6, y + 4, left[r] + ' in', anchor='rs')
        elif rev:                                      # an output the reverse half does not read (HA's carry)
            cv.text(xl - 6, y + 4, f'{right[r]}: not needed to restore the inputs', anchor='rs', fill=GREY, font=cv.fs)
        if r in right:
            cv.text(xr + 6, y + 4, right[r] + ' out', anchor='ls')
        elif not rev:                                  # an input with no output (ANDU's y)
            cv.text(xr + 6, y + 4, f'{left[r]} ends: returned to rest by the reverse half', anchor='ls', fill=GREY,
                    font=cv.fs)
    xp0 = xc0 + 14
    for k, off, tr0 in planes:
        t = g4.Tree(gates[k]['row'], gates[k]['plane'])
        t.place(plane_top + off)
        draw_tree(cv, t, xp0 + tr0 * g4.TP, xp0 + ntr * g4.TP + 14, rowy, xg[k], rowy[gates[k]['row']])
    for x, gt in zip(xg, gates):
        draw_x(cv, x, rowy, gt)
    return bot - y0 + 8


def draw(p, outdir):
    c = p['cell']
    probe = Canvas(10, 10)
    labw = max([probe.tw(n + ' in') for n in p['name_i'].values()] +
               [probe.tw(f'{n}: not needed to restore the inputs', probe.fs)
                for r, n in p['name_o'].items() if r not in p['name_i']]) + 14
    ng = max(len(p['fwd']), len(p['rev']), 1)
    pw = max(plane_layout(p['fwd'])[2], plane_layout(p['rev'])[2])
    colw = max(14 + pw + ng * GP + 20, probe.tw('reversible gates', probe.fb) + 24, 150)
    xl = 20 + labw
    geo = dict(xl=xl, xc0=xl + 34, xc1=xl + 34 + colw, xr=xl + 34 + colw + 34, pw=pw)
    rlabs = [n + ' out' for n in p['name_o'].values()] + \
            [f'{n} ends: returned to rest by the reverse half' for r, n in p['name_i'].items() if r not in p['name_o']]
    titles = [short_title(c)] + equations(p)
    notes = []
    if c.sheet:
        notes.append(f'datasheet: {c.sheet[0]}; area {c.sheet[1]} wire ticks; {c.sheet[2]} t-gates')
    if c.taps:
        notes.append('setters and retractors (taps ' + ', '.join(s[0] for s in c.taps) +
                     ') are at rest while the outputs are computed: not drawn')
    sep = 'one phase: inputs on L0, outputs on L1; one wire per 4LAL line (its four rails)'
    W = max(geo['xr'] + 12 + max(probe.tw(t, probe.fs) for t in rlabs),
            max(probe.tw(t, probe.ft) for t in titles[:1]) + 220, probe.tw(sep, probe.fs) + 40, 680) + 20
    head = 30 + 20 * (len(titles) - 1) + 18 * len(notes) + 14
    allg = p['fwd'] + p['rev']
    legend = []
    if any(g['kind'] == 'swap' for g in allg):
        legend.append(('swap', 'swap: the two lines exchanged when the controls hold'))
    if any(g['kind'] == 'x' and not g['cube'] and not g.get('plane') for g in allg):
        legend.append(('bubble', 'inversion: wiring only (the rail pairs exchanged), no t-gates'))
    if any(g.get('plane') for g in allg):
        legend.append(('plane', "AND/OR gates: the t-gate network of a new line's value rail, read from the netlist"))
    hr = panel(probe, p, True, geo, 0)
    hf = panel(probe, p, False, geo, 0)
    foot = 56 + 24 * len(legend)
    H = head + hr + 20 + hf + foot
    cv = Canvas(W, H)
    cv.text(20, 30, titles[0] + '   (reversible gates)', font=cv.ft)
    y = 30
    for t in titles[1:]:
        y += 20
        cv.text(20, y, t)
    for t in notes:
        y += 18
        cv.text(20, y, t, font=cv.fs, fill=GREY)
    panel(cv, p, True, geo, head)
    ysep = head + hr + 6
    cv.line([(20, ysep), (W - 20, ysep)], 1, '#999999')
    cv.text(W - 20, ysep - 4, sep, font=cv.fs, anchor='rs', fill=GREY)
    panel(cv, p, False, geo, ysep + 14)
    yl = H - foot + 18
    cv.circle(30, yl, 8, False)
    cv.line([(22, yl), (38, yl)], 1.6)
    cv.line([(30, yl - 8), (30, yl + 8)], 1.6)
    cv.text(46, yl + 4, 'target: the line becomes line XOR (AND of its controls)')
    cv.circle(420, yl, 4.5, True)
    cv.text(432, yl + 4, 'control on 1')
    cv.circle(540, yl, 4.5, False)
    cv.text(552, yl + 4, 'control on 0')
    for k, (sym, text) in enumerate(legend):
        y2 = yl + 24 * (k + 1)
        if sym == 'swap':
            cv.line([(24, y2 - 6), (36, y2 + 6)], 2)
            cv.line([(24, y2 + 6), (36, y2 - 6)], 2)
        elif sym == 'bubble':
            cv.line([(18, y2), (42, y2)])
            cv.circle(30, y2, 5.5, False)
        else:
            cv.poly([(20 + 0.4 * x, y2 + 0.5 * y) for x, y in g4.or_shape(0, 0)], w=1.6)
        cv.text(46, y2 + 4, text)
    cv.text(24, yl + 24 * len(legend) + 26, 'shaded: the phase', font=cv.fs, fill='#444444')
    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, f'4L_{c.name}_qc.png')
    cv.save(out)
    return out


def short_title(c):
    """'L4_HA -- half adder: (a, b) -> (a, a^b, a.b)': the name from the cell's comment line (up to its colon), the
    function from the datasheet."""
    kind = c.title.split(':')[0] if ':' in c.title else ''
    fn = c.sheet[3] if c.sheet else ''
    return f'{c.name} -- ' + (f'{kind}: {fn}' if kind and fn else kind or fn)


# ---------------------------------------------------------------------------------------------------------
# compositions: a bench's column of cells over several phases

SAND2 = '#e9dfc1'                      # a deeper sand, so that neighboring phase columns stay apart
TINTS = (SAND, SAND2)                  # phase columns alternate the two sands


def sigkey(n4, where):
    """A signal's four nodes as wired at a port -> (key, o): key = (value pair, negation pair); o = -1 when the port takes
    the pairs exchanged, an inversion by wiring. The value pair is the one whose names lack the leading n (a1T a1C, na1T na1C)."""
    p, q = (n4[0], n4[1]), (n4[2], n4[3])
    if n4[2] == 'n' + n4[0] and n4[3] == 'n' + n4[1]:
        return (p, q), 1
    if n4[0] == 'n' + n4[2] and n4[1] == 'n' + n4[3]:
        return (q, p), -1
    raise ValueError(f'{where}: nodes {n4} are not one 4LAL signal (x and nx)')


def line_name(key):
    return re.sub(r'_?\d*T$', '', key[0][0])


def apply_gates(gates, v):
    for gt in gates:
        if gate_val(gt, v):
            if gt['kind'] == 'x':
                v[gt['row']] ^= 1
            else:
                a, b = gt['rows']
                v[a], v[b] = v[b], v[a]


def or_of_lines(samples, rows, names):
    """f as an OR of single lines (each literal that implies f), if it is one; else a plain note."""
    ls = [(r, p) for r in rows for p in (1, 0)
          if all(f for g, f in samples if g[r] == p) and any(g[r] == p for g, f in samples)]
    if ls and all(f == int(any(g[r] == p for r, p in ls)) for g, f in samples):
        return ' + '.join(('' if p else '-') + names[r] for r, p in ls)
    for s_, u, v in itertools.permutations(rows, 3):          # a multiplexer: Fredkin's outputs
        if all(f == (g[u] if g[s_] else g[v]) for g, f in samples):
            return f'{names[s_]} ? {names[u]} : {names[v]}'
    return '(AND/OR of the inputs)'



class Column:
    """A bench's column subcircuit (UTCOL...: lanes through phases 0-3, a cell or a buffer on each lane at each phase), or
    the phases a..b of it: the cells in phase order, and the lines through them. A line continues through a cell on the
    cell's row (pass-through, target, swap); a cell's new row starts a line, inserted below the lines the cell reads; a
    cell row with no output ends its line there."""

    def __init__(self, bench, col, subs, sheet, phases=None):
        bsubs = read_subckts(bench, want={col})
        if col not in bsubs:
            raise ValueError(f'{bench}: no subcircuit {col}')
        self.bench, self.col, self.prange = os.path.basename(bench), col, phases
        cells, insts = {}, []
        for k, t in enumerate(bsubs[col]['body']):
            if not t[0].upper().startswith('X'):
                continue
            pos = [x for x in t[1:] if '=' not in x]
            ctype, nodes = pos[-1], pos[:-1]
            if not ctype.startswith('L4_') or ctype not in subs:
                raise ValueError(f'{col}: {t[0]} is a {ctype}, not a 4L.cir cell')
            if ctype not in cells:
                c = Cell(subs, ctype, sheet)
                cells[ctype] = (c, plan(c))
            c, p = cells[ctype]
            clk = nodes[4 * len(c.sigs):4 * len(c.sigs) + 4]
            ph = int(clk[0][1:]) if re.match(r'^L[0-3]$', clk[0]) else -1
            if clk != [f'L{(ph + j) % 4}' for j in range(4)]:
                raise ValueError(f'{col}: {t[0]} has clocks {clk}, not a rotation of L0 L1 L2 L3')
            if phases and not (phases[0] <= ph <= phases[1]):
                continue
            ports = {s[0]: sigkey(nodes[4 * j:4 * j + 4], f'{col} {t[0]}') for j, s in enumerate(c.sigs)}
            tab = dict(c.fwd)
            insts.append(dict(name=t[0], cell=c, plan=p, phase=ph, order=k, ports=ports, tab=tab,
                              taps=[(s[0], ports[s[0]][0]) for s in c.taps]))
        # in a phase, the carriers first: a cell that reads a line (r) or another cell's copy of it (c) comes after them
        insts.sort(key=lambda d: (d['phase'], bool(d['cell'].reads or d['cell'].copies), d['order']))
        if not insts:
            raise ValueError(f'{col}: no cells in phases {phases}')
        self.insts, self.phases = insts, sorted({d['phase'] for d in insts})
        lines, rows, key2line, used, bound = [], [], {}, set(), {}
        for ii, d in enumerate(insts):
            c, p = d['cell'], d['plan']
            rm = {}
            for s in c.ins:
                key = d['ports'][s[0]][0]
                if key in used:
                    raise ValueError(f'{col}: {d["name"]} reads {key[0][0][:-1]}, which another cell has read')
                used.add(key)
                if key not in key2line:
                    key2line[key] = len(lines)
                    bound[key] = d['phase']                    # a column input enters at its first cell's phase
                    lines.append(dict(name=line_name(key), start=None, end=None, keys=[key]))
                    rows.append(key2line[key])
                rm[p['in_row'][s[0]]] = key2line[key]
            for s in c.reads:                                  # read, not consumed: the line goes on through its carrier
                key = d['ports'][s[0]][0]
                if key not in key2line:
                    key2line[key] = len(lines)
                    bound[key] = d['phase']
                    lines.append(dict(name=line_name(key), start=None, end=None, keys=[key]))
                    rows.append(key2line[key])
                rm[p['in_row'][s[0]]] = key2line[key]
            for s in c.copies:                                 # another cell's copy: a node of the line the cell reads
                key = d['ports'][s[0]][0]
                want = key2line.get(d['ports'][c.copy_of[s[0]]][0])
                if key2line.get(key) != want:
                    raise ValueError(f'{col}: {d["name"]}: copy {s[0]} on {key[0][0][:-1]}, not a node of the line it reads')
            after = max(rows.index(L) for L in rm.values()) if rm else len(rows) - 1
            for s in c.outs:
                key, r = d['ports'][s[0]][0], p['out_row'][s[0]]
                if r not in rm:
                    rm[r] = len(lines)
                    lines.append(dict(name=line_name(key), start=ii, end=None, keys=[]))
                    after += 1
                    rows.insert(after, rm[r])
                if key in key2line:
                    raise ValueError(f'{col}: {key[0][0][:-1]} is driven twice')
                key2line[key] = rm[r]
                bound[key] = d['phase'] + 1                    # an output is on the boundary after its cell's phase
                lines[rm[r]]['keys'].append(key)
            outrows = {p['out_row'][s[0]] for s in c.outs + c.reads}
            for r, L in rm.items():
                if r not in outrows:
                    lines[L]['end'] = ii
            d['rowmap'] = rm
        self.lines, self.rows, self.key2line, self.bound = lines, rows, key2line, bound
        self.ins = [L for L in rows if lines[L]['start'] is None]
        self.outs = [L for L in rows if lines[L]['end'] is None]

    def check(self, given=None):
        """The composition two ways, on every word of the column's input lines (4096 random words beyond 16 lines): through
        the netlist's cell tables, signal node by signal node with the wiring's inversions; and through the drawn gates and
        bubbles, line by line. Every signal must agree. Returns the samples [(inputs {line: bit}, outputs {line: bit})].
        given: the words to use instead, as {signal key: bit} (synth4l.py --draw: the words that reach the column in its ring,
        whose lines are related, so that a column that decomputes has legal words)."""
        n = len(self.ins)
        import random
        rnd = random.Random(1)
        if given is not None:
            words = [tuple(g[self.lines[L]['keys'][0]] for L in self.ins) for g in given]
        else:
            words = itertools.product((0, 1), repeat=n) if n <= 16 else \
                [tuple(rnd.randint(0, 1) for _ in range(n)) for _ in range(4096)]
        samples, self.skipped = [], 0
        for w in words:
            val = {self.lines[L]['keys'][0]: b for L, b in zip(self.ins, w)}
            lv = dict(zip(self.ins, w))
            for d in self.insts:
                c, p, ports, rm = d['cell'], d['plan'], d['ports'], d['rowmap']
                pv = lambda s_: val[ports[s_][0]] ^ (ports[s_][1] < 0)                  # noqa: E731
                x = tuple(pv(s[0]) for s in c.gin)
                for s in c.copies:
                    if pv(s[0]) != pv(c.copy_of[s[0]]):
                        raise ValueError(f'{self.col}: {d["name"]}: copy {s[0]} differs from the line it copies, inputs {w}')
                if x not in d['tab']:                  # not a legal word for this cell (an uncompute's inputs
                    break                              # that its own compute did not make): the word is skipped
                for s, b in zip(c.outs, d['tab'][x]):
                    val[ports[s[0]][0]] = b ^ (ports[s[0]][1] < 0)
                v = {r: 0 for r in rm}
                for s in c.gin:
                    r = p['in_row'][s[0]]
                    v[r] = lv[rm[r]] ^ (ports[s[0]][1] < 0)
                apply_gates(p['fwd'], v)
                for s in c.outs:
                    r = p['out_row'][s[0]]
                    lv[rm[r]] = v[r] ^ (ports[s[0]][1] < 0)
                    if lv[rm[r]] != val[ports[s[0]][0]]:
                        raise ValueError(f'{self.col}: {d["name"]}: the drawing gives {self.lines[rm[r]]["name"]} = '
                                         f'{lv[rm[r]]}, the netlist {val[ports[s[0]][0]]}, for inputs {w}')
            else:
                samples.append((dict(zip(self.ins, w)), {L: lv[L] for L in self.outs}))
                continue
            self.skipped += 1
        if not samples:
            raise ValueError(f'{self.col}: no input word is legal for every cell')
        return samples

    def equations(self, samples):
        names = {L: self.lines[L]['name'] for L in self.rows}
        out = []
        if len(self.ins) > 10:          # the search is over products of input lines: exponential (a synthesized ring's column)
            return []
        for L in self.outs:
            if L in self.ins:
                e = find_expr([(g, c[L] ^ g[L]) for g, c in samples], [x for x in self.ins if x != L])
                if e == []:
                    continue
                rhs = (f'{names[L]} XOR ' + ' XOR '.join(lit(cb, names) for cb in e) if e else
                       or_of_lines([(g, c[L]) for g, c in samples], self.ins, names))
            else:
                s = [(g, c[L]) for g, c in samples]
                e = find_expr(s, self.ins)
                rhs = ' XOR '.join(lit(cb, names) for cb in e) if e else or_of_lines(s, self.ins, names)
            out.append(f'{names[L]} out = {rhs}')
        return out


    def size(self):
        """H x W: the most lines crossing a phase boundary (column inputs and outputs included), and the phases."""
        p0, p1 = self.phases[0], self.phases[-1]
        alive = {b: 0 for b in range(p0, p1 + 2)}
        for L in self.rows:
            ln = self.lines[L]
            s = p0 if ln['start'] is None else self.insts[ln['start']]['phase'] + 1
            e = p1 + 1 if ln['end'] is None else self.insts[ln['end']]['phase']
            for b in range(s, e + 1):
                alive[b] += 1
        return max(alive.values()), p1 - p0 + 1


def inst_geom(d):
    """A cell's width in its phase column and its plane width."""
    p = d['plan']
    ng = max(len(p['fwd']), len(p['rev']))
    pw = max(plane_layout(p['fwd'])[2], plane_layout(p['rev'])[2])
    bub = any(o < 0 for key, o in d['ports'].values())
    w = 12 + pw + (12 if pw else 0) + ng * GP + 12 if ng else 0
    return max(w, 26 if bub else 0), pw


def inst_span(col, d):
    ks = [col.rows.index(L) for L in d['rowmap'].values()]
    return min(ks), max(ks)


def column_panel(cv, col, rev, geo, y0):
    """One half of a column: a shaded column per phase, the lines, every cell's planes, gates and wiring bubbles, and the
    taps of its setters (reverse half) or retractors (forward half). With geo['local'], a cell's planes sit in a band next to
    its own lines (below them in the forward half, above in the reverse), the band opened between rows; else in one band below
    (above) all the lines."""
    xa, xb = geo['xa'], geo['xb']
    lines, insts = col.lines, col.insts
    head = ('reverse half (the outputs return the inputs to rest, right to left)' if rev else 'forward half')
    cv.text(20, y0 + 14, head, font=cv.fb)
    top = y0 + 24
    lay = [plane_layout(d['plan']['rev'] if rev else d['plan']['fwd']) for d in insts]
    nrow = len(col.rows)
    anchor, gap = {}, {}
    for ii, (d, l_) in enumerate(zip(insts, lay)):
        if not l_[0]:
            continue
        lo, hi = inst_span(col, d) if geo['local'] else (0, nrow - 1)
        anchor[ii] = lo if rev else hi
        gap[anchor[ii]] = max(gap.get(anchor[ii], 0), l_[3])
    rows_top = top + 58
    ys, shift = [], 0
    for k in range(nrow):
        if rev and k in gap:
            shift += gap[k] + 28
        ys.append(rows_top + k * ROW + shift)
        if not rev and k in gap:
            shift += gap[k] + 28
    rowy = {L: ys[k] for k, L in enumerate(col.rows)}
    bot = ys[-1] + 22 + (gap[nrow - 1] + 28 if not rev and nrow - 1 in gap else 0)
    for k, (ph_, x0, x1) in enumerate(geo['cols']):
        cv.rect(x0, top, x1, bot, TINTS[k % 2])
        cv.text((x0 + x1) / 2, top + 18, f'phase {ph_}', font=cv.fb, anchor='ms')
        clk = f'(L{(ph_ + 1) % 4} -> L{ph_})' if rev else f'(L{ph_} -> L{(ph_ + 1) % 4})'
        cv.text((x0 + x1) / 2, top + 34, clk, font=cv.fs, anchor='ms')
    xgs = []
    for d, (cx0, cx1, pw) in zip(insts, geo['cells']):
        gates = d['plan']['rev'] if rev else d['plan']['fwd']
        xgs.append([cx1 - 12 - GP / 2 - k * GP for k in range(len(gates))] if rev else
                   [cx0 + 12 + pw + (12 if pw else 0) + GP / 2 + k * GP for k in range(len(gates))])

    def first_gate(ii, L):
        d = insts[ii]
        gates = d['plan']['rev'] if rev else d['plan']['fwd']
        r = next(r for r, L2 in d['rowmap'].items() if L2 == L)
        for x, gt in zip(xgs[ii], gates):
            if r in ([gt['row']] if gt['kind'] == 'x' else gt['rows']):
                return x
        raise ValueError(f'{d["name"]}: no gate makes line {lines[L]["name"]}')
    for L, y in rowy.items():
        ln = lines[L]
        st, en = ln['start'], ln['end']
        if not rev:
            a = xa if st is None else first_gate(st, L) - 16
            b = xb if en is None else geo['cells'][en][1] - 8
        else:
            b = xb if en is None else first_gate(en, L) + 16
            a = xa if st is None else geo['cells'][st][0] + 8
        cv.line([(a, y), (b, y)])
        if st is None:
            cv.text(xa - 6, y + 4, ln['name'] + ' in', anchor='rs')
        elif rev:
            cv.line([(a, y - 7), (a, y + 7)], 2)
            cv.text(a + 4, y - 5, ln['name'], font=cv.fs, fill=GREY)
        else:
            cv.text(a - 4, y + 4, f"{ln['name']} = 0", anchor='rs')
        if en is None:
            cv.text(xb + 6, y + 4, ln['name'] + ' out', anchor='ls')
        elif rev:
            cv.text(b + 4, y + 4, f"{ln['name']} = 0", anchor='ls')
        else:
            cv.line([(b, y - 7), (b, y + 7)], 2)
            cv.text(b - 4, y - 5, ln['name'], font=cv.fs, fill=GREY, anchor='rs')
    for ii, (d, (cx0, cx1, pw), (planes, ntr, pw_, ph_)) in enumerate(zip(insts, geo['cells'], lay)):
        gates = d['plan']['rev'] if rev else d['plan']['fwd']
        ry = {r: rowy[L] for r, L in d['rowmap'].items() if L in rowy}     # the gates style leaves idle lines out
        xp0 = cx0 + 12
        if planes:
            ya = ys[anchor[ii]]
            ptop = ya - 32 - ph_ if rev else ya + 30
        for k, off, tr0 in planes:
            t = g4.Tree(gates[k]['row'], gates[k]['plane'])
            t.place(ptop + off)
            draw_tree(cv, t, xp0 + tr0 * g4.TP, xp0 + ntr * g4.TP + 14, ry, xgs[ii][k], ry[gates[k]['row']])
        for x, gt in zip(xgs[ii], gates):
            draw_x(cv, x, ry, gt)
        c, p = d['cell'], d['plan']
        for s in c.ins + c.reads + c.outs:
            key, o = d['ports'][s[0]]
            if o < 0:
                r = p['in_row'][s[0]] if s[2] in 'ir' else p['out_row'][s[0]]
                cv.circle(cx0 + 6 if s[2] in 'ir' else cx1 - 6, ry[r], 5.5, False)
    # setter (p) and retractor (q) taps: a lettered box on the line, at the phase boundary where the tap reads it
    seen = {}
    for d in insts:
        for stem, key in d['taps']:
            if (stem[-1] == 'q') == rev or key not in col.key2line:
                continue
            L, b = col.key2line[key], col.bound[key]
            k = seen.get((L, b), 0)
            seen[(L, b)] = k + 1
            x = boundary_x(geo, b) + 18 * k
            y = rowy[L]
            colr = g4.BLUE if stem[-1] == 'p' else g4.ORANGE
            cv.poly([(x - 6, y - 6), (x + 6, y - 6), (x + 6, y + 6), (x - 6, y + 6)], 1.6, colr, face='white')
            cv.text(x, y + 4, 's' if stem[-1] == 'p' else 'r', font=cv.fs, anchor='ms', fill=colr)
            cv.text(x, y - 9, d['name'], font=cv.fs, anchor='ms', fill=GREY)
    return bot - y0 + 8


def boundary_x(geo, b):
    """x of phase boundary b: the left edge of phase b's column, or the gap after phase b - 1's."""
    at = {ph_: (x0, x1) for ph_, x0, x1 in geo['cols']}
    if b - 1 in at:
        return at[b - 1][1] + 5
    return at[b][0] - 5


def as_plane(gt):
    """A target whose control is an AND of two or more lines, drawn as G_FA draws its planes: an AND gate reading the lines
    (a bubble where a line is read on 0), its output the target's control. Same function: check() and the gate order are
    unaffected."""
    if gt['kind'] != 'x' or gt.get('plane') or len(gt['cube']) < 2:
        return gt
    return dict(kind='x', row=gt['row'], cube=(), plane=('AND', [('L', r, p, f'r{r}') for r, p in gt['cube']]))


def cell_equations(col, d):
    """Each line a cell writes, as a function of the lines it reads (the wiring's inversions included), e.g. 'g28 = -x6.g27',
    'c <- c XOR a.b'; from the cell's netlist table."""
    c, p, ports, rm = d['cell'], d['plan'], d['ports'], d['rowmap']
    names = {L: col.lines[L]['name'] for L in rm.values()}
    ins = [rm[p['in_row'][s[0]]] for s in c.gin]
    rows = {}
    for w in itertools.product((0, 1), repeat=len(ins)):
        lv = dict(zip(ins, w))
        x = tuple(lv[L] ^ (ports[s[0]][1] < 0) for s, L in zip(c.gin, ins))
        if x not in d['tab']:
            continue
        for s, b in zip(c.outs, d['tab'][x]):
            rows.setdefault(rm[p['out_row'][s[0]]], []).append((dict(lv), b ^ (ports[s[0]][1] < 0)))
    out = []
    for L, smp in rows.items():
        if L in ins:
            e = find_expr([(g, f ^ g[L]) for g, f in smp], [x for x in ins if x != L])
            if e:
                out.append(f'{names[L]} <- {names[L]} XOR ' + ' XOR '.join(lit(cb, names) for cb in e))
        else:
            e = find_expr(smp, ins)
            out.append(f'{names[L]} = ' + (' XOR '.join(lit(cb, names) for cb in e) if e else
                                            ('0' if e == [] else or_of_lines(smp, ins, names))))
    return out


def gates_view(col):
    """The 'gates' style (opt-in; the default drawing is unchanged): G_FA_qc's reading of a column. Every AND of lines is an
    AND gate feeding its target (as_plane); lines that only pass through on buffers (no gate, no inversion, no tap, in and out
    of the column) are left out and listed; each written line's equation goes in the header; a half with no gates is not drawn
    (in a synthesized ring, a forward column's lines return to rest in the ring's reverse cascade, a later column)."""
    import copy
    v = copy.copy(col)
    v.full_size = col.size()
    v.insts = []
    for d in col.insts:
        d2 = dict(d)
        p = dict(d['plan'])
        p['fwd'] = [as_plane(gt) for gt in p['fwd']]
        p['rev'] = [as_plane(gt) for gt in p['rev']]
        d2['plan'] = p
        v.insts.append(d2)
    busy = set()
    for d in v.insts:
        p, rm, c = d['plan'], d['rowmap'], d['cell']
        for gt in p['fwd'] + p['rev']:
            rs = ([gt['row']] if gt['kind'] == 'x' else list(gt['rows'])) + sorted(gate_reads(gt))
            busy |= {rm[r] for r in rs if r in rm}
        for s in c.ins + c.reads + c.outs:
            key, o = d['ports'][s[0]]
            if o < 0:
                busy.add(col.key2line[key])
        busy |= {col.key2line[key] for stem, key in d['taps'] if key in col.key2line}
    keep = [L for L in col.rows if L in busy or col.lines[L]['start'] is not None or col.lines[L]['end'] is not None]
    v.hidden = [col.lines[L]['name'] for L in col.rows if L not in keep]
    v.rows = keep
    v.eqs = [e for d in v.insts if d['plan']['fwd'] for e in cell_equations(col, d)]
    v.halves = [rev for rev in (True, False) if any(d['plan']['rev' if rev else 'fwd'] for d in v.insts)]
    return v


def wrap(items, width, sep='; '):
    out, cur = [], ''
    for it in items:
        if cur and len(cur) + len(sep) + len(it) > width:
            out.append(cur)
            cur = it
        else:
            cur = cur + sep + it if cur else it
    return out + ([cur] if cur else [])


def draw_column(col, samples, outdir, local=True, style='qc'):
    """style 'qc' (default): every line, both halves, ANDs as control dots; 'gates': gates_view's reading, file *_g.png."""
    if style == 'gates':
        col = gates_view(col)
    probe = Canvas(10, 10)
    names = [col.lines[L]['name'] for L in col.rows]
    labw = max(probe.tw(n + ' in') for n in names) + 14
    xa = 20 + labw
    x = xa + 30
    cols, cells = [], [None] * len(col.insts)
    for ph_ in col.phases:
        x0 = x
        slots = []                                     # cells side by side; with local, a cell shares a slot with
        for ii, d in enumerate(col.insts):             # cells of its phase whose lines it does not touch
            if d['phase'] != ph_:
                continue
            w, pw = inst_geom(d)
            if not w:
                cells[ii] = (x0 + 14, x0 + 14, 0)
                continue
            lo, hi = inst_span(col, d)
            for s in slots:
                if local and all(hi < a or lo > b for a, b in s['iv']):
                    break
            else:
                s = dict(iv=[], w=0, cells=[])
                slots.append(s)
            s['iv'].append((lo, hi))
            s['w'] = max(s['w'], w)
            s['cells'].append((ii, w, pw))
        cx = x0 + 14
        for s in slots:
            for ii, w, pw in s['cells']:
                cells[ii] = (cx, cx + w, pw)
            cx += s['w'] + 8
        x1 = max(cx + 6, x0 + 96, x0 + probe.tw(f'phase {ph_}', probe.fb) + 24)
        cols.append((ph_, x0, x1))
        x = x1 + 10
    geo = dict(xa=xa, xb=x + 20, cols=cols, cells=cells, local=local)
    gstyle = style == 'gates'
    H_, W_ = col.full_size if gstyle else col.size()
    rng = f', phases {col.phases[0]}-{col.phases[-1]}' if col.prange else ''
    titles = [f'{col.bench} {col.col}{rng}: {H_} x {W_}'] + ([] if gstyle else col.equations(samples))
    if gstyle:                          # each written line from the lines it reads; the column's closed form beside it when short
        whole = {e.split(' out = ')[0]: e.split(' out = ')[1] for e in col.equations(samples)}
        titles += wrap([e + (f'  (= {whole[e.split()[0]]})' if whole.get(e.split()[0], '(').count('(') == 0 and
                             whole.get(e.split()[0]) != e.split(' = ', 1)[-1] else '') for e in col.eqs], 150, ';   ')
    notes = ['cells: ' + '; '.join(f"{d['name']} {d['cell'].name} (phase {d['phase']})" for d in col.insts
                                    if d['cell'].name != 'L4_BUF') + '; L4_BUF elsewhere (no gates)']
    if gstyle:
        notes = wrap(notes[0].split('; '), 190)
        if col.hidden:
            notes += wrap([f'not drawn, carried through this column on buffers (no gates): {", ".join(col.hidden)}'], 190)
        if True not in col.halves:
            notes.append('reverse half not drawn: it has no gates here; the lines made here return to rest in the ring\'s '
                         'reverse cascade (their uncompute cells, a later column)')
    outside = [f"{d['name']}.{s}={key[0][0][:-1]}" for d in col.insts for s, key in d['taps'] if key not in col.key2line]
    if outside:
        notes.append('taps on signals outside the phases drawn: ' + ', '.join(outside))
    allg = [g for d in col.insts for g in d['plan']['fwd'] + d['plan']['rev']]
    legend = []
    if any(g['kind'] == 'swap' for g in allg):
        legend.append(('swap', 'swap: the two lines exchanged when the controls hold'))
    if any(o < 0 for d in col.insts for k, o in d['ports'].values()) or \
            any(g['kind'] == 'x' and not g['cube'] and not g.get('plane') for g in allg):
        legend.append(('bubble', 'inversion: wiring only (the rail pairs exchanged), no t-gates'))
    if any(g.get('plane') for g in allg):
        legend.append(('plane', "AND/OR gates: the t-gate network of a new line's value rail, read from the netlist"))
    roles = {s[-1] for d in col.insts for s, key in d['taps'] if key in col.key2line}
    if 'q' in roles:
        legend.append(('r', "retractor tap (forward half): the named cell reads this line here, to return an internal "
                            "node to rest"))
    if 'p' in roles:
        legend.append(('s', "setter tap (reverse half): the named cell reads this line here, to set an internal node "
                            "before its inputs return"))
    W = max(geo['xb'] + 12 + max(probe.tw(n + ' out') for n in names), probe.tw(titles[0], probe.ft) + 200,
            max(probe.tw(t, probe.fs) for t in notes) + 40, 760) + 20
    head = 30 + 20 * (len(titles) - 1) + 18 * len(notes) + 14
    halves = col.halves if gstyle else [True, False]
    hr = column_panel(probe, col, True, geo, 0) if True in halves else -20
    hf = column_panel(probe, col, False, geo, 0)
    foot = 56 + 24 * len(legend)
    H = head + hr + 20 + hf + foot
    cv = Canvas(W, H)
    cv.text(20, 30, titles[0] + '   (reversible gates)', font=cv.ft)
    y = 30
    for t in titles[1:]:
        y += 20
        cv.text(20, y, t)
    for t in notes:
        y += 18
        cv.text(20, y, t, font=cv.fs, fill=GREY)
    if True in halves:
        column_panel(cv, col, True, geo, head)
    ysep = head + hr + 6
    if True in halves:
        cv.line([(20, ysep), (W - 20, ysep)], 1, '#999999')
    cv.text(W - 20, ysep - 4 if True in halves else ysep + 28, 'each cell is one phase: inputs on its first clock, outputs on '
            'the next; one wire per 4LAL line', font=cv.fs, anchor='rs', fill=GREY)
    column_panel(cv, col, False, geo, ysep + 14)
    legend_block(cv, H - foot + 18, legend, 'shaded: one column per phase')
    os.makedirs(outdir, exist_ok=True)
    tag = (f'_p{col.phases[0]}-{col.phases[-1]}' if col.prange else '') + ('' if local else '_stack')
    out = os.path.join(outdir, f'4L_{os.path.splitext(col.bench)[0]}_{col.col}{tag}_{"g" if gstyle else "qc"}.png')
    cv.save(out)
    return out


def legend_block(cv, yl, legend, shaded):
    cv.circle(30, yl, 8, False)
    cv.line([(22, yl), (38, yl)], 1.6)
    cv.line([(30, yl - 8), (30, yl + 8)], 1.6)
    cv.text(46, yl + 4, 'target: the line becomes line XOR (AND of its controls)')
    cv.circle(420, yl, 4.5, True)
    cv.text(432, yl + 4, 'control on 1')
    cv.circle(540, yl, 4.5, False)
    cv.text(552, yl + 4, 'control on 0')
    for k, (sym, text) in enumerate(legend):
        y2 = yl + 24 * (k + 1)
        if sym == 'swap':
            cv.line([(24, y2 - 6), (36, y2 + 6)], 2)
            cv.line([(24, y2 + 6), (36, y2 - 6)], 2)
        elif sym == 'bubble':
            cv.line([(18, y2), (42, y2)])
            cv.circle(30, y2, 5.5, False)
        elif sym in ('r', 's'):
            colr = g4.ORANGE if sym == 'r' else g4.BLUE
            cv.line([(18, y2), (42, y2)])
            cv.poly([(24, y2 - 6), (36, y2 - 6), (36, y2 + 6), (24, y2 + 6)], 1.6, colr, face='white')
            cv.text(30, y2 + 4, sym, font=cv.fs, anchor='ms', fill=colr)
        else:
            cv.poly([(20 + 0.4 * x, y2 + 0.5 * y) for x, y in g4.or_shape(0, 0)], w=1.6)
        cv.text(46, y2 + 4, text)
    cv.text(24, yl + 24 * len(legend) + 26, shaded, font=cv.fs, fill='#444444')


# ---------------------------------------------------------------------------------------------------------
# a whole ring in one picture (synth4l.py --draw ring; opt-in)

RR = 22                     # row pitch
GWR = 26                    # AND body width
TPX = 9                     # trunk pitch
PINR = 8                    # pin pitch on a gate


def ring_expr(samples, rows):
    """f over rows as (negated, cubes): one cube (an AND of literals), its complement (a NAND), or find_expr's XOR of lines."""
    e = find_expr(samples, rows)
    if e is not None and len(e) <= 1:
        return False, e
    e2 = find_expr([(g, 1 - f) for g, f in samples], rows)
    if e2 is not None and len(e2) == 1 and e2[0]:
        return True, e2
    if e is None:
        raise ValueError(f'not a cube, a NAND or an XOR of lines: {samples[:4]}')
    return False, e


def inst_ops(col, d):
    """A cell instance as operations on its column's lines, read from its netlist table with the wiring's inversions:
    ('set', L, neg, cubes) a new line; ('xor', L, neg, cubes) a line through it changed in place; ('clear', L, neg, cubes) a
    consumed line, returned to rest: its value as a function of the other lines it reads. A buffer gives none."""
    c, p, ports, rm = d['cell'], d['plan'], d['ports'], d['rowmap']
    inv = lambda s_: int(ports[s_[0]][1] < 0)                                    # noqa: E731
    gl = [rm[p['in_row'][s[0]]] for s in c.gin]
    ol = [rm[p['out_row'][s[0]]] for s in c.outs]
    smp = []
    for w, o in d['tab'].items():
        smp.append(({L: b ^ inv(s) for L, s, b in zip(gl, c.gin, w)}, {L: b ^ inv(s) for L, s, b in zip(ol, c.outs, o)}))
    ops = []
    for L in ol:
        if L in gl:
            neg, e = ring_expr([(lv, ov[L] ^ lv[L]) for lv, ov in smp], [x for x in gl if x != L])
            if neg or e:
                ops.append(('xor', L, neg, e))
        else:
            ops.append(('set', L) + ring_expr([(lv, ov[L]) for lv, ov in smp], gl))
    for s, L in zip(c.gin, gl):
        if s in c.ins and L not in ol:
            rows = [x for x in gl if x != L]
            ops.append(('clear', L) + ring_expr([({k: v for k, v in lv.items() if k != L}, lv[L]) for lv, ov in smp], rows))
    return ops


class RingView:
    """A ring's columns chained into one: global lines (a column's output continues as the next column's input of the same
    signal), each cell's operations on them, at the ring's phase (4 per column), and a row per line, a row reused once its
    line is back at rest (left-edge packing: as many rows as the most lines alive in one phase; a new line takes the free row
    nearest the lines it reads)."""

    def __init__(self, cols):
        self.lines, self.ops, self.key2line = [], [], {}
        for j, col in enumerate(cols):
            lmap = {}
            for L in col.rows:
                ln = col.lines[L]
                if ln['start'] is None:
                    k0 = ln['keys'][0]
                    if j and k0 not in self.key2line:
                        raise ValueError(f'COL{j}: input {ln["name"]} is no output of COL{j - 1}')
                    g = self.key2line.get(k0) if j else None
                    if g is None:
                        g = len(self.lines)
                        self.lines.append(dict(name=ln['name'], start=None, end=None))
                else:
                    g = len(self.lines)
                    self.lines.append(dict(name=ln['name'], start=4 * j + col.insts[ln['start']]['phase'], end=None))
                lmap[L] = g
                for k in ln['keys']:
                    self.key2line[k] = g
                if ln['end'] is not None:
                    self.lines[g]['end'] = 4 * j + col.insts[ln['end']]['phase']
            for d in col.insts:
                for kind, L, neg, e in inst_ops(col, d):
                    self.ops.append(dict(kind=kind, line=lmap[L], neg=neg, cubes=[tuple((lmap[r], q) for r, q in cb) for cb in e],
                                         phase=4 * j + d['phase'], inst=f'COL{j}.{d["name"]}', cell=d['cell'].name))
        self.nph = 4 * len(cols)
        for o in self.ops:
            ln = self.lines[o['line']]
            if (o['kind'] == 'set') != (ln['start'] == o['phase']) or (o['kind'] == 'clear') != (ln['end'] == o['phase']):
                raise ValueError(f'{o["inst"]}: a {o["kind"]} of {ln["name"]} in phase {o["phase"]}, '
                                 f'the line lives {ln["start"]}..{ln["end"]}')
        self.inputs = [g for g, ln in enumerate(self.lines) if ln['start'] is None]
        life = [(-1 if ln['start'] is None else ln['start'], self.nph if ln['end'] is None else ln['end']) for ln in self.lines]
        self.nrows = max(sum(1 for a, b in life if a <= P <= b) for P in range(-1, self.nph + 1))
        self.row, last = {}, [None] * self.nrows
        for k, g in enumerate(self.inputs):
            self.row[g], last[k] = k, life[g][1]
        setop = {o['line']: o for o in self.ops if o['kind'] == 'set'}
        for g in sorted((g for g in range(len(self.lines)) if g not in self.row), key=lambda g: (life[g][0], g)):
            rs = [self.row[r] for cb in setop[g]['cubes'] for r, q in cb] if g in setop else []
            t = sum(rs) / len(rs) if rs else 0
            free = [r for r in range(self.nrows) if last[r] is None or last[r] < life[g][0]]
            r = min(free, key=lambda r: (abs(r - t), r))
            self.row[g], last[r] = r, life[g][1]

    def eval(self, word, at=()):
        """The ring's lines for one input word (bits of the input lines, in order), phase by phase; every return to rest is
        checked (the line's value must be the function it is returned by). Returns ({boundary: {line: bit}} for the
        boundaries in at, {line: bit} at the end)."""
        v = dict(zip(self.inputs, word))
        snaps = {}
        f = lambda o: o['neg'] ^ (sum(all(v[r] == q for r, q in cb) for cb in o['cubes']) & 1)     # noqa: E731
        byph = {}
        for o in self.ops:
            byph.setdefault(o['phase'], []).append(o)
        for P in range(self.nph):
            if P in at:
                snaps[P] = dict(v)
            # a setter reads its lines at the phase's start; a retractor (its gates are the cell's reverse half) reads them at
            # its end, after this phase's setters (an advanced schedule recomputes a line in the phase that reads it to retract another)
            new = [(o, f(o)) for o in byph.get(P, []) if o['kind'] != 'clear']
            for o, b in new:
                if o['kind'] == 'set':
                    v[o['line']] = b
                else:
                    v[o['line']] ^= b
            new = [(o, f(o)) for o in byph.get(P, []) if o['kind'] == 'clear']
            for o, b in new:
                if v[o['line']] != b:
                    raise ValueError(f'{o["inst"]}: {self.lines[o["line"]]["name"]} is {v[o["line"]]}, its retractor gives {b}')
            for o, b in new:
                del v[o['line']]
        if self.nph in at:
            snaps[self.nph] = dict(v)
        return snaps, v

    def text(self, o):
        nm = lambda g: self.lines[g]['name']                                    # noqa: E731
        rhs = ' XOR '.join('.'.join(('' if q else '-') + nm(r) for r, q in cb) or '1' for cb in o['cubes']) or '0'
        if o['neg']:
            rhs = f'-({rhs})' if '.' in rhs else '-' + rhs
        return f'{nm(o["line"])} <- {nm(o["line"])} XOR {rhs}' if o['kind'] == 'xor' else f'{nm(o["line"])} = {rhs}'


def and_body(x0, y, h, left=False):
    """A small AND symbol from x0 to x0 + GWR, its round side to the right (or, left=True, to the left)."""
    r = h / 2
    pts = [(x0, y - r), (x0 + GWR - r, y - r)]
    pts += [(x0 + GWR - r + r * math.cos(a), y + r * math.sin(a)) for a in [-math.pi / 2 + k * math.pi / 16 for k in range(17)]]
    pts += [(x0, y + r)]
    return [(2 * x0 + GWR - px, py) for px, py in pts] if left else pts


def pack(spans, gap=3):
    """Interval packing: spans [(lo, hi, item)] -> {item: slot}, slot 0 first; spans sharing a slot do not overlap."""
    ends, slot = [], {}
    for lo, hi, it in sorted(spans, key=lambda s: (s[0], s[1])):
        for k, e in enumerate(ends):
            if e + gap < lo:
                ends[k], slot[it] = hi, k
                break
        else:
            ends.append(hi)
            slot[it] = len(ends) - 1
    return slot


def draw_ring(view, outdir, name, title='', marks=None, sections=(), notes=()):
    """The whole ring in one picture: one shaded column per phase, the ring's columns of four phases side by side. An AND that
    sets a new line sits where the line starts, its round side to the right; an AND that returns a line to rest sits where the
    line ends, facing left (read right to left, it sets the line). Each line a gate reads comes down (or up) a trunk, with a dot
    where the trunk meets the line, and a bubble at the gate's pin where the line is read on 0. An XOR into a line in place
    (CNOT) is drawn as a control dot and a target; an inversion by wiring as a bubble on the line. marks: {boundary: [(line,
    label)]}, e.g. the outputs at node N. File <outdir>/4L_<name>_ring.png."""
    marks = marks or {}
    byph = {P: [o for o in view.ops if o['phase'] == P] for P in range(view.nph)}
    probe = Canvas(10, 10)
    nm = lambda g: view.lines[g]['name']                                        # noqa: E731
    labw = max(probe.tw(nm(g)) for g in view.inputs) + 14
    # header text: each phase's new lines and in-place changes; the returns to rest mirror them
    heads = []
    for P in range(view.nph):
        t = [view.text(o) for o in byph[P] if o['kind'] != 'clear']
        if t:
            hs = wrap(t, 250, ';  ')
            heads += [f'phase {P}:  ' + hs[0]] + ['       ' + h for h in hs[1:]]
    ncl = sum(1 for o in view.ops if o['kind'] == 'clear')
    if ncl:
        heads.append(f"{ncl} lines are returned to rest by ANDs facing left (each the line's own AND, read right to left)")
    top = 40 + 18 * (len(heads) + len(notes)) + 20
    band = top + 64                                                             # the rows start below the phase labels
    Y = lambda g: band + 24 + view.row[g] * RR                                  # noqa: E731
    # geometry, phase by phase: [trunks of the ANDs that set][those ANDs][in-place XORs][ANDs that return][their trunks]
    x = 20 + labw + 24
    geo = []
    for P in range(view.nph):
        if P and P % 4 == 0:
            x += 14                                                             # a ring column's edge
        x0 = x
        x += 10
        g = dict(P=P, x0=x0)
        sets = [o for o in byph[P] if o['kind'] == 'set' and len(o['cubes']) == 1 and o['cubes'][0]]
        clears = [o for o in byph[P] if o['kind'] == 'clear' and len(o['cubes']) == 1 and o['cubes'][0]]
        xors = [o for o in byph[P] if o not in sets and o not in clears]
        for key, gs in (('s', sets), ('c', clears)):
            pins, spans = {}, []
            for o in gs:
                lits = sorted(o['cubes'][0], key=lambda rq: view.row[rq[0]])
                ty, k = Y(o['line']), len(lits)
                o['pins'] = [(r, q, ty + (i - (k - 1) / 2) * PINR) for i, (r, q) in enumerate(lits)]
                for r, q, py in o['pins']:
                    pins.setdefault(r, []).append(py)
            for r, ps in pins.items():
                ys = ps + [Y(r)]
                spans.append((min(ys), max(ys), r))
            g[key + 'trunks'] = spans
            g[key + 'slot'] = pack(spans)
            g[key + 'ops'] = gs
        ns = max(g['sslot'].values(), default=-1) + 1
        g['xt_s'] = x
        x += ns * TPX
        if sets:
            x += 8
            g['xg_s'] = x
            x += GWR + 10 + 18
        xs = []
        for o in xors:
            for cb in o['cubes'] or [()]:
                rs = [Y(r) for r, q in cb] + [Y(o['line'])]
                xs.append((min(rs), max(rs), (id(o), cb)))
        xslot = pack(xs, 6)
        nx = max(xslot.values(), default=-1) + 1
        g['xors'] = [(o, cb, x + 12 + 22 * xslot[(id(o), cb)]) for o in xors for cb in (o['cubes'] or [()])]
        x += 22 * nx + (8 if nx else 0)
        if clears:
            x += 18
            g['xg_c'] = x
            x += GWR + 8
        nc = max(g['cslot'].values(), default=-1) + 1
        g['xt_c'] = x
        x += nc * TPX
        x = max(x + 8, x0 + 34)
        if P + 1 in marks:                                                     # room for the labels at the boundary after it
            x += max(probe.tw(lab, probe.fs) for gi, lab in marks[P + 1]) + 10
        g['x1'] = x
        geo.append(g)
        x += 4
    xr = x + 10
    W = xr + max(probe.tw(nm(g) + '  ') for g in range(len(view.lines))) + 60
    W = max(W, max((probe.tw(t, probe.fs) for t in heads + list(notes)), default=0) + 60)
    bot = band + 24 + (view.nrows - 1) * RR + 18
    H = bot + 150
    cv = Canvas(W, H)
    cv.text(20, 30, title or f'{name}: the whole ring, {view.nph} phases, {view.nrows} rows', font=cv.ft)
    yy = 30
    for t in heads:
        yy += 18
        cv.text(20, yy, t, font=cv.fs)
    for t in notes:
        yy += 18
        cv.text(20, yy, t, font=cv.fs, fill=GREY)
    for g in geo:
        cv.rect(g['x0'], band - 8, g['x1'], bot, TINTS[g['P'] % 2])
        cv.text((g['x0'] + g['x1']) / 2, band + 6, str(g['P']), font=cv.fb, anchor='ms')
    for j in range(view.nph // 4):
        a, b = geo[4 * j]['x0'], geo[4 * j + 3]['x1']
        cv.line([(a, band - 22), (b, band - 22)], 1, '#999999')
        cv.text((a + b) / 2, band - 26, f'COL{j}', font=cv.fs, anchor='ms', fill=GREY)
    for P0, P1, lab in sections:
        a, b = geo[P0]['x0'], geo[P1 - 1]['x1']
        cv.line([(a, band - 44), (b, band - 44)], 2)
        cv.text((a + b) / 2, band - 48, lab, font=cv.fb, anchor='ms')
    cv.text(20, band + 6, 'phase', font=cv.fs, fill=GREY)
    # the lines
    sx, ex = {}, {}
    for g in geo:
        for o in g['sops']:
            sx[o['line']] = g['xg_s'] + GWR + (6 if o['neg'] else 0)
        for o in g['cops']:
            ex[o['line']] = g['xg_c'] - (6 if o['neg'] else 0)
        for o, cb, xx in g['xors']:
            if o['kind'] == 'set' and o['line'] not in sx:
                sx[o['line']] = xx - 10
            if o['kind'] == 'clear':
                ex[o['line']] = max(ex.get(o['line'], 0), xx + 10)
    xa = 20 + labw
    for gi, ln in enumerate(view.lines):
        y = Y(gi)
        a = xa if ln['start'] is None else sx[gi]
        b = xr if ln['end'] is None else ex[gi]
        cv.line([(a, y), (b, y)])
        if ln['start'] is None:
            cv.text(xa - 6, y + 4, ln['name'], anchor='rs')
        else:
            cv.text(a + 3, y - 4, ln['name'], font=cv.fs, fill=GREY)
        if ln['end'] is None:
            cv.text(xr + 6, y + 4, ln['name'], anchor='ls')
        else:
            cv.text(b - 3, y - 4, ln['name'], font=cv.fs, fill=GREY, anchor='rs')
    # gates and trunks
    for g in geo:
        for key, xg, sign in (('s', g.get('xg_s'), -1), ('c', g.get('xg_c'), 1)):
            if xg is None:
                continue
            nsl = max(g[key + 'slot'].values(), default=-1) + 1
            xt = {r: (g['xt_s'] + TPX * (nsl - 1 - g['sslot'][r]) if key == 's' else g['xt_c'] + TPX * g['cslot'][r])
                  for lo, hi, r in g[key + 'trunks']}
            for lo, hi, r in g[key + 'trunks']:
                cv.line([(xt[r], lo), (xt[r], hi)], 1.4)
                cv.circle(xt[r], Y(r), 3, True)
            for o in g[key + 'ops']:
                ty = Y(o['line'])
                h = max(16, PINR * len(o['pins']) + 2)
                pin_x = xg if key == 's' else xg + GWR
                for r, q, py in o['pins']:
                    cv.line([(xt[r], py), (pin_x + sign * (6 if not q else 0), py)], 1.4)
                    if not q:
                        cv.circle(pin_x + sign * 3, py, 3, False)
                if len(o['pins']) >= 2:
                    cv.poly(and_body(xg, ty, h, key == 'c'), 1.6)
                else:                                                   # a copy: a buffer triangle
                    tri = [(xg, ty - 7), (xg + GWR - 6, ty), (xg, ty + 7)]
                    cv.poly(tri if key == 's' else [(2 * xg + GWR - px, py) for px, py in tri], 1.6)
                if o['neg']:
                    cv.circle(xg + GWR + 3 if key == 's' else xg - 3, ty, 3, False)
        for o, cb, xx in g['xors']:
            ty = Y(o['line'])
            if not cb and o['kind'] == 'xor':                           # XOR 1: an inversion
                cv.circle(xx, ty, 5.5, False)
                continue
            ys = [Y(r) for r, q in cb] + [ty]
            cv.line([(xx, min(ys)), (xx, max(ys))], 1.6)
            for r, q in cb:
                cv.circle(xx, Y(r), 4, bool(q))
            cv.circle(xx, ty, 7, False)
            cv.line([(xx - 7, ty), (xx + 7, ty)], 1.6)
            cv.line([(xx, ty - 7), (xx, ty + 7)], 1.6)
    # marks at phase boundaries
    for B, items in marks.items():
        xb = geo[B]['x0'] - 2 if B < view.nph else xr - 4
        for gi, lab in items:
            y = Y(gi)
            cv.line([(xb, y - 6), (xb, y + 6)], 2, g4.BLUE)
            cv.text(xb - 4, y - 4, lab, font=cv.fs, fill=g4.BLUE, anchor='rs')
    # legend
    yl = bot + 34
    cells = lambda k: ', '.join(sorted({o['cell'] for o in view.ops if o['kind'] == k}))    # noqa: E731
    cv.poly(and_body(24, yl, 16), 1.6)
    cv.text(60, yl + 4, f'sets a new line, the AND of the lines it reads ({cells("set")}); a bubble at a pin: that line is read on 0')
    if ncl:
        cv.poly(and_body(24, yl + 24, 16, True), 1.6)
        cv.text(60, yl + 28, f'returns a line to rest: the same AND, read right to left ({cells("clear")})')
    if any(o['kind'] == 'xor' for o in view.ops):
        cv.circle(36, yl + 48, 7, False)
        cv.line([(29, yl + 48), (43, yl + 48)], 1.6)
        cv.line([(36, yl + 41), (36, yl + 55)], 1.6)
        cv.text(60, yl + 52, "target: the line XOR its control lines' AND; a bubble on a line alone: an inversion, wiring only "
                             f'({cells("xor")})')
    mk = any(marks.values())
    cv.text(24, yl + 76, 'shaded: one column per phase, four per ring column; between gates a line is carried on buffers '
                         '(L4_BUF, no gates); a row is reused once its line is at rest' +
            ('; blue: where the outputs are read (out<j> = line, or its complement)' if mk else ''), font=cv.fs, fill='#444444')
    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, f'4L_{name}_ring.png')
    cv.save(out)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cells', nargs='*', help='cells of 4L.cir; with --bench, column subcircuits of the bench')
    ap.add_argument('--bench', help='a bench deck (lib/UT_4L_*.cir): draw its column subcircuits, cells composed')
    ap.add_argument('--phases', help='with --bench: only these phases, e.g. 1-3')
    ap.add_argument('--layout', choices=('local', 'stack'), default='local',
                    help="with --bench: 'local' (default): a cell's AND/OR gates beside its own lines, cells of a phase that "
                         "touch different lines sharing horizontal space; 'stack': cells side by side, gates below all lines")
    ap.add_argument('--style', choices=('qc', 'gates'), default='qc',
                    help="with --bench: 'qc' (default) as before; 'gates' (opt-in, files *_g.png): G_FA_qc's reading -- each AND "
                         "an AND gate feeding its target, idle lines left out, equations in the header, a half with no gates omitted")
    ap.add_argument('--outdir', default=os.path.join(OUT, 'draw4l'))
    ap.add_argument('--check', action='store_true', help='run the checks, draw nothing')
    a = ap.parse_args()
    lib = os.path.join(LIB, '4L.cir')
    subs = read_subckts(lib)
    subs.update(read_subckts(os.path.join(COMMON, '2L.cir'), want={'PHAS2'}))
    sheet = datasheet(lib)
    if a.bench:
        bench = a.bench if os.path.isfile(a.bench) else os.path.join(LIB, a.bench)
        rng = tuple(int(x) for x in a.phases.split('-')) if a.phases else None
        bad = 0
        for cn in a.cells:
            try:
                col = Column(bench, cn, subs, sheet, rng)
                samples = col.check()
            except (ValueError, NotImplementedError) as e:
                print(f'{cn}: ERROR: {e}')
                bad += 1
                continue
            H_, W_ = col.size()
            msg = (f'{cn}: {len(col.insts)} cells, {len(col.rows)} lines, {H_} x {W_}; {len(samples)} input words agree' + (f' ({col.skipped} not legal, skipped)' if col.skipped else '') + '; '
                   + '; '.join(col.equations(samples)))
            if not a.check:
                msg += f'  -> {os.path.relpath(draw_column(col, samples, a.outdir, a.layout == 'local', a.style), ROOT)}'
            print(msg)
        sys.exit(1 if bad else 0)
    names = a.cells or [n for n in subs if n.startswith('L4_')]
    bad = 0
    for n in names:
        try:
            cell = Cell(subs, n, sheet)
            p = plan(cell)
        except NotImplementedError as e:
            print(f'{n}: skipped: {e}')
            continue
        except ValueError as e:
            print(f'{n}: ERROR: {e}')
            bad += 1
            continue
        msg = (f'{n}: {cell.nwords[0]} of {cell.nwords[1]} input words; t-gates {cell.ntg} = {cell.nfwd} forward + {cell.nrev} reverse; '
               f'forward {len(p["fwd"])} gates, reverse {len(p["rev"])}; ' + '; '.join(equations(p)))
        if not a.check:
            msg += f'  -> {os.path.relpath(draw(p, a.outdir), ROOT)}'
        print(msg)
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
