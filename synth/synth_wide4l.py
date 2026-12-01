"""synth_wide4l.py -- a benchmark built as a 4LAL ring of bolt-ons.

A benchmark built as a 4LAL ring with one-phase wide gates: each LUT of ABC's K-LUT mapping is one gate in one phase, its f and not-f
networks BDDs from the clock with every switch twinned (gen_wide4l's L4_AO22C method). Layout as synth4l's straightforward
schedule: forward cascade nodes 0..N (a LUT of level s computed at phase s-1), reverse cascade N..2N (mirrored), pad 2N..R.

    python synth/synth_wide4l.py [NAME] [--K 5] [--m 925] [--periods 10] [--run] [--freq F]

Gate G at level s (forward): reads its fanins at node s-1 (switches) and at node s+1 (twins), writes y at node s; y retracts itself
with the clock. Reverse (s < N): the same subcircuit with y at node 2N-s, fanins at 2N-s-1 and 2N-s+1, which returns y (set there by a
buffer) to rest. A level-N gate has one instance: y at node N is computed and ends there (it gets the 4f wiring a reader would give).
Every signal present at both ends of a phase is buffered (L4_BUF). The pad scrambles the inputs in its first two phases (NOT x0 and
CNOTs on odd pairs, then CNOTs on even pairs) so each lap sees a new word.
Static checks: the LUT network against the benchmark's BLIF on every word (beyond 16 inputs, the benchmark's directed words in
benchmarks/words/ and random words of mixed bias, and every output must be seen at 0 and at 1); every BDD against its
truth table; every gate subcircuit as written, switch level, on every fanin word, with only its switches on and with only its twins
on (the clock reaches y's rails iff f, ny's iff not f, and the same nets either way); the ring as built, cell by cell, on every word.
Without the benchmark's BLIF (a fresh checkout) the ring is checked against its kept LUT mapping only, and the static line says so.
--run: ngspice, in out/run/<NAME>/. The benchmark's BLIF is read from benchmarks/blif/ (tools/fetch_bench.py), its LUT mapping from
benchmarks/mapped/<name>_K<K>.blif, which ABC makes when it is missing (lutmap.abc_luts; make_lut_blif.py). The ring is written to
benchmarks/W4_<NAME>_K<K>/.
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
from tree4l import BENCHMARKS, BLIF, MAPPED, both_values, check_words  # noqa: E402
import lutmap  # noqa: E402
from gen4l import sig4, CLK, bit  # noqa: E402
import synth4l  # noqa: E402

TG = {'L4_BUF': 8, 'L4_NOT': 8, 'L4_CNOT': 24}


# ------------------------------------------------------------------------------------------------------------------ BDD networks

def bdd(tt, n, order):
    """Reduced ordered BDD of tt (bit j of the index is fanin j), testing order[0] first. Returns (root, nodes): nodes
    {id: (fanin, lo, hi)}, children and root ('T', 0|1) or ('N', id)."""
    uniq, nodes = {}, {}

    def build(sub, depth):
        if all(v == sub[0] for v in sub):
            return ('T', sub[0])
        lo = build(tuple(sub[i] for i in range(len(sub)) if not i & 1), depth + 1)
        hi = build(tuple(sub[i] for i in range(len(sub)) if i & 1), depth + 1)
        if lo == hi:
            return lo
        key = (depth, lo, hi)
        if key not in uniq:
            uniq[key] = ('N', len(uniq))
            nodes[len(nodes)] = (order[depth], lo, hi)
        return uniq[key]
    sub = tuple(tt[sum(((p >> i) & 1) << order[i] for i in range(n))] for p in range(1 << n))
    return build(sub, 0), nodes


def bdd_eval(root, nodes, x):
    while root[0] == 'N':
        v, lo, hi = nodes[root[1]]
        root = hi if x[v] else lo
    return root[1]


def best_bdd(tt, n, orders, rng):
    perms = itertools.permutations(range(n)) if n <= 6 else ([tuple(range(n))] + [tuple(rng.sample(range(n), n)) for _ in range(orders)])
    best = None
    for o in perms:
        root, nodes = bdd(tt, n, o)
        e = sum((c != ('T', 0)) + (c != ('T', 1)) for _, lo, hi in nodes.values() for c in (lo, hi))
        if best is None or e < best[0]:
            best = (e, root, nodes)
    return best[1], best[2]


def gate_subckt(name, n, root, nodes):
    """The gate's subcircuit: ports f<j>i (fanin j, switches), yo, f<j>q (twins), the internal nets (T and C), clocks.
    f's network: root yo, terminal 1 the clock; not f's: root nyo, terminal 0 the clock; edges to the other terminal left out."""
    if root[0] != 'N':
        raise SystemExit(f'{name}: a constant LUT')
    lines, internal = [], []

    def net(kind, c, rail):
        if c == root:
            return f'{"" if kind == "f" else "n"}yo{rail}'
        if c[0] == 'T':
            return 'L1' if rail == 'T' else 'L3'
        nm = f'm{kind}{c[1]}{rail}'
        if nm not in internal:
            internal.append(nm)
        return nm
    k = 0
    for kind, dead in (('f', 0), ('n', 1)):
        for rail in ('T', 'C'):
            for i in sorted(nodes):
                v, lo, hi = nodes[i]
                u = net(kind, ('N', i), rail)
                for c, lit in ((hi, f'f{v}'), (lo, f'nf{v}')):
                    if c == ('T', dead):
                        continue
                    d = net(kind, c, rail)
                    for cp in ('i', 'q'):
                        k += 1
                        lines.append(f'XP{k} {u} {lit}{cp}T {lit}{cp}C {d} nsub psub PASS')
    ports = ' '.join(sig4(f'f{j}i') for j in range(n)) + ' ' + sig4('yo') + ' ' + ' '.join(sig4(f'f{j}q') for j in range(n))
    head = f'.SUBCKT {name} {ports} {" ".join(internal)} L0 L1 L2 L3 nsub psub'
    return '\n'.join([head] + lines + [f'.ENDS {name}']), internal, k


def switch_check(text, n, tt):
    """The subcircuit as written, switch level: for every fanin word, with only the i switches on and with only the q twins on."""
    pas = [ln.split() for ln in text.splitlines() if ln.startswith('XP')]
    for w in range(1 << n):
        x = [(w >> j) & 1 for j in range(n)]
        comps = []
        for cp in ('i', 'q'):
            par = {}

            def find(a):
                while par.setdefault(a, a) != a:
                    par[a] = par[par[a]]
                    a = par[a]
                return a
            for _, d, gT, gC, s, *_ in pas:
                m = re.fullmatch(r'(n?)f(\d+)([iq])T', gT)
                if m.group(3) != cp or gC != gT[:-1] + 'C':
                    continue
                on = x[int(m.group(2))] ^ (m.group(1) == 'n')
                if on:
                    par[find(d)] = find(s)
            f = tt[w]
            for rail, clk in (('T', 'L1'), ('C', 'L3')):
                if (find(f'yo{rail}') == find(clk)) != bool(f) or (find(f'nyo{rail}') == find(clk)) != (not f):
                    raise SystemExit(f'switch check: word {x}, {cp} switches: y{rail}/ny{rail} wrong')
            nets = {a for _, d, _, _, s, *_ in pas for a in (d, s)}
            comps.append({a for a in nets if find(a) in (find('L1'), find('L3'))})
        if comps[0] != comps[1]:
            raise SystemExit(f'switch check: word {x}: switches and twins reach different nets')


# ----------------------------------------------------------------------------------------------------------------------- the ring

class WRing:
    def __init__(self, name, K, orders=3000, seed=1):
        self.name, self.K = name, K
        blif = os.path.join(MAPPED, f'{name}_K{K}.blif')
        if not os.path.exists(blif):
            os.makedirs(os.path.dirname(blif), exist_ok=True)
            open(blif, 'w').write(lutmap.abc_luts(name, K))
        ins, outs, luts = lutmap.read_luts(open(blif).read())
        # a constant output (ABC maps it to a LUT with no fanins) gets no gate: a constant 0 is a line that never leaves rest;
        # the static check still compares it with the benchmark
        self.const_outs = {y: tt[0] for y, (fi, tt) in luts.items() if not fi}
        assert all(x not in self.const_outs for fi, _ in luts.values() for x in fi), 'a constant LUT feeds another LUT'
        assert set(self.const_outs) <= set(outs), 'a constant LUT that is no output'
        luts = {y: v for y, v in luts.items() if y not in self.const_outs}
        self.all_outs = outs
        outs = [o for o in outs if o not in self.const_outs]
        self.ins, self.outs, self.luts = ins, outs, luts
        self.lev = lev = lutmap.levels(ins, luts)
        self.N = N = max(lev[o] for o in outs)
        self.R = R = 4 * ((2 * N + 2 + 3) // 4)
        self.sigs = list(ins) + sorted(luts, key=lambda s: (lev[s], s))
        self.nm = {s: ('I' if s in ins else 'G') + lutmap.safe(s) for s in self.sigs}
        assert len(set(self.nm.values())) == len(self.sigs)
        rng = random.Random(seed)
        self.gates = {}
        for y, (fi, tt) in luts.items():
            root, nodes = best_bdd(tt, len(fi), orders, rng)
            for w in range(1 << len(fi)):
                assert bdd_eval(root, nodes, [(w >> j) & 1 for j in range(len(fi))]) == tt[w], y
            text, internal, ntg = gate_subckt(f'W_{self.nm[y]}', len(fi), root, nodes)
            switch_check(text, len(fi), tt)
            self.gates[y] = dict(fi=fi, tt=tt, root=root, nodes=nodes, text=text, internal=internal, tg=ntg)
        self.cells = {p: [] for p in range(R)}       # phase -> [(kind, data)]
        rn = lambda f: 2 * N - f                       # noqa: E731
        for s in range(1, N + 1):
            for v in self.sigs:
                if lev[v] < s:
                    self.cells[s - 1].append(('L4_BUF', [(v, s - 1), (v, s)]))
                    self.cells[rn(s)].append(('L4_BUF', [(v, rn(s)), (v, rn(s - 1))]))
            for v in luts:
                if lev[v] == s:
                    self.cells[s - 1].append(('GATE', (v, s - 1, s, s + 1, 'F')))
                    if s < N:
                        self.cells[rn(s) - 1].append(('GATE', (v, rn(s) - 1, rn(s), rn(s) + 1, 'R')))
        # buffers at the turn: signals of level < N go N-1 -> N forward and N -> N+1 in reverse (added above); level-N gates end at N
        self.pad = list(range(2 * N, R))
        p0, p1 = self.pad[0], self.pad[1]
        ni = len(ins)
        used = {0}
        self.cells[p0].append(('L4_NOT', [(ins[0], p0), (ins[0], p0 + 1)]))
        for i in range(1, ni - 1, 2):
            self.cells[p0].append(('L4_CNOT', [(ins[i], p0), (ins[i + 1], p0), (ins[i], p0 + 1), (ins[i + 1], p0 + 1)]))
            used |= {i, i + 1}
        for i in range(ni):
            if i not in used:
                self.cells[p0].append(('L4_BUF', [(ins[i], p0), (ins[i], p0 + 1)]))
        used = set()
        for i in range(0, ni - 1, 2):
            self.cells[p1].append(('L4_CNOT', [(ins[i], p1), (ins[i + 1], p1), (ins[i], p1 + 1), (ins[i + 1], p1 + 1)]))
            used |= {i, i + 1}
        for i in range(ni):
            if i not in used:
                self.cells[p1].append(('L4_BUF', [(ins[i], p1), (ins[i], p1 + 1)]))
        for p in self.pad[2:]:
            for v in ins:
                self.cells[p].append(('L4_BUF', [(v, p), (v, p + 1)]))

    def scramble(self, w, upto=2):
        w = list(w)
        if upto >= 1:
            w[0] ^= 1
            for i in range(1, len(w) - 1, 2):
                w[i + 1] ^= w[i]
        if upto >= 2:
            for i in range(0, len(w) - 1, 2):
                w[i + 1] ^= w[i]
        return tuple(w)

    def present(self, v, node):
        N, R = self.N, self.R
        node %= R
        if node <= N:
            return self.lev[v] <= node
        if node <= 2 * N:
            return self.lev[v] <= 2 * N - node
        return v in self.ins

    def node_name(self, v, node):
        return f'{self.nm[v]}_{node % self.R}'

    def values(self, word, node):
        """{signal: bit} on ring node `node` for the lap whose inputs at node 0 were `word`."""
        node %= self.R
        if node > 2 * self.N:
            w = self.scramble(word, 1 if node == 2 * self.N + 1 else 2)
            return {v: w[i] for i, v in enumerate(self.ins)}
        ev = lutmap.evaluate(self.luts, self.ins, dict(zip(self.ins, word)))
        return {v: ev(v) for v in self.sigs if self.present(v, node)}

    def tgates(self):
        t = 0
        for p in range(self.R):
            for kind, d in self.cells[p]:
                if p >= 2 * self.N:
                    continue                                    # the pad is the bench's, not the circuit's
                t += self.gates[d[0]]['tg'] if kind == 'GATE' else TG[kind]
        return t

    def sim(self, word):
        """The ring as built, cell by cell, from node 0 around to node R: {(signal, node): bit}. Raises on anything inconsistent."""
        val = {(v, 0): b for v, b in zip(self.ins, word)}
        for p in range(self.R):
            for kind, d in self.cells[p]:
                if kind == 'L4_BUF':
                    (v, a), (_, b) = d
                    val[(v, b)] = val[(v, a)]
                elif kind == 'L4_NOT':
                    (v, a), (_, b) = d
                    val[(v, b)] = 1 - val[(v, a)]
                elif kind == 'L4_CNOT':
                    (c, a), (t, _), _, _ = d
                    val[(c, a + 1)] = val[(c, a)]
                    val[(t, a + 1)] = val[(t, a)] ^ val[(c, a)]
            for kind, d in self.cells[p]:                      # gates after buffers: their twins read node s+1, set later
                if kind == 'GATE':
                    v, ni_, ny, nq, fr = d
                    g = self.gates[v]
                    xi = [val[(x, ni_)] for x in g['fi']]
                    idx = sum(b << j for j, b in enumerate(xi))
                    if fr == 'F':
                        val[(v, ny)] = g['tt'][idx]
                    elif val[(v, ny)] != g['tt'][idx]:
                        raise ValueError(f'reverse gate {v}: y at node {ny} is not f of its fanins')
        for kind, d in (x for p in range(self.R) for x in self.cells[p]):
            if kind == 'GATE':
                v, ni_, ny, nq, fr = d
                g = self.gates[v]
                xi = [val[(x, ni_)] for x in g['fi']]
                xq = [val.get((x, nq)) for x in g['fi']]
                if xq != xi:
                    raise ValueError(f'gate {v} ({fr}): its twins read {xq} at node {nq}, its switches {xi} at node {ni_}')
        return val


def write_bench(ring, name, m, periods, seed, outdir):
    R, N = ring.R, ring.N
    ni = len(ring.ins)
    rnd = random.Random(seed)
    words = [tuple(rnd.randint(0, 1) for _ in range(ni)) for _ in range(R // 4)]
    nn = ring.node_name
    lines = [f'.SUBCKT WRING{m} L0 L1 L2 L3 nsub psub']
    for node in range(R):
        vals = ring.values(words[node // 4], node) if node % 4 in (2, 3) else None
        for v in ring.sigs:
            if not ring.present(v, node):
                continue
            x = vals[v] if vals else None
            t, c = ('{gg}', '{vv}') if x in (None, 0) else ('{vv}', '{gg}')
            ntt, nc = ('{gg}', '{vv}') if x in (None, 1) else ('{vv}', '{gg}')
            lines.append(f'.ic V({nn(v, node)}T)={t} V({nn(v, node)}C)={c} V(n{nn(v, node)}T)={ntt} V(n{nn(v, node)}C)={nc}')
    gate_tg = 0
    for p in range(R):
        for i, (kind, d) in enumerate(ring.cells[p]):
            if kind != 'GATE':
                pins = ' '.join(sig4(nn(v, nd)) for v, nd in d)
                lines.append(f'X{p}_{i} {pins} {CLK[p % 4]} nsub psub {kind}')
                continue
            v, ni_, ny, nq, fr = d
            g = ring.gates[v]
            inst = f'{ring.nm[v]}{fr}'
            internal = [f'{inst}_{x}' for x in g['internal']]
            pins = ' '.join(sig4(nn(x, ni_)) for x in g['fi']) + ' ' + sig4(nn(v, ny)) + ' ' + \
                ' '.join(sig4(nn(x, nq)) for x in g['fi']) + ' ' + ' '.join(internal)
            lines.append(f'XW{p}_{i} {pins} {CLK[p % 4]} nsub psub W_{ring.nm[v]}')
            gate_tg += g['tg']
            # internal nets' starting values: at rest unless y's clock is high at t = 0 (y's node 2 or 3 of its column)
            word = words[ny // 4] if ny % 4 in (2, 3) else None
            x = None
            if word:
                vals = ring.values(word, ni_ if ny % 4 == 3 else nq)
                x = [vals[f] for f in g['fi']]
            for nm_ in g['internal']:
                m_ = re.fullmatch(r'm([fn])(\d+)([TC])', nm_)
                hi = 0
                if x is not None:
                    sub = ('N', int(m_.group(2)))
                    fval = bdd_eval(sub, g['nodes'], x)
                    hi = fval if m_.group(1) == 'f' else 1 - fval
                on = (hi == 1) == (m_.group(3) == 'T')
                lines.append(f'.ic V({inst}_{nm_})={{{"vv" if on else "gg"}}}')
            if fr == 'F' and ny == N:                          # y ends at node N: the wiring a reader would give it
                for r_ in ('T', 'C'):
                    lines.append(f'C{inst}y{r_} {nn(v, ny)}{r_} nsub 4f')
                    lines.append(f'C{inst}ny{r_} n{nn(v, ny)}{r_} nsub 4f')
    lines.append(f'.ENDS WRING{m}')

    def node(v, nd, neg=False):
        return f'x9.{"n" if neg else ""}{nn(v, nd)}'.lower()
    ctl = ['.control', f'if floor(pMD+.5) = {m}', 'let tck = pPer/8', 'let utfail = 0', 'let utn = 0']
    lagN, lag2N = N // 4, (2 * N) // 4
    ctl += ['let utk = 0', f'while utk lt 2*prds - {lag2N + 1}', '  let utok = 0']

    def rd(var, v, nd, cyc, neg=False):
        return [f'  let utm = (time ge ({cyc}*4 + {nd % 4 + 1.25})*tck) & (time le ({cyc}*4 + {nd % 4 + 1.75})*tck)',
                f'  let {var} = {bit(node(v, nd))}', f'  let {var}n = {bit(node(v, nd, True))}']
    conds = []
    iv = {}
    for i, v in enumerate(ring.ins):
        ctl += rd(f'ui{i}', v, 0, 'utk') + rd(f'ur{i}', v, 2 * N, f'(utk+{lag2N})')
        conds += [f'(ui{i}n ne ui{i})', f'(ur{i}n ne ur{i})', f'(ur{i} eq ui{i})']
        iv[v] = f'ui{i}'
    # the expected outputs: every LUT through its BDD in the control language, one mux per BDD node
    for v in sorted(ring.luts, key=lambda s: ring.lev[s]):
        g = ring.gates[v]
        ref = lambda c: (f'ub{ring.nm[v]}_{c[1]}' if c[0] == 'N' else str(c[1]))   # noqa: E731
        for i in sorted(g['nodes']):
            x, lo, hi = g['nodes'][i]
            xv = iv[g['fi'][x]]
            ctl.append(f'  let ub{ring.nm[v]}_{i} = ({xv} & {ref(hi)}) | (({xv} eq 0) & {ref(lo)})')
        iv[v] = ref(g['root'])
    for j, o in enumerate(ring.outs):
        ctl += rd(f'uo{j}', o, N, f'(utk+{lagN})')
        conds += [f'(uo{j}n ne uo{j})', f'(uo{j} eq {iv[o]})']
    chunks = [conds[c:c + synth4l.CHUNK] for c in range(0, len(conds), synth4l.CHUNK)]
    ctl += [f'  let utc{c} = 0' for c in range(len(chunks))]
    ctl += [f'  let utc{c} = {" & ".join(ch)}' for c, ch in enumerate(chunks)]
    ctl += [f'  let utok = {" & ".join(f"utc{c}" for c in range(len(chunks)))}', '  let utn = utn + 1', '  if utok eq 0',
            '    let utfail = utfail + 1',
            '    echo "UNIT FAIL ' + name + ' cycle $&utk : in ' + ''.join(f'$&ui{i}' for i in range(ni)) + ' n '
            + ''.join(f'$&ui{i}n' for i in range(ni)) + ' back ' + ''.join(f'$&ur{i}' for i in range(ni))
            + ' out ' + ''.join(f'$&uo{j}$&uo{j}n' for j in range(len(ring.outs))) + '"', '  end', '  let utk = utk + 1', 'end',
            f'echo "UNITTEST {name}  $&utn checks  $&utfail failures"',
            'meas tran utEcy INTEG v(16) from=$&pPer to=$&pW', 'let utEcy = utEcy/$&pPds',
            f'echo "UTENERGY {name} yvar $&pyvar Ecy $&utEcy"',
            'gnuplot $dir4lal$&loop+W4$&pMD', f'+ title "4LAL {name} (synth_wide4l) Md $&pMD, $&pHz Hz, $&pVdd V"',
            '+ v(p0)+22 v(p1)+20 v(p2)+18 v(p3)+16', '+ (integ(v(16))*5e12)+12                                    $ cumulative energy']
    off = 8
    for o in ring.outs[:4]:
        ctl.append(f'+ v({node(o, N)}T){off:+d}')
        off -= 2
    ctl += ['end', '.endc', '', '.inc aaend.cir']
    need = set()
    rails = lambda v, nd: {f'v({node(v, nd)}t)', f'v({node(v, nd)}c)', f'v({node(v, nd, True)}t)', f'v({node(v, nd, True)}c)'}  # noqa
    for v in ring.ins:
        need |= rails(v, 0) | rails(v, 2 * N)
    for o in ring.outs:
        need |= rails(o, N)
    vec = sorted(need) + synth4l.LIB_VECTORS.split()
    tg = ring.tgates()
    head = f"""
  Adiabatic Analysis (AA) application $ run interactively or with ngspice -b {name}.cir

.param M={m} CKT=3 Vp=1.9V   Hz=1e6    T=27  TST=2  wX=1  ww=500e-9   ll=150e-9   Cw=.01p     Cb=0       yl=0         yn=-1  yh=0        xl=-5e6     xn=1  xh=-5e6  periods={periods}  $ 4LAL {name} (synth_wide4l.py)

.inc aa.cir
.inc 2L.cir
.inc 4L.cir

* {name}.cir -- M={m}: {ring.name} as a 4LAL ring with one-phase wide gates (K = {ring.K} LUTs as twinned
* BDD networks), by synth/synth_wide4l.py: {len(ring.luts)} gates, N = {N} phases forward, ring of {R} phases (forward 0..{N},
* reverse {N}..{2 * N}, pad {2 * N}..{R}). t-gates built {tg} (both cascades; gates {gate_tg}). Checks every cycle: outputs at node {N} against
* the LUTs of the inputs at node 0, the inputs back at node {2 * N}, every rail pair complementary. Written by a tool: regenerate, do not edit.
"""
    head += '\n' + '\n'.join('.save ' + ' '.join(vec[i:i + 8]) for i in range(0, len(vec), 8)) + '\n'
    gates = '\n\n'.join(ring.gates[v]['text'] for v in sorted(ring.gates, key=lambda s: ring.nm[s]))
    text = head + '\n' + gates + '\n\n' + '\n'.join(lines) + \
        f'\n\nX9 P0 P1 P2 P3 70 71 WRING{m}                                 $ M={m} {name}\n\n' + '\n'.join(ctl)
    long_lets = [ln for ln in ctl if ln.lstrip().startswith('let ') and synth4l.let_ops(ln) > synth4l.LET_OPS]
    if long_lets:
        raise SystemExit(f'{len(long_lets)} let lines too long')
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, name + '.cir')
    with open(path, 'w', newline='') as f:
        f.write(text.strip('\n').replace('\n', '\r\n') + '\r\n')
    # every net the checks read must be a net of the ring
    nets = set(' '.join(lines).lower().split())
    missing = sorted({x for x in re.findall(r'v\(x9\.([a-z0-9_]+)\)', text.lower()) if x not in nets})
    if missing:
        raise SystemExit(f'vectors read that are no net: {missing[:5]}')
    return path, words, tg, gate_tg


def read_sop(text):
    """the benchmark BLIF as cubes, never as truth tables (a node of i2 or des has 32 fanins):
    (inputs, outputs, [(name, fanins, cubes, on)] in evaluation order)"""
    text = text.replace('\r', '').replace('\\\n', ' ')
    ins, outs, nodes, cur = [], [], {}, None
    for line in text.split('\n'):
        tok = line.split('#')[0].split()
        if not tok:
            continue
        if tok[0] == '.inputs':
            ins += tok[1:]
        elif tok[0] == '.outputs':
            outs += tok[1:]
        elif tok[0] == '.names':
            cur = [tok[1:-1], []]
            nodes[tok[-1]] = cur
        elif tok[0].startswith('.'):
            cur = None
        else:
            cur[1].append((tok[0], tok[1]) if cur[0] else ('', tok[0]))
    order, done = [], set(ins)
    for o in outs:
        stack = [o]
        while stack:
            t = stack[-1]
            if t in done:
                stack.pop()
                continue
            todo = [x for x in nodes[t][0] if x not in done]
            if todo:
                stack += todo
                continue
            done.add(t)
            stack.pop()
            fi, rows = nodes[t]
            order.append((t, fi, [c for c, _ in rows], rows[0][1] == '1' if rows else False))
    return ins, outs, order


def eval_sop(order, ins, w):
    val = dict(zip(ins, w))
    for name, fi, cubes, on in order:
        hit = any(all(c == '-' or int(c) == val[x] for x, c in zip(fi, cube)) for cube in cubes)
        val[name] = int(hit == on) if cubes else 0
    return val


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name', nargs='?', default='ti74181')
    ap.add_argument('--K', type=int, default=5)
    ap.add_argument('--m', type=int, default=925)
    ap.add_argument('--periods', type=int, default=10)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--words', type=int, default=65536, help='random check words beyond 16 inputs (default 65536)')
    ap.add_argument('--run', action='store_true')
    ap.add_argument('--freq')
    a = ap.parse_args()
    ring = WRing(a.name, a.K)
    name = f'W4_{a.name.upper()}_K{a.K}'
    outdir = os.path.join(BENCHMARKS, name)
    path, words, tg, gtg = write_bench(ring, name, a.m, a.periods, a.seed, outdir)
    nbuf = sum(1 for p in range(2 * ring.N) for k, _ in ring.cells[p] if k == 'L4_BUF')
    print(f'{name}: {len(ring.ins)} inputs, {len(ring.outs)} outputs, {len(ring.luts)} gates (K = {a.K}), N = {ring.N}, ring {ring.R} phases; '
          f't-gates built {tg} = gates {gtg} + buffers {8 * nbuf} ({nbuf} L4_BUF)')
    print(f'  wrote {os.path.relpath(path, ROOT)}')
    # static: the LUTs against the benchmark, and the ring as built
    if ring.const_outs:
        print('  constant outputs (no gate): ' + ' '.join(f'{o}={v}' for o, v in ring.const_outs.items()))
    blif = os.path.join(BLIF, a.name + '.blif')
    if os.path.exists(blif):                    # the benchmark itself: checks the mapping and the ring
        bi, bo, sop = read_sop(open(blif).read())
        assert bi == ring.ins and bo == ring.all_outs, 'the LUT mapping renamed inputs or outputs'
        reference, against = (lambda w: eval_sop(sop, bi, w)), f'{a.name}.blif'
    else:                                       # no BLIF (a fresh checkout): the ring against its kept mapping only
        mi, mo, mluts = lutmap.read_luts(open(os.path.join(MAPPED, f'{a.name}_K{a.K}.blif')).read())

        def reference(w):
            ev = lutmap.evaluate(mluts, mi, zip(mi, w))
            return {o: ev(o) for o in mo}
        against = f'the kept mapping (no benchmarks/blif/{a.name}.blif, so the mapping is not checked against the benchmark)'
    ni = len(ring.ins)
    ws, nkept = check_words(ni, a.words, 2, a.name)
    seen = {o: set() for o in ring.outs}
    for w in ws:
        ref = reference(w)
        for o, v in ring.const_outs.items():
            if ref[o] != v:
                raise SystemExit(f'constant output {o} is {ref[o]} for {w}')
        val = ring.sim(w)
        for o in ring.outs:
            if val[(o, ring.N)] != ref[o]:
                raise SystemExit(f'output {o} wrong for {w}')
            seen[o].add(ref[o])
        if tuple(val[(v, 2 * ring.N)] for v in ring.ins) != w:
            raise SystemExit(f'inputs not restored at node {2 * ring.N} for {w}')
        if tuple(val[(v, ring.R)] for v in ring.ins) != ring.scramble(w):
            raise SystemExit(f'pad is not the scramble for {w}')
    both_values(seen)
    kind = ('every word' if len(ws) == 2 ** ni else
            (f'{nkept} directed, the rest ' if nkept else '') + 'random, of mixed bias')
    print(f'  static: {len(ws)} words ({kind}; every output seen at 0 and at 1); outputs at node {ring.N} = {against}, '
          f'inputs restored at node {2 * ring.N}, pad = scramble; '
          f'every gate switch-checked (switches alone and twins alone) on every fanin word')
    if a.run:
        rc, lns = synth4l.run_ngspice(path, a.freq)
        print(f'  ngspice exit {rc}')
        for ln in lns:
            print('   ', ln)


if __name__ == '__main__':
    main()
