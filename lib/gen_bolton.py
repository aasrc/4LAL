"""gen_bolton.py -- bolt-ons on the 4LAL register, and their unit-test benches.

Batch 1 (2026-11-25): NOT, AND2, CNOT, Toffoli and its inverted-control variants; the null
bolt-on is the register itself (UT_4L_BUF).

A bolt-on at node k: t-gate networks from node k's clock, one for f (to y) and its dual for not f (to -y), each switch gated by an input
line's copy at node k-1 and twinned by the same line's copy at node k+1 (the register carries every input there: correct by
construction). Its outputs are new (nascent) variables at node k, used one of four ways:
  float    left alone: they rise and fall with the clock, returned to rest by their own twins (observable, no reader needed);
  carry    continued by the register as an ordinary line;
  recover  joined to an existing line's last node, which the bolt-on returns to rest (it must have that line's value);
  (CNOT, Toffoli) a new target line born at node k by one bolt-on, the old target ending at node k+1, recovered by the inverse bolt-on.

    python lib/gen_bolton.py                  # writes 4Lb.cir and the benches into this folder (lib/)
    python lib/gen_bolton.py run [--freq F,F,...] [--rst] [-j N] [BENCH ...]     # lib/run_ut4l.py on them
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
import gen4l  # noqa: E402
from gen4l import Col, sig4, CLK, cover_best, bench, rst_fet, rst_guard  # noqa: E402


def write_here(name, text):
    with open(os.path.join(HERE, name), 'w', newline='') as f:
        f.write(text.strip('\n').replace('\n', '\r\n') + '\r\n')


gen4l.write = write_here           # every deck gen4l writes for this script goes beside it

# ------------------------------------------------------------------------------------------------------------- formulas and networks
# ('L', line, neg) a literal; ('A', [kids]) AND (series); ('O', [kids]) OR (parallel)


def L(x):
    return ('L', x, False)


def N(x):
    return ('L', x, True)


def A(*k):
    return ('A', list(k))


def O(*k):
    return ('O', list(k))


def dual(f):
    """not f, as the series-parallel dual: series and parallel exchanged, literals complemented."""
    if f[0] == 'L':
        return ('L', f[1], not f[2])
    return ('O' if f[0] == 'A' else 'A', [dual(k) for k in f[1]])


def ev(f, v):
    if f[0] == 'L':
        return v[f[1]] ^ f[2]
    r = [ev(k, v) for k in f[1]]
    return all(r) if f[0] == 'A' else any(r)


def words(xs):
    """every assignment {line: 0/1} of the lines xs"""
    return [{x: (w >> i) & 1 for i, x in enumerate(xs)} for w in range(1 << len(xs))]


def sop_neg(f):
    """not f as an OR of products, each as short as it can be: the shallowest network for not f. The dual (series and
    parallel exchanged) can be deeper: for MAJ3 = a.b + b.c + a.c it is (-a + -b).(-b + -c).(-a + -c), 3 in series, where
    -a.-b + -b.-c + -a.-c is 2. Found from the truth table: every point of not f gets the shortest product inside not f
    that holds it, so the series depth is the least possible; then a greedy cover by those products."""
    xs = []
    for x in lines_of(f):
        if x not in xs:
            xs.append(x)
    off = [i for i, v in enumerate(words(xs)) if not ev(f, v)]
    if not off:
        raise ValueError(f'not ({text(f)}) is never true: no network')
    offs = set(off)
    cubes = []                                   # (literals, points), products inside not f, fewest literals first
    for k in range(len(xs) + 1):
        for m in range(1 << len(xs)):
            if bin(m).count('1') != k:
                continue
            for val in range(1 << len(xs)):
                if val & ~m:
                    continue
                pts = [p for p in range(1 << len(xs)) if p & m == val]
                if set(pts) <= offs:
                    cubes.append(([(xs[i], not (val >> i) & 1) for i in range(len(xs)) if (m >> i) & 1], set(pts)))
    w = max(min(len(c) for c, pts in cubes if p in pts) for p in off)
    cand = [(c, pts) for c, pts in cubes if len(c) <= w]
    left, chosen = set(off), []
    while left:
        c, pts = max(cand, key=lambda cp: (len(cp[1] & left), -len(cp[0])))
        chosen.append(c)
        left -= pts
    prods = [('L',) + c[0] if len(c) == 1 else A(*[('L', x, n) for x, n in c]) for c in chosen]
    return prods[0] if len(prods) == 1 else O(*prods)


def text(f, top=True):
    if f[0] == 'L':
        return ('-' if f[2] else '') + f[1]
    s = ('.' if f[0] == 'A' else ' + ').join(text(k, False) for k in f[1])
    return s if top or f[0] == 'A' else f'({s})'


def lines_of(f):
    return [f[1]] if f[0] == 'L' else [x for k in f[1] for x in lines_of(k)]


def depth(f):
    if f[0] == 'L':
        return 1
    d = [depth(k) for k in f[1]]
    return sum(d) if f[0] == 'A' else max(d)


def network(f, src, dst, mid):
    """Switches (drain, literal, source) of f's series-parallel network from src to dst; mid() names a new internal node."""
    if f[0] == 'L':
        return [(dst, f, src)]
    if f[0] == 'O':
        return [s for k in f[1] for s in network(k, src, dst, mid)]
    out, a = [], src
    for i, k in enumerate(f[1]):
        b = dst if i == len(f[1]) - 1 else mid()
        out += network(k, a, b, mid)
        a = b
    return out


class Bolt:
    """A bolt-on type: outputs (name, formula over its input lines); the subcircuit BO_<name> (4Lb.cir).

    neg says how each -y network is built: None, the dual of y's formula (series and parallel exchanged; the cells kept here);
    'shallow', the dual unless the OR of products of sop_neg has fewer t-gates in series (MAJ3: 2, not 3); or {output: formula}.
    Whichever it is, it is checked to be not y on every input word."""
    def __init__(self, name, outs, note='', neg=None):
        self.name, self.outs, self.note = name, outs, note
        seen = []
        for _, f in outs:
            for x in lines_of(f):
                if x not in seen:
                    seen.append(x)
        self.ins = seen
        self.nets = []          # (output wire base, rail, switches, internal nodes) per output polarity and rail
        for y, f in outs:
            if neg is None or neg == 'shallow':
                nf = dual(f)
                if neg == 'shallow' and depth(sop_neg(f)) < depth(nf):
                    nf = sop_neg(f)
            else:
                nf = neg[y]
            bad = [v for v in words(seen) if ev(nf, v) == ev(f, v)]
            if bad:
                raise ValueError(f'BO_{name}: {text(nf)} is not -({text(f)}) at {bad[0]}')
            for base, g in ((y, f), ('n' + y, nf)):
                cnt = [0]

                def mid():
                    cnt[0] += 1
                    return f'{base}_m{cnt[0]}'
                sw = network(g, 'CLK', base, mid)
                self.nets.append((base, g, sw, [f'{base}_m{i}' for i in range(1, cnt[0] + 1)]))

    def internal(self):
        return [m for _, _, _, ms in self.nets for m in ms]

    def charged(self, v):
        """{internal node: 0/1}: charged iff joined to the clock through conducting switches (inputs v)."""
        out = {}
        for base, g, sw, ms in self.nets:
            par = {}

            def find(a):
                while par.get(a, a) != a:
                    a = par[a]
                return a
            for d, lit, s in sw:
                if ev(lit, v):
                    par[find(d)] = find(s)
            for m in ms:
                out[m] = int(find(m) == find('CLK'))
        return out

    def tgates(self):
        return 2 * 2 * sum(len(sw) for _, _, sw, _ in self.nets)       # T and C rails, switch and twin

    def subckt(self):
        ports = ' '.join(sig4(f'{x}p') for x in self.ins) + ' ' + ' '.join(sig4(f'{x}q') for x in self.ins) + ' ' \
            + ' '.join(sig4(y) for y, _ in self.outs)
        ims = self.internal()
        par = ' '.join(f's{i}=0' for i in range(1, len(ims) + 1))
        out = [f'* BO_{self.name} -- ' + '; '.join(f'{y} = {text(f)}' for y, f in self.outs) + f'. {self.tgates()} t-gates. {self.note}',
               f'* ports: inputs at node k-1 (p), the same at node k+1 (q, the twins), outputs at node k; CT CC node k\'s clocks (T, C)',
               f'.SUBCKT BO_{self.name} {ports} CT CC nsub psub mw=1 rst=0' + (f' {par}' if par else '')]
        if ims:
            ic = ' '.join(f'V({m}T)={{gg+(vv-gg)*s{i}}} V({m}C)={{vv-(vv-gg)*s{i}}}' for i, m in enumerate(ims, 1))
            fets = []
            for i, m in enumerate(ims, 1):
                fets += [f'.if (s{i} > 0.5)', rst_fet(f'{m}T', True), rst_fet(f'{m}C', False), '.else',
                         rst_fet(f'{m}T', False), rst_fet(f'{m}C', True), '.endif']
            out.append(rst_guard('.ic ' + ic, fets))
        k = 0
        for base, g, sw, ms in self.nets:
            out.append(f'* {base} <- {text(g)}')
            for r, clk in (('T', 'CT'), ('C', 'CC')):
                for d, lit, s in sw:
                    gate = ('n' if lit[2] else '') + lit[1]
                    dd, ss = (f'{d}{r}', 'CT' if s == 'CLK' and r == 'T' else 'CC' if s == 'CLK' else f'{s}{r}')
                    for tap in ('p', 'q'):
                        k += 1
                        out.append(f'XP{k} {dd} {gate}{tap}T {gate}{tap}C {ss} nsub psub PASS mw={{mw}}'
                                   + ('   $ twin' if tap == 'q' else ''))
        out.append(f'.ENDS BO_{self.name}')
        return '\n'.join(out)


class SteerBolt:
    """A steered bolt-on (Claude, 2026-11-25, for Erik's comparison with IP_TOF): t XOR g(controls) in place, by steering. The new target
    y at node k takes its charge from the old target's own node at k (same clock), straight (y <- t, -y <- -t) when g is false and
    crossed (y <- -t, -y <- t) when g is true: networks for -g and g from the source node to the output node, every switch gated by a
    control's copy at k-1 and twinned at k+1. No clock port. The old target ends at node k and drains through y, which its reader
    returns to rest. With g = c it is Frank's CNOT steering; a wide g gives a Toffoli in one column."""
    steer = True

    def __init__(self, name, g, note=''):
        self.name, self.g, self.note = name, g, note
        self.src = 't'
        self.srcs = ['t']
        self.ctl = []
        for x in lines_of(g):
            if x not in self.ctl:
                self.ctl.append(x)
        self.ins = self.ctl + ['t']
        self.outs = [('y', O(A(L('t'), dual(g)), A(N('t'), g)))]
        self.nets = []              # (output node, source node, function, switches, internal nodes)
        for out, src, f in (('y', 't', dual(g)), ('y', 'nt', g), ('ny', 'nt', dual(g)), ('ny', 't', g)):
            cnt = [0]
            base = f'{out}_{src}'

            def mid():
                cnt[0] += 1
                return f'{base}_m{cnt[0]}'
            sw = network(f, src, out, mid)
            self.nets.append((out, src, f, sw, [f'{base}_m{i}' for i in range(1, cnt[0] + 1)]))

    def internal(self):
        return [m for *_, ms in self.nets for m in ms]

    def charged(self, v):
        """{internal node: 0/1} on the T rails: charged iff joined, through conducting switches, to an active end (t, -t or y, -y)."""
        y = int(ev(self.outs[0][1], v))
        active = {'t': v['t'] == 1, 'nt': v['t'] == 0, 'y': y == 1, 'ny': y == 0}
        out = {}
        for o, src, f, sw, ms in self.nets:
            par = {}

            def find(a):
                while par.get(a, a) != a:
                    a = par[a]
                return a
            for d, lit, sr in sw:
                if ev(lit, v):
                    par[find(d)] = find(sr)
            for m in ms:
                out[m] = int(any(find(m) == find(e) for e in (o, src) if active[e]))
        return out

    def tgates(self):
        return 2 * 2 * sum(len(sw) for *_, sw, _ in self.nets)

    def head(self):
        return f'y = t XOR {text(self.g)}, steered from t at the same node'

    def subckt(self):
        ports = ' '.join(sig4(f'{x}p') for x in self.ctl) + ' ' + ' '.join(sig4(f'{x}q') for x in self.ctl) + ' ' \
            + ' '.join(sig4(s) for s in self.srcs) + ' ' + sig4('y')
        ims = self.internal()
        par = ' '.join(f's{i}=0' for i in range(1, len(ims) + 1))
        out = [f'* SB_{self.name} -- {self.head()}. {self.tgates()} t-gates. {self.note}',
               f'* ports: controls at node k-1 (p) and k+1 (q, the twins), the source{"s" if len(self.srcs) > 1 else ""} '
               f'{", ".join(self.srcs)} and the new line y, all at node k; no clock',
               f'.SUBCKT SB_{self.name} {ports} nsub psub mw=1 rst=0' + (f' {par}' if par else '')]
        if ims:
            ic = ' '.join(f'V({m}T)={{gg+(vv-gg)*s{i}}} V({m}C)={{vv-(vv-gg)*s{i}}}' for i, m in enumerate(ims, 1))
            fets = []
            for i, m in enumerate(ims, 1):
                fets += [f'.if (s{i} > 0.5)', rst_fet(f'{m}T', True), rst_fet(f'{m}C', False), '.else',
                         rst_fet(f'{m}T', False), rst_fet(f'{m}C', True), '.endif']
            out.append(rst_guard('.ic ' + ic, fets))
        k = 0
        for o, src, f, sw, ms in self.nets:
            out.append(f'* {o} <- {src} through {text(f)}')
            for r in ('T', 'C'):
                for d, lit, sr in sw:
                    gate = ('n' if lit[2] else '') + lit[1]
                    for tap in ('p', 'q'):
                        k += 1
                        out.append(f'XP{k} {d}{r} {gate}{tap}T {gate}{tap}C {sr}{r} nsub psub PASS mw={{mw}}' + ('   $ twin' if tap == 'q' else ''))
        out.append(f'.ENDS SB_{self.name}')
        return '\n'.join(out)


class MuxSteer(SteerBolt):
    """A steered bolt-on with two sources (batch 2, for Fredkin): y = g ? s1 : s0, the new line y at node k taking its charge from s0
    (when g is false) or s1 (when g is true), both at node k, same clock; -y from -s0 or -s1 the same way. Two of them on the same
    sources, crossed (y1 = mux(g; s0, s1), y2 = mux(g; s1, s0)), are a controlled swap: each source then drains through exactly one
    output, so both sources can end at node k."""
    def __init__(self, name, g, note=''):
        self.name, self.g, self.note = name, g, note
        self.srcs = ['s0', 's1']
        self.src = None
        self.ctl = []
        for x in lines_of(g):
            if x not in self.ctl:
                self.ctl.append(x)
        self.ins = self.ctl + self.srcs
        self.outs = [('y', O(A(L('s0'), dual(g)), A(L('s1'), g)))]
        self.nets = []
        for out, src, f in (('y', 's0', dual(g)), ('y', 's1', g), ('ny', 'ns0', dual(g)), ('ny', 'ns1', g)):
            cnt = [0]
            base = f'{out}_{src}'

            def mid():
                cnt[0] += 1
                return f'{base}_m{cnt[0]}'
            sw = network(f, src, out, mid)
            self.nets.append((out, src, f, sw, [f'{base}_m{i}' for i in range(1, cnt[0] + 1)]))

    def head(self):
        return f'y = {text(self.g)} ? s1 : s0, steered from s0 or s1 at the same node'

    def charged(self, v):
        y = int(ev(self.outs[0][1], v))
        active = {'s0': v['s0'] == 1, 'ns0': v['s0'] == 0, 's1': v['s1'] == 1, 'ns1': v['s1'] == 0, 'y': y == 1, 'ny': y == 0}
        out = {}
        for o, src, f, sw, ms in self.nets:
            par = {}

            def find(a):
                while par.get(a, a) != a:
                    a = par[a]
                return a
            for d, lit, sr in sw:
                if ev(lit, v):
                    par[find(d)] = find(sr)
            for m in ms:
                out[m] = int(any(find(m) == find(e) for e in (o, src) if active[e]))
        return out


# ------------------------------------------------------------------------------------------------------------------ IP units

def ic_param_fets(wire, par, high_rail=True):
    """reset transistors for a wire whose starting level follows the 0/1 parameter par: par=1 puts a T wire high (a C wire low)"""
    hi = rst_fet(wire, high_rail)
    lo = rst_fet(wire, not high_rail)
    return [f'.if ({par} > 0.5)', hi, '.else', lo, '.endif']


class IPUnit:
    """A unit of bolt-on IP (Erik, 2026-11-25): bolt-ons in several columns with the lines they own, bolted onto the register.
    Nodes are relative: owned lines enter at node 0 and leave at node W; the register's lines it reads (taps) are carried by the
    register, which the unit taps at every node its bolt-ons read (so several units can share them).
    spans: {owned line: (first, last)}; bolts: [(node k, Bolt, {input: line}, {output: line})]."""
    def __init__(self, name, taps, spans, entry, exit_, bolts, note=''):
        self.name, self.taps, self.spans, self.entry, self.exit, self.bolts, self.note = name, taps, spans, entry, exit_, bolts, note
        self.W = max(e for _, e in spans.values())
        self.tapnodes = {x: sorted({n for k, b, ins, outs in bolts for bx, lx in ins.items() if lx == x
                                    and not (getattr(b, 'steer', False) and bx in b.srcs) for n in (k - 1, k + 1)}) for x in taps}
        self.columns = sorted({k for k, *_ in bolts})
        for k, b, ins, outs in bolts:                  # owned inputs carried k-1..k+1 (a steered source: to k); outputs born or ending at k
            for bx, x in ins.items():
                if x in spans:
                    if getattr(b, 'steer', False) and bx in b.srcs:
                        assert spans[x][0] <= k - 1 and spans[x][1] == k, (name, x)
                    else:
                        assert spans[x][0] <= k - 1 and spans[x][1] >= k + 1, (name, x)
            for y in outs.values():
                assert spans[y][0] == k or spans[y][1] == k, (name, y)

    def internal_nodes(self):
        return [(x, j) for x, (s, e) in self.spans.items() for j in range(s, e + 1) if 0 < j < self.W]

    def tgates(self):
        net = sum(b.tgates() for _, b, _, _ in self.bolts)
        buf = 8 * sum(min(e, self.W) - s for s, e in self.spans.values())
        return net, buf

    def subckt(self):
        ports = ' '.join(sig4(f'{x}{n}') for x in self.taps for n in self.tapnodes[x]) + ' ' \
            + ' '.join(sig4(f'{x}0') for x in self.entry) + ' ' + ' '.join(sig4(f'{x}{self.W}') for x in self.exit)
        hs = [f'h_{p}{x}{j}T' for x, j in self.internal_nodes() for p in ('', 'n')]
        bs = [f'b{i}s{n}' for i, (k, b, _, _) in enumerate(self.bolts) for n in range(1, len(b.internal()) + 1)]
        net, buf = self.tgates()
        out = [f'* IP_{self.name} -- {self.note}',
               f'* Bolt-ons in columns {", ".join(str(k) for k in self.columns)} (relative); owned lines '
               + ', '.join(f'{x} nodes {s}-{e}' for x, (s, e) in self.spans.items()) + '; taps '
               + ', '.join(f'{x} at nodes {",".join(map(str, self.tapnodes[x]))}' for x in self.taps)
               + f'. {net} network t-gates + {buf} in its lines\' buffers.',
               f'.SUBCKT IP_{self.name} {ports} L0 L1 L2 L3 nsub psub mw=1 rst=0 ' + ' '.join(f'{h}=0' for h in hs + bs)]
        ics, fets = [], []
        for x, j in self.internal_nodes():
            for p in ('', 'n'):
                h = f'h_{p}{x}{j}T'
                ics.append(f'V({p}{x}{j}T)={{gg+(vv-gg)*{h}}} V({p}{x}{j}C)={{vv-(vv-gg)*{h}}}')
                fets += ic_param_fets(f'{p}{x}{j}T', h, True)
                fets += ic_param_fets(f'{p}{x}{j}C', h, False)
        out += rst_guard('.ic ' + ' '.join(ics), fets).split('\n')
        for x, (s, e) in self.spans.items():
            for j in range(s, min(e, self.W)):
                out.append(f'XB{j}{x} {sig4(f"{x}{j}")} {sig4(f"{x}{j + 1}")} {CLK[j % 4]} nsub psub L4_BUF')
            if e < self.W:
                for w in sig4(f'{x}{e}').split():
                    out.append(f'C{w} {w} nsub 4f')
        for i, (k, b, ins, outs) in enumerate(self.bolts):
            par = ' '.join(f's{n}={{b{i}s{n}}}' for n in range(1, len(b.internal()) + 1))
            if getattr(b, 'steer', False):
                pins = ' '.join(sig4(f'{ins[x]}{k - 1}') for x in b.ctl) + ' ' + ' '.join(sig4(f'{ins[x]}{k + 1}') for x in b.ctl) \
                    + ' ' + ' '.join(sig4(f'{ins[x]}{k}') for x in b.srcs) + ' ' + sig4(f'{outs["y"]}{k}')
                out.append(f'XSB{i} {pins} nsub psub SB_{b.name} rst={{rst}} {par}'.rstrip())
                continue
            pins = ' '.join(sig4(f'{ins[x]}{k - 1}') for x in b.ins) + ' ' + ' '.join(sig4(f'{ins[x]}{k + 1}') for x in b.ins) \
                + ' ' + ' '.join(sig4(f'{outs[y]}{k}') for y, _ in b.outs)
            out.append(f'XBO{i} {pins} L{k % 4} L{(k + 2) % 4} nsub psub BO_{b.name} rst={{rst}} {par}'.rstrip())
        out.append(f'.ENDS IP_{self.name}')
        return '\n'.join(out)


# ------------------------------------------------------------------------------------------------------------------ the column

class BCol:
    """A test column, nodes 0..4: lanes with spans, buffers (L4_BUF) along each span, bolt-ons at nodes 1..3.
    lanes: {lane: (start, end, ring name at node 4 or None)}; ring lanes start at 0 under their own names.
    bolts: [(node k, Bolt, {bolt input: lane}, {bolt output: lane})]; an output lane is born at k (start == k), ends at k
    (recovered: its value must equal the output's), or is a float (start == end == k)."""
    def __init__(self, name, ring_lanes, lanes, bolts, ips=()):
        self.name, self.lanes = name, list(ring_lanes)
        self.span = {x: (0, 4, x) for x in ring_lanes}
        self.span.update(lanes)
        self.bolts = list(bolts)
        self.ips = []                    # (entry node e, IPUnit, {unit line: lane}, indices of its bolts in self.bolts)
        self.skip_buf, self.skip_ic, self.skip_cap = set(), set(), set()
        for e, ip, lm in ips:            # expanded for the values and checks; emitted as one instance of IP_<name>
            idx = []
            for k, b, ins, outs in ip.bolts:
                idx.append(len(self.bolts))
                self.bolts.append((k + e, b, {bx: lm[lx] for bx, lx in ins.items()}, {by: lm[ly] for by, ly in outs.items()}))
            for x, (s, t) in ip.spans.items():
                self.skip_buf |= {(lm[x], j + e) for j in range(s, min(t, ip.W))}
                self.skip_ic |= {(lm[x], j + e) for j in range(s, t + 1) if 0 < j < ip.W}
                if t < ip.W:
                    self.skip_cap.add(lm[x])
            self.ips.append((e, ip, lm, idx))
        bolts = self.bolts
        for k, b, ins, outs in bolts:
            for bx, x in ins.items():
                s, e, _ = self.span[x]
                if getattr(b, 'steer', False) and bx in b.srcs:
                    assert s <= k - 1 and e == k, (name, b.name, x, 'steered source must end at k')
                else:
                    assert s <= k - 1 and e >= k + 1, (name, b.name, x, 'input not carried k-1..k+1')
            for y in outs.values():
                s, e, _ = self.span[y]
                assert s == k or e == k, (name, b.name, y)

    def net(self, x, j):
        s, e, r = self.span[x]
        return f'{r}{j}' if j == 4 else f'{x}{j}'

    def nodes(self, word):
        vals = [dict() for _ in range(5)]
        val = {}
        for x in self.lanes:
            val[x] = word[x]
        for j in range(5):
            for k, b, ins, outs in self.bolts:
                if k != j:
                    continue
                v = {bx: vals[k - 1][lx] for bx, lx in ins.items()}
                for bx, lx in ins.items():
                    assert self.span[lx][1] >= (k if getattr(b, 'steer', False) and bx in b.srcs else k + 1)
                for y, f in b.outs:
                    r = int(ev(f, v))
                    lane = outs[y]
                    if self.span[lane][0] == k:
                        val[lane] = r
                    else:
                        assert val[lane] == r, (self.name, b.name, lane, 'recovered value differs')
            for x, (s, e, r) in self.span.items():
                if s <= j <= e:
                    vals[j][r if j == 4 else x] = val[x]
        assert set(vals[4]) == set(self.lanes), (self.name, vals[4])
        return vals

    def subckt(self, word):
        vals = self.nodes(word)
        ports = ' '.join(sig4(f'{x}0') for x in self.lanes) + ' ' + ' '.join(sig4(f'{x}4') for x in self.lanes)
        out = [f'.SUBCKT {self.name} {ports} L0 L1 L2 L3 nsub psub']
        ics, fets = [], []
        for j in range(4):
            for x in sorted(vals[j]):
                if (x, j) in self.skip_ic:
                    continue
                v = vals[j][x] if j in (2, 3) else None
                t, c = ('{gg}', '{vv}') if v in (None, 0) else ('{vv}', '{gg}')
                nt, nc = ('{gg}', '{vv}') if v in (None, 1) else ('{vv}', '{gg}')
                ics.append(f'.ic V({x}{j}T)={t} V({x}{j}C)={c} V(n{x}{j}T)={nt} V(n{x}{j}C)={nc}')
                fets += [rst_fet(w, lv == '{vv}') for w, lv in ((f'{x}{j}T', t), (f'{x}{j}C', c), (f'n{x}{j}T', nt), (f'n{x}{j}C', nc))]
        out += rst_guard('\n'.join(ics), fets).split('\n')
        for x, (s, e, r) in self.span.items():
            for j in range(s, min(e, 4)):
                if (x, j) not in self.skip_buf:
                    out.append(f'XB{j}{x} {sig4(self.net(x, j))} {sig4(self.net(x, j + 1))} {CLK[j]} nsub psub L4_BUF')
            if e < 4 and x not in self.skip_cap:    # a line's last node: read by no PHAS2, so its wiring here
                for w in sig4(self.net(x, e)).split():
                    out.append(f'C{w} {w} nsub 4f')
        in_ip = {i for _, _, _, idx in self.ips for i in idx}
        for n, (e, ip, lm, idx) in enumerate(self.ips):
            pins = ' '.join(sig4(self.net(lm[x], e + t)) for x in ip.taps for t in ip.tapnodes[x]) + ' ' \
                + ' '.join(sig4(self.net(lm[x], e)) for x in ip.entry) + ' ' + ' '.join(sig4(self.net(lm[x], e + ip.W)) for x in ip.exit)
            par = []
            for x, j in ip.internal_nodes():
                b = e + j
                v = vals[b][lm[x]] if b in (2, 3) else None
                par += [f'h_{x}{j}T={int(v == 1)}', f'h_n{x}{j}T={int(v == 0)}']
            for i, (k, bo, ins, outs) in enumerate(ip.bolts):
                kk, bins = self.bolts[idx[i]][0], self.bolts[idx[i]][2]
                ch = bo.charged({bx: vals[kk - 1][lx] for bx, lx in bins.items()}) if kk in (2, 3) else {m: 0 for m in bo.internal()}
                par += [f'b{i}s{q}={ch[m]}' for q, m in enumerate(bo.internal(), 1)]
            out.append(f'XIP{n} {pins} {CLK[e % 4]} nsub psub IP_{ip.name} rst={{rst}} ' + ' '.join(par))
        for i, (k, b, ins, outs) in enumerate(self.bolts):
            if i in in_ip:
                continue
            pins = ' '.join(sig4(self.net(ins[x], k - 1)) for x in b.ins) + ' ' + ' '.join(sig4(self.net(ins[x], k + 1)) for x in b.ins) \
                + ' ' + ' '.join(sig4(self.net(outs[y], k)) for y, _ in b.outs)
            par = ''
            if b.internal():
                ch = b.charged({x: vals[k - 1][ins[x]] for x in b.ins}) if k in (2, 3) else {m: 0 for m in b.internal()}
                par = ' ' + ' '.join(f's{n}={ch[m]}' for n, m in enumerate(b.internal(), 1))
            out.append(f'XBO{k}{i} {pins} L{k % 4} L{(k + 2) % 4} nsub psub BO_{b.name} rst={{rst}}{par}')
        out.append(f'.ENDS {self.name}')
        return '\n'.join(out), vals


# ------------------------------------------------------------------------------------------------------------------ batch 1

NOT = Bolt('NOT', [('y', N('a'))], 'NOT as a bolt-on (in 4LAL it can also be wiring).')
AND2 = Bolt('AND2', [('y', A(L('a'), L('b')))])
XOR = Bolt('XOR', [('y', O(A(L('t'), N('c')), A(N('t'), L('c'))))], 'CNOT\'s target, t XOR c; its own inverse.')
def toffoli(name, inv):
    """t XOR P, P the product of the controls a, b (inverted where inv says): t.-P + -t.P, -P the OR of the complemented literals."""
    lits = [N(x) if i else L(x) for x, i in zip('ab', inv)]
    P = A(*lits)
    return Bolt(name, [('y', O(A(L('t'), dual(P)), A(N('t'), *lits)))], f'Toffoli target, t XOR {text(P)}.')


TOF = {name: toffoli(name, inv) for name, inv in (('TOF', (0, 0)), ('TOFNA', (1, 0)), ('TOFNANB', (1, 1)))}
BOLTS = [NOT, AND2, XOR] + list(TOF.values())

# IP units (Erik, 2026-11-25): an in-place update as two adjacent bolt-ons. The first makes the new target u at node 1 (taps at 0 and 2);
# the second, the same function read the other way, decomputes the old target t at its last node, node 2 (taps at 1 and 3): its output
# merges into t2, a fanin of an identical value, which returns t's energy. u leaves at node 3.
IP_CNOT = IPUnit('CNOT', ['c'], {'t': (0, 2), 'u': (1, 3)}, ['t'], ['u'],
                 [(1, XOR, {'t': 't', 'c': 'c'}, {'y': 'u'}), (2, XOR, {'t': 'u', 'c': 'c'}, {'y': 't'})],
                 'CNOT, t -> t XOR c, as two XOR bolt-ons: u made at node 1, t decomputed at its last node, 2.')
IP_TOF = {n: IPUnit(n, ['a', 'b'], {'t': (0, 2), 'u': (1, 3)}, ['t'], ['u'],
                    [(1, b, {'a': 'a', 'b': 'b', 't': 't'}, {'y': 'u'}), (2, b, {'a': 'a', 'b': 'b', 't': 'u'}, {'y': 't'})],
                    f'Toffoli, {b.note[16:-1]}, as two bolt-ons: u made at node 1, t decomputed at its last node, 2.')
          for n, b in TOF.items()}
IPS = [IP_CNOT] + list(IP_TOF.values())

# steered units (one column): the new target at node 1 from the old target's node 1; the old target ends there
SCNOT = SteerBolt('CNOT', L('c'), 'CNOT by steering (as Frank\'s L4_CNOT, from the target\'s side).')
STOF = {n: SteerBolt(n, A(*[(N if i else L)(x) for x, i in zip('ab', inv)]), f'Toffoli by steering, t XOR {text(A(*[(N if i else L)(x) for x, i in zip("ab", inv)]))}.')
        for n, inv in (('TOF', (0, 0)), ('TOFNA', (1, 0)), ('TOFNANB', (1, 1)))}
SBOLTS = [SCNOT] + list(STOF.values())
IP_SCNOT = IPUnit('SCNOT', ['c'], {'t': (0, 1), 'u': (1, 2)}, ['t'], ['u'], [(1, SCNOT, {'c': 'c', 't': 't'}, {'y': 'u'})],
                  'CNOT by a steered bolt-on: u at node 1 from t at node 1, straight or crossed by c; t ends at node 1.')
IP_STOF = {n: IPUnit('S' + n, ['a', 'b'], {'t': (0, 1), 'u': (1, 2)}, ['t'], ['u'], [(1, b, {'a': 'a', 'b': 'b', 't': 't'}, {'y': 'u'})],
                     f'{b.note[:-1]}: u at node 1 from t at node 1; t ends at node 1.') for n, b in STOF.items()}
IPS += [IP_SCNOT] + list(IP_STOF.values())

# ---------------------------------------------------------------------------------------------- batch 2 (Erik's list, 2026-11-25)
# AND3-4 and OR2-4 (clock bolt-ons, uniform form); Peres (clock: two IP pairs; steered: one Toffoli and one CNOT steer); Fredkin
# (steered: two crossed two-source steers); Cuccaro's MAJ (steered and clock).
AND3 = Bolt('AND3', [('y', A(L('a'), L('b'), L('c')))])
AND4 = Bolt('AND4', [('y', A(L('a'), L('b'), L('c'), L('d')))])
OR2 = Bolt('OR2', [('y', O(L('a'), L('b')))])
OR3 = Bolt('OR3', [('y', O(L('a'), L('b'), L('c')))])
OR4 = Bolt('OR4', [('y', O(L('a'), L('b'), L('c'), L('d')))])
TOFNB = toffoli('TOFNB', (0, 1))           # Peres's inverse: c = c' XOR a.-b'
BOLTS += [AND3, AND4, OR2, OR3, OR4, TOFNB]
MUXS = MuxSteer('MUX', L('c'), 'Fredkin\'s half: one output of a controlled swap.')
SBOLTS += [MUXS]

# Peres (b ^= a; c ^= a.b), clock form: new b' and c' at node 1 from the old b, c (taps 0, 2); old b and c decomputed at their last
# node, 2, from b', c' (taps 1, 3): b = b' XOR a, c = c' XOR a.-b'.
IP_PERES = IPUnit('PERES', ['a'], {'b': (0, 2), 'bu': (1, 3), 'c': (0, 2), 'cu': (1, 3)}, ['b', 'c'], ['bu', 'cu'],
                  [(1, XOR, {'t': 'b', 'c': 'a'}, {'y': 'bu'}), (1, TOF['TOF'], {'a': 'a', 'b': 'b', 't': 'c'}, {'y': 'cu'}),
                   (2, XOR, {'t': 'bu', 'c': 'a'}, {'y': 'b'}), (2, TOFNB, {'a': 'a', 'b': 'bu', 't': 'cu'}, {'y': 'c'})],
                  'Peres, b ^= a; c ^= a.b, clock form: b\' and c\' made at node 1, b and c decomputed at node 2 (c = c\' XOR a.-b\').')
# Peres, steered: c' = c XOR a.b steered at node 1 (a, b at 0 and 2; c ends at 1); b' = b XOR a steered at node 2 (a at 1 and 3; b ends at 2)
IP_SPERES = IPUnit('SPERES', ['a'], {'b': (0, 2), 'bu': (2, 3), 'c': (0, 1), 'cu': (1, 3)}, ['b', 'c'], ['bu', 'cu'],
                   [(1, STOF['TOF'], {'a': 'a', 'b': 'b', 't': 'c'}, {'y': 'cu'}), (2, SCNOT, {'c': 'a', 't': 'b'}, {'y': 'bu'})],
                   'Peres by steering: c\' = c XOR a.b at node 1, then b\' = b XOR a at node 2.')
# Fredkin, steered: x' = c ? z : x and z' = c ? x : z, both at node 1 from x and z at node 1 (c at 0 and 2); x and z end at node 1
IP_SFRED = IPUnit('SFRED', ['c'], {'x': (0, 1), 'z': (0, 1), 'xu': (1, 2), 'zu': (1, 2)}, ['x', 'z'], ['xu', 'zu'],
                  [(1, MUXS, {'c': 'c', 's0': 'x', 's1': 'z'}, {'y': 'xu'}), (1, MUXS, {'c': 'c', 's0': 'z', 's1': 'x'}, {'y': 'zu'})],
                  'Fredkin by steering: x and z swapped at node 1 when c, each draining through the one output it feeds.')
# Cuccaro's MAJ (a ^= c; b ^= c; c ^= a.b), steered: a' and b' at node 1 (c at 0 and 2), c' at node 2 (a', b' at 1 and 3)
IP_SMAJ = IPUnit('SMAJ', [], {'a': (0, 1), 'au': (1, 3), 'b': (0, 1), 'bu': (1, 3), 'c': (0, 2), 'cu': (2, 3)},
                 ['a', 'b', 'c'], ['au', 'bu', 'cu'],
                 [(1, SCNOT, {'c': 'c', 't': 'a'}, {'y': 'au'}), (1, SCNOT, {'c': 'c', 't': 'b'}, {'y': 'bu'}),
                  (2, STOF['TOF'], {'a': 'au', 'b': 'bu', 't': 'c'}, {'y': 'cu'})],
                 'Cuccaro MAJ by steering: a ^= c, b ^= c at node 1; c ^= a.b at node 2 (c ends MAJ(a, b, c)).')
# Cuccaro's MAJ, clock form: a', b' at node 1; a, b decomputed and c' made at node 2; c decomputed at node 3
IP_MAJ = IPUnit('MAJ', [], {'a': (0, 2), 'au': (1, 4), 'b': (0, 2), 'bu': (1, 4), 'c': (0, 3), 'cu': (2, 4)},
                ['a', 'b', 'c'], ['au', 'bu', 'cu'],
                [(1, XOR, {'t': 'a', 'c': 'c'}, {'y': 'au'}), (1, XOR, {'t': 'b', 'c': 'c'}, {'y': 'bu'}),
                 (2, XOR, {'t': 'au', 'c': 'c'}, {'y': 'a'}), (2, XOR, {'t': 'bu', 'c': 'c'}, {'y': 'b'}),
                 (2, TOF['TOF'], {'a': 'au', 'b': 'bu', 't': 'c'}, {'y': 'cu'}),
                 (3, TOF['TOF'], {'a': 'au', 'b': 'bu', 't': 'cu'}, {'y': 'c'})],
                'Cuccaro MAJ, clock form: a\', b\' at node 1; a, b decomputed and c\' made at node 2; c decomputed at node 3.')
IPS += [IP_PERES, IP_SPERES, IP_SFRED, IP_SMAJ, IP_MAJ]

LIB = '''
* 4Lb.cir -- Bolt-ons for the 4LAL register, batch 1. Generated by lib/gen_bolton.py.
* A bolt-on at node k: networks from node k's clock (CT for the T wires, CC for the C wires), f to y and its series-parallel dual to -y;
* every switch gated by an input's copy at node k-1 (p) and twinned, in parallel, by the same input's copy at node k+1 (q). The register
* carries each input through k+1, so the twin's control is there by construction. Outputs are new variables at node k.
* rst=1: reset transistors in place of the internal nodes' .ic (s1, s2, ...: 1 if charged at t = 0).
'''

SCRAMBLES = {         # column B: Frank cells from 4L.cir, chosen so that column A's inputs take every word
    2: [{1: [('L4_CNOT', ['a', 'b'], ['a', 'b'], [])], 3: [('L4_NOT', ['a'], ['a'], [])]},
        {0: [('L4_CNOT', ['b', 'a'], ['b', 'a'], [])], 2: [('L4_NOT', ['b'], ['b'], [])]},
        {0: [('L4_NOT', ['b'], ['b'], [])], 1: [('L4_CNOT', ['b', 'a'], ['b', 'a'], [])], 3: [('L4_NOT', ['a'], ['a'], [])]}],
}


def scramble_cols(lanes):
    """Candidate scramble columns over these lanes: CNOT chains and NOTs."""
    n = len(lanes)
    out = []
    if n == 2:
        for sc in SCRAMBLES[2]:
            m = {'a': lanes[0], 'b': lanes[1]}
            out.append({k: [(c, [m[p] for p in i], [m[p] for p in o], e) for c, i, o, e in v] for k, v in sc.items()})
    pairs = [(lanes[i], lanes[(i + 1) % n]) for i in range(n)]
    for rot in range(n):
        sc = {}
        for j, (c, t) in enumerate(pairs[rot:] + pairs[:rot]):
            sc.setdefault(j % 4, [])
            if any(c in cl[1] or t in cl[1] for cl in sc[j % 4]):
                continue
            sc[j % 4].append(('L4_CNOT', [c, t], [c, t], []))
        sc.setdefault(3, [])
        if not any(lanes[0] in cl[1] for cl in sc[3]):
            sc[3].append(('L4_NOT', [lanes[0]], [lanes[0]], []))
        out.append(sc)
    return out


def ring(colA, groups, ncyc=20):
    for sc in scramble_cols(colA.lanes):
        colB = Col('UTCOLB', colA.lanes, sc)
        cols = {colA.name: colA, 'UTCOLB': colB}
        order = [[(colA.name, x), ('UTCOLB', x)] for x in colA.lanes]
        try:
            init = cover_best(order, cols, groups, ncyc, tries=400)
        except AssertionError:
            continue
        # does every group see every word?
        state, seen = dict(init), [set() for _ in groups]
        for cyc in range(-1, ncyc):
            outs = {}
            for cname, col in cols.items():
                vals = col.nodes({x: state[(cname, x)] for x in col.lanes})
                for k in range(5):
                    for x, v in vals[k].items():
                        outs[(cname, x, k)] = v
            if cyc >= 0:
                for s, g in zip(seen, groups):
                    s.add(tuple(outs[i] for i in g))
            state = {e: outs[(*p, 4)] for e, p in gen4l.prev_map(order).items()}
        if all(len(s) == 2 ** len(g) for s, g in zip(seen, groups)):
            return ('r', order, cols, init)
    raise SystemExit(f'{colA.name}: no scramble covers every word')


def make(name, m, title, what, colA, checks, plot, periods=10):
    groups = [c['ins'] for c in checks]
    r = ring(colA, groups, ncyc=2 * periods)
    for c in checks:
        c['ring'] = r
    bench(name, m, title, f'Generated by lib/gen_bolton.py. {what} '
          'Column B (Frank cells from 4L.cir) scrambles the ring so that every check sees every input word.', [r], checks, plot, periods=periods)
    p = os.path.join(HERE, name + '.cir')
    s = open(p, newline='').read()
    s = s.replace('.inc 4L.cir\r\n', '.inc 4L.cir\r\n.inc 4Lb.cir\r\n', 1)
    s = s.replace("* Generated by lib/gen4l.py (Claude, 2026-11-18, at Erik's request): edit that, not this.",
                  '* Generated by lib/gen_bolton.py with gen4l.bench: edit that, not this.')
    open(p, 'w', newline='').write(s)


def generate():
    write_here('4Lb.cir', LIB + '\n' + '\n\n'.join(b.subckt() for b in BOLTS + SBOLTS) + '\n\n' + '\n\n'.join(ip.subckt() for ip in IPS))
    A_ = 'UTCOLA'
    # NOT and AND2: y = -a floats at node 2; z = a.b floats at node 2; w = a.b born at node 2, carried to node 3, recovered there
    col = BCol(A_, ['a', 'b'], {'y': (2, 2, None), 'z': (2, 2, None), 'w': (2, 3, None)},
               [(2, NOT, {'a': 'a'}, {'y': 'y'}), (2, AND2, {'a': 'a', 'b': 'b'}, {'y': 'z'}),
                (2, AND2, {'a': 'a', 'b': 'b'}, {'y': 'w'}), (3, AND2, {'a': 'a', 'b': 'b'}, {'y': 'w'})])
    make('UT_B4_ANDNOT', 1355, 'bolt-ons NOT and AND2',
         'Bolt-ons NOT and AND2 on a two-line register: at node 2, y = -a and z = a.b float (nascent, observed, never read); '
         'w = a.b is born at node 2, carried by the register to node 3, and recovered there by a second AND2 (taps at nodes 2 and 4).',
         col, [dict(label='NOT', ins=[(A_, 'a', 1)], outs=[(A_, 'y', 2)], want=['i0 eq 0']),
               dict(label='AND2', ins=[(A_, 'a', 1), (A_, 'b', 1)], outs=[(A_, 'z', 2), (A_, 'w', 2), (A_, 'w', 3)],
                    want=['i0 & i1', 'i0 & i1', 'i0 & i1'])],
         [(A_, 'a', 1), (A_, 'b', 1), (A_, 'y', 2), (A_, 'z', 2), (A_, 'w', 3)])
    # CNOT: t' = t XOR c born at node 2 (taps 1, 3); the old t ends at node 3, recovered by t = t' XOR c (taps 2, 4)
    col = BCol(A_, ['c', 't'], {'t': (0, 3, None), 'u': (2, 4, 't')}, [], ips=[(1, IP_CNOT, {'c': 'c', 't': 't', 'u': 'u'})])
    make('UT_B4_CNOT', 1365, 'IP unit CNOT',
         'The IP unit IP_CNOT (4Lb.cir) from node 1 to node 4: two XOR bolt-ons; the new target u = t XOR c is made at node 2 (taps at nodes '
         '1 and 3), and the old target t is decomputed at its last node, 3, by the same bolt-on read the other way, t = u XOR c (taps at '
         'nodes 2 and 4), which merges into t3 and returns its energy. The register carries c; u leaves the column as t.',
         col, [dict(label='CNOT', ins=[(A_, 'c', 1), (A_, 't', 1)], outs=[(A_, 'u', 2), (A_, 'c', 4), (A_, 't', 4)],
                    want=['i0 ne i1', 'i0', 'i0 ne i1'])],
         [(A_, 'c', 1), (A_, 't', 1), (A_, 'u', 2), (A_, 't', 3), (A_, 't', 4)])
    # Toffoli and its inverted-control variants, three targets on the same two controls
    lanes = {}
    ips = []
    checks = []
    for tname, bname, want in (('t', 'TOF', 'i2 ne (i0 & i1)'), ('s', 'TOFNA', 'i2 ne ((i0 eq 0) & i1)'),
                               ('r', 'TOFNANB', 'i2 ne ((i0 eq 0) & (i1 eq 0))')):
        lanes[tname] = (0, 3, None)
        lanes[tname + 'u'] = (2, 4, tname)
        ips.append((1, IP_TOF[bname], {'a': 'a', 'b': 'b', 't': tname, 'u': tname + 'u'}))
        checks.append(dict(label=bname, ins=[(A_, 'a', 1), (A_, 'b', 1), (A_, tname, 1)], outs=[(A_, tname + 'u', 2), (A_, tname, 4)],
                           want=[want, want]))
    col = BCol(A_, ['a', 'b', 't', 's', 'r'], lanes, [], ips=ips)
    make('UT_B4_TOF', 1375, 'IP unit Toffoli (three ways)',
         'Three Toffoli IP units (4Lb.cir) from node 1 to node 4 on the shared controls a, b, which the register carries and the units '
         'tap: IP_TOF t ^= a.b, IP_TOFNA s ^= -a.b, IP_TOFNANB r ^= -a.-b. In each, the new target is made at node 2 and the old one '
         'decomputed at its last node, 3, by the same bolt-on (Toffoli is its own inverse).',
         col, checks, [(A_, 'a', 1), (A_, 'b', 1), (A_, 't', 1), (A_, 'tu', 2), (A_, 'su', 2), (A_, 'ru', 2)])
    # the steered units, in the same benches' layouts, for the comparison with IP_CNOT and IP_TOF
    col = BCol(A_, ['c', 't'], {'t': (0, 2, None), 'u': (2, 4, 't')}, [], ips=[(1, IP_SCNOT, {'c': 'c', 't': 't', 'u': 'u'})])
    make('UT_B4_SCNOT', 1385, 'steered CNOT',
         'The IP unit IP_SCNOT (4Lb.cir) from node 1 to node 3: the new target u at node 2 takes its charge from the old target t at node 2, '
         'straight when c = 0 and crossed when c = 1 (switches gated by c at node 1, twins at node 3); t ends at node 2 and drains through u.',
         col, [dict(label='SCNOT', ins=[(A_, 'c', 1), (A_, 't', 1)], outs=[(A_, 'u', 2), (A_, 'c', 4), (A_, 't', 4)],
                    want=['i0 ne i1', 'i0', 'i0 ne i1'])],
         [(A_, 'c', 1), (A_, 't', 1), (A_, 'u', 2), (A_, 't', 2), (A_, 't', 4)])
    lanes, ips, checks = {}, [], []
    for tname, bname, want in (('t', 'TOF', 'i2 ne (i0 & i1)'), ('s', 'TOFNA', 'i2 ne ((i0 eq 0) & i1)'),
                               ('r', 'TOFNANB', 'i2 ne ((i0 eq 0) & (i1 eq 0))')):
        lanes[tname] = (0, 2, None)
        lanes[tname + 'u'] = (2, 4, tname)
        ips.append((1, IP_STOF[bname], {'a': 'a', 'b': 'b', 't': tname, 'u': tname + 'u'}))
        checks.append(dict(label='S' + bname, ins=[(A_, 'a', 1), (A_, 'b', 1), (A_, tname, 1)], outs=[(A_, tname + 'u', 2), (A_, tname, 4)],
                           want=[want, want]))
    col = BCol(A_, ['a', 'b', 't', 's', 'r'], lanes, [], ips=ips)
    make('UT_B4_STOF', 1395, 'steered Toffoli (three ways)',
         'Three steered Toffoli units (4Lb.cir) from node 1 to node 3 on the shared controls a, b: the new target at node 2 takes its charge '
         'from the old target at node 2, straight when the product is 0 and crossed when it is 1 (the product\'s switches gated at node 1, '
         'twins at node 3); the old target ends at node 2 and drains through the new.',
         col, checks, [(A_, 'a', 1), (A_, 'b', 1), (A_, 't', 1), (A_, 'tu', 2), (A_, 'su', 2), (A_, 'ru', 2)])
    generate2(A_)
    for b in BOLTS + SBOLTS:
        print(f"{'SB' if getattr(b, 'steer', False) else 'BO'}_" + f'{b.name:8s} {b.tgates():4d} t-gates, series depth {max(depth(n[-3]) for n in b.nets)}; '
              + '; '.join(f'{y} = {text(f)}' for y, f in b.outs))
    for ip in IPS:
        net, buf = ip.tgates()
        print(f'IP_{ip.name:8s} columns {ip.columns} (relative), nodes 0-{ip.W}; {net} network t-gates + {buf} in its lines\' buffers; '
              f'taps ' + ', '.join(f'{x}@{ip.tapnodes[x]}' for x in ip.taps))
    print('wrote 4Lb.cir, ' + ', '.join(b[:-4] for b in BENCHES))


MAJW = '(i0 & i1) | (i0 & i2) | (i1 & i2)'


def generate2(A_):
    """batch 2 benches"""
    # AND3, AND4, OR2, OR3, OR4 float at node 2; w = a.b.c.d and v = a+b+c+d born at node 2, carried to 3, recovered there
    fl = [('p', AND3, 'abc', 'i0 & i1 & i2'), ('q', AND4, 'abcd', 'i0 & i1 & i2 & i3'), ('r', OR2, 'ab', 'i0 | i1'),
          ('s', OR3, 'abc', 'i0 | i1 | i2'), ('u', OR4, 'abcd', 'i0 | i1 | i2 | i3')]
    lanes = {y: (2, 2, None) for y, *_ in fl}
    lanes.update({'w': (2, 3, None), 'v': (2, 3, None)})
    bolts = [(2, b, {x: x for x in ins}, {'y': y}) for y, b, ins, _ in fl]
    bolts += [(k, AND4, {x: x for x in 'abcd'}, {'y': 'w'}) for k in (2, 3)] + [(k, OR4, {x: x for x in 'abcd'}, {'y': 'v'}) for k in (2, 3)]
    col = BCol(A_, ['a', 'b', 'c', 'd'], lanes, bolts)
    checks = [dict(label=b.name, ins=[(A_, x, 1) for x in ins], outs=[(A_, y, 2)], want=[w]) for y, b, ins, w in fl]
    checks += [dict(label='AND4R', ins=[(A_, x, 1) for x in 'abcd'], outs=[(A_, 'w', 2), (A_, 'w', 3)], want=['i0 & i1 & i2 & i3'] * 2),
               dict(label='OR4R', ins=[(A_, x, 1) for x in 'abcd'], outs=[(A_, 'v', 2), (A_, 'v', 3)], want=['i0 | i1 | i2 | i3'] * 2)]
    make('UT_B4_ANDOR', 1635, 'bolt-ons AND3, AND4, OR2, OR3, OR4',
         'Clock bolt-ons on a four-line register: at node 2, p = a.b.c, q = a.b.c.d, r = a+b, s = a+b+c, u = a+b+c+d float; '
         'w = a.b.c.d and v = a+b+c+d are born at node 2, carried to node 3, and recovered there by a second AND4 / OR4.',
         col, checks, [(A_, 'a', 1), (A_, 'b', 1), (A_, 'c', 1), (A_, 'd', 1), (A_, 'p', 2), (A_, 'q', 2), (A_, 'u', 2), (A_, 'w', 3)], periods=20)
    # Peres, clock form (entry node 1: b', c' at node 2, b and c decomputed at node 3)
    abc = [(A_, 'a', 1), (A_, 'b', 1), (A_, 'c', 1)]
    col = BCol(A_, ['a', 'b', 'c'], {'b': (0, 3, None), 'bu': (2, 4, 'b'), 'c': (0, 3, None), 'cu': (2, 4, 'c')}, [],
               ips=[(1, IP_PERES, {'a': 'a', 'b': 'b', 'c': 'c', 'bu': 'bu', 'cu': 'cu'})])
    make('UT_B4_PERES', 1645, 'IP unit Peres (clock form)',
         'The IP unit IP_PERES (4Lb.cir) from node 1 to node 4: b\' = b XOR a and c\' = c XOR a.b made at node 2 by an XOR and a Toffoli '
         'bolt-on; the old b and c decomputed at their last node, 3, by b = b\' XOR a and c = c\' XOR a.-b\'.',
         col, [dict(label='PERES', ins=abc, outs=[(A_, 'bu', 2), (A_, 'cu', 2), (A_, 'a', 4), (A_, 'b', 4), (A_, 'c', 4)],
                    want=['i0 ne i1', 'i2 ne (i0 & i1)', 'i0', 'i0 ne i1', 'i2 ne (i0 & i1)'])],
         abc + [(A_, 'bu', 2), (A_, 'cu', 2), (A_, 'b', 4), (A_, 'c', 4)])
    # Peres, steered (c' at node 2 from c, b' at node 3 from b)
    col = BCol(A_, ['a', 'b', 'c'], {'b': (0, 3, None), 'bu': (3, 4, 'b'), 'c': (0, 2, None), 'cu': (2, 4, 'c')}, [],
               ips=[(1, IP_SPERES, {'a': 'a', 'b': 'b', 'c': 'c', 'bu': 'bu', 'cu': 'cu'})])
    make('UT_B4_SPERES', 1655, 'steered Peres',
         'The IP unit IP_SPERES (4Lb.cir) from node 1 to node 4: c\' = c XOR a.b steered from c at node 2 (a, b at nodes 1 and 3; c ends '
         'at node 2), then b\' = b XOR a steered from b at node 3 (a at nodes 2 and 4; b ends at node 3).',
         col, [dict(label='SPERES', ins=abc, outs=[(A_, 'cu', 2), (A_, 'bu', 3), (A_, 'a', 4), (A_, 'b', 4), (A_, 'c', 4)],
                    want=['i2 ne (i0 & i1)', 'i0 ne i1', 'i0', 'i0 ne i1', 'i2 ne (i0 & i1)'])],
         abc + [(A_, 'cu', 2), (A_, 'bu', 3), (A_, 'b', 4), (A_, 'c', 4)])
    # Fredkin, steered
    cxz = [(A_, 'c', 1), (A_, 'x', 1), (A_, 'z', 1)]
    col = BCol(A_, ['c', 'x', 'z'], {'x': (0, 2, None), 'xu': (2, 4, 'x'), 'z': (0, 2, None), 'zu': (2, 4, 'z')}, [],
               ips=[(1, IP_SFRED, {'c': 'c', 'x': 'x', 'z': 'z', 'xu': 'xu', 'zu': 'zu'})])
    sw = ['(i0 & i2) | ((i0 eq 0) & i1)', '(i0 & i1) | ((i0 eq 0) & i2)']
    make('UT_B4_SFRED', 1665, 'steered Fredkin',
         'The IP unit IP_SFRED (4Lb.cir) from node 1 to node 3: x\' = c ? z : x and z\' = c ? x : z, steered at node 2 from x and z at '
         'node 2 (c at nodes 1 and 3); x and z end at node 2, each draining through the one output it feeds.',
         col, [dict(label='SFRED', ins=cxz, outs=[(A_, 'xu', 2), (A_, 'zu', 2), (A_, 'c', 4), (A_, 'x', 4), (A_, 'z', 4)],
                    want=sw + ['i0'] + sw)],
         cxz + [(A_, 'xu', 2), (A_, 'zu', 2), (A_, 'x', 4), (A_, 'z', 4)])
    # Cuccaro MAJ, steered (entry node 1) and clock form (entry node 0)
    col = BCol(A_, ['a', 'b', 'c'], {'a': (0, 2, None), 'au': (2, 4, 'a'), 'b': (0, 2, None), 'bu': (2, 4, 'b'),
                                     'c': (0, 3, None), 'cu': (3, 4, 'c')}, [],
               ips=[(1, IP_SMAJ, {x: x for x in ('a', 'b', 'c', 'au', 'bu', 'cu')})])
    make('UT_B4_SMAJ', 1675, 'steered Cuccaro MAJ',
         'The IP unit IP_SMAJ (4Lb.cir) from node 1 to node 4: a\' = a XOR c and b\' = b XOR c steered at node 2 (c at nodes 1 and 3), '
         'then c\' = c XOR a\'.b\' = MAJ(a, b, c) steered at node 3 (a\', b\' at nodes 2 and 4).',
         col, [dict(label='SMAJ', ins=abc, outs=[(A_, 'au', 2), (A_, 'bu', 2), (A_, 'cu', 3), (A_, 'a', 4), (A_, 'b', 4), (A_, 'c', 4)],
                    want=['i0 ne i2', 'i1 ne i2', MAJW, 'i0 ne i2', 'i1 ne i2', MAJW])],
         abc + [(A_, 'au', 2), (A_, 'bu', 2), (A_, 'cu', 3), (A_, 'c', 4)])
    col = BCol(A_, ['a', 'b', 'c'], {'a': (0, 2, None), 'au': (1, 4, 'a'), 'b': (0, 2, None), 'bu': (1, 4, 'b'),
                                     'c': (0, 3, None), 'cu': (2, 4, 'c')}, [],
               ips=[(0, IP_MAJ, {x: x for x in ('a', 'b', 'c', 'au', 'bu', 'cu')})])
    make('UT_B4_MAJ', 1685, 'IP unit Cuccaro MAJ (clock form)',
         'The IP unit IP_MAJ (4Lb.cir) from node 0 to node 4: a\' = a XOR c and b\' = b XOR c made at node 1; a and b decomputed and '
         'c\' = c XOR a\'.b\' made at node 2; c decomputed at node 3.',
         col, [dict(label='MAJ', ins=abc, outs=[(A_, 'au', 1), (A_, 'bu', 1), (A_, 'cu', 2), (A_, 'a', 4), (A_, 'b', 4), (A_, 'c', 4)],
                    want=['i0 ne i2', 'i1 ne i2', MAJW, 'i0 ne i2', 'i1 ne i2', MAJW])],
         abc + [(A_, 'au', 1), (A_, 'bu', 1), (A_, 'cu', 2), (A_, 'c', 4)])


BENCHES = ['UT_B4_ANDNOT.cir', 'UT_B4_CNOT.cir', 'UT_B4_TOF.cir', 'UT_B4_SCNOT.cir', 'UT_B4_STOF.cir',
           'UT_B4_ANDOR.cir', 'UT_B4_PERES.cir', 'UT_B4_SPERES.cir', 'UT_B4_SFRED.cir', 'UT_B4_SMAJ.cir', 'UT_B4_MAJ.cir']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', nargs='?', default='gen')
    ap.add_argument('benches', nargs='*')
    ap.add_argument('--freq', default='2e6,10e6,40e6', help='comma-separated (a list after --freq used to swallow the bench names)')
    ap.add_argument('--rst', action='store_true')
    ap.add_argument('-j', type=int, default=3)
    a = ap.parse_args()
    if a.cmd == 'gen':
        generate()
        return
    import run_ut4l
    sys.exit(run_ut4l.main((a.benches or BENCHES) + ['--freq', a.freq, '-j', str(a.j)] + (['--rst'] if a.rst else [])))


if __name__ == '__main__':
    main()
