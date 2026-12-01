"""draw_wide4l.py -- the wide-gate 4LAL ring of synth_wide4l.py in one picture, in draw4l's
whole-ring style: one sand column per phase, a row per line (reused once the line is back at rest), each gate a box.

    python draw/draw_wide4l.py [NAME] [--K 5]        ->  out/draw/W4_<NAME>_K<K>_ring.png

A forward box (output on its right) sits in the phase whose clock-node it writes, where its line starts; the reverse box (facing left)
sits where the line ends, in the reverse cascade, and returns it to rest. A level-N gate has one box: its line lives on node N only.
Each box is one twinned network (switches read the inputs at the phase's start, twins their copies a phase later; not drawn).
Its function, from the LUT, is in the header as a minimal sum of products. The pad's NOT and CNOTs scramble the inputs.
Checked before drawing: the boxes drawn, evaluated phase by phase, give the BLIF's outputs at node N on every input word, every
reverse box finds its line equal to its function, and the inputs end scrambled as the pad does (beyond 16 inputs, on --words
random input words, 65,536 by default).
"""
import argparse
import itertools
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import BLIF, OUT  # noqa: E402
from synth_wide4l import WRing  # noqa: E402
import lutmap  # noqa: E402
import draw4l  # noqa: E402
from draw4l import Canvas, TINTS, GREY, wrap, pack  # noqa: E402
from gates4l import BLUE  # noqa: E402

RR, PINR, GW, TPX = 22, 8, 40, 9


def sop(tt, n):
    """A minimal-ish sum of products of tt: prime implicants (Quine-McCluskey), essentials first, then greedy.
    A cube is a tuple over the n inputs of 0, 1 or None."""
    on = [m for m in range(1 << n) if tt[m]]
    if not on:
        return []
    cubes = {tuple((m >> j) & 1 for j in range(n)) for m in on}
    primes = set()
    while cubes:
        nxt, used = set(), set()
        for a, b in itertools.combinations(cubes, 2):
            d = [j for j in range(n) if a[j] != b[j]]
            if len(d) == 1 and a[d[0]] is not None and b[d[0]] is not None:
                c = tuple(None if j == d[0] else a[j] for j in range(n))
                nxt.add(c)
                used |= {a, b}
        primes |= cubes - used
        cubes = nxt
    cov = lambda c: {m for m in on if all(v is None or ((m >> j) & 1) == v for j, v in enumerate(c))}  # noqa: E731
    left, out = set(on), []
    while left:
        ess = [c for c in primes if any(sum(1 for p in primes if m in cov(p)) == 1 and m in cov(c) for m in left)]
        c = ess[0] if ess else max(primes, key=lambda c: (len(cov(c) & left), -sum(v is not None for v in c)))
        out.append(c)
        left -= cov(c)
    return out


def expr(tt, names):
    """The shorter of f's and not f's sums of products, as text."""
    n = len(names)
    f, g = sop(tt, n), sop([1 - b for b in tt], n)
    txt = lambda cs: ' + '.join('.'.join(('' if v else '-') + names[j] for j, v in enumerate(c) if v is not None) or '1' for c in cs) or '0'  # noqa
    size = lambda cs: sum(sum(v is not None for v in c) for c in cs)     # noqa: E731
    if size(g) < size(f):
        t = txt(g)
        return f'-({t})' if ('+' in t or '.' in t) else '-' + t
    return txt(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name', nargs='?', default='ti74181')
    ap.add_argument('--K', type=int, default=5)
    ap.add_argument('--words', type=int, default=65536, help='random input words for the check beyond 16 inputs')
    a = ap.parse_args()
    ring = WRing(a.name, a.K)
    N, R, ins, outs = ring.N, ring.R, ring.ins, ring.outs
    lev, luts = ring.lev, ring.luts
    short = {v: (v if v in ins or v in outs else v.replace('new_', '').rstrip('_')) for v in ring.sigs}
    # lines: start / end phase (None: the ring's edge); gates and pad operations by phase
    start = {v: None if v in ins else lev[v] - 1 for v in ring.sigs}
    end = {v: None if v in ins else (2 * N - lev[v] if lev[v] < N else N) for v in ring.sigs}
    fwd = {P: [] for P in range(R)}
    rev = {P: [] for P in range(R)}
    selfend = {}
    for v in luts:
        fwd[lev[v] - 1].append(v)
        if lev[v] < N:
            rev[2 * N - lev[v]].append(v)
        else:
            selfend[v] = N
    p0, p1 = 2 * N, 2 * N + 1
    padops = {p0: [('not', ins[0])] + [('cnot', ins[i], ins[i + 1]) for i in range(1, len(ins) - 1, 2)],
              p1: [('cnot', ins[i], ins[i + 1]) for i in range(0, len(ins) - 1, 2)]}

    # the check: the drawing's operations, phase by phase, on every word
    bi, bo, bl = lutmap.read_luts(open(os.path.join(BLIF, a.name + '.blif')).read())
    f = lambda v, val: luts[v][1][sum(val[x] << j for j, x in enumerate(luts[v][0]))]     # noqa: E731
    if len(ins) <= 16:                          # every word; beyond 16 inputs, a fixed set of random words
        words, every = list(itertools.product((0, 1), repeat=len(ins))), True
    else:
        rng = random.Random(1)
        words, every = [tuple(rng.getrandbits(1) for _ in ins) for _ in range(a.words)], False
    for w in words:
        val = dict(zip(ins, w))
        atN = None
        for P in range(R):
            if P == N:
                atN = dict(val)
            for v in fwd[P]:
                val[v] = f(v, val)
            for v in rev[P]:
                if val[v] != f(v, val):
                    raise SystemExit(f'reverse box {v}: the line is not its function')
                del val[v]
            if P == N:
                for v in selfend:
                    del val[v]
            for op in padops.get(P, []):
                if op[0] == 'not':
                    val[op[1]] ^= 1
                else:
                    val[op[2]] ^= val[op[1]]
        ref = lutmap.evaluate(bl, bi, dict(zip(bi, w)))
        if any(atN[o] != ref(o) for o in outs):
            raise SystemExit(f'outputs at node {N} wrong for {w}')
        if sorted(val) != sorted(ins) or tuple(val[x] for x in ins) != ring.scramble(w):
            raise SystemExit(f'the lines at the end are not the scrambled inputs for {w}')

    # rows: inputs first, in order; then each new line in the free row nearest the rows it reads (left-edge packing)
    life = {v: (-1 if start[v] is None else start[v], R if end[v] is None else end[v]) for v in ring.sigs}
    nrows = max(sum(1 for lo, hi in life.values() if lo <= P <= hi) for P in range(-1, R + 1))
    row, last = {}, [None] * nrows
    for k, v in enumerate(ins):
        row[v], last[k] = k, life[v][1]
    for v in sorted(luts, key=lambda v: (life[v][0], v)):
        rs = [row[x] for x in luts[v][0]]
        t = sum(rs) / len(rs)
        free = [r for r in range(nrows) if last[r] is None or last[r] < life[v][0]]
        r = min(free, key=lambda r: (abs(r - t), r))
        row[v], last[r] = r, life[v][1]

    heads = []
    for P in range(N):
        t = [f'{short[v]} = {expr(luts[v][1], [short[x] for x in luts[v][0]])}' for v in sorted(fwd[P], key=lambda v: row[v])]
        hs = wrap(t, 230, ';   ')
        heads += [f'phase {P}:  ' + hs[0]] + ['           ' + h for h in hs[1:]]
    tg = ring.tgates()
    nbuf = sum(1 for p in range(2 * N) for k, _ in ring.cells[p] if k == 'L4_BUF')
    notes = [f'{len(luts)} gates (ABC {a.K}-input LUTs), each one box: a network from the clock for y and one for -y, every switch twinned '
             f'with the same line one phase later, so the network conducts through its clock\'s whole pulse and every node it charges falls with it',
             f'forward boxes write their line (output to the right); reverse boxes (facing left) return it to rest; the {len(selfend)} '
             f'gates of level {N} have one box, their line lives on node {N} only',
             f'built: {tg:,} t-gates = gates {tg - 8 * nbuf:,} + {nbuf} buffers ({8 * nbuf:,}); every line not at a box is buffered in every phase it crosses',
             f'checked: the boxes drawn give {a.name}.blif\'s outputs at node {N} on {"all" if every else "random"} {len(words):,} input words, every reverse box finds its line '
             f'equal to its function, and the inputs end scrambled as the pad does']

    probe = Canvas(10, 10)
    labw = max(probe.tw(x) for x in ins) + 14
    top = 40 + 18 * (len(heads) + len(notes)) + 20
    band = top + 64
    # rows of variable pitch: a row holding a box is as tall as its tallest box
    half = [RR / 2] * nrows
    for v in luts:
        half[row[v]] = max(half[row[v]], (PINR * len(luts[v][0]) + 8) / 2 + 3)
    yrow = [band + 24]
    for r in range(1, nrows):
        yrow.append(yrow[-1] + half[r - 1] + half[r])
    Y = lambda v: yrow[row[v]]                                                  # noqa: E731

    def pins(v, ty):
        fi = sorted(luts[v][0], key=lambda x: row[x])
        k = len(fi)
        return [(x, ty + (i - (k - 1) / 2) * PINR) for i, x in enumerate(fi)]
    x = 20 + labw + 24
    geo = []
    for P in range(R):
        if P and P % 4 == 0:
            x += 14
        g = dict(P=P, x0=x)
        x += 10
        for key, gs in (('f', fwd[P]), ('r', rev[P])):
            pn, spans = {}, []
            g[key + 'pins'] = {}
            for v in gs:
                g[key + 'pins'][v] = pins(v, Y(v))
                for xx, py in g[key + 'pins'][v]:
                    pn.setdefault(xx, []).append(py)
            for xx, ps in pn.items():
                ys = ps + [Y(xx)]
                spans.append((min(ys), max(ys), xx))
            g[key + 'trunks'], g[key + 'slot'] = spans, pack(spans)
        nf = max(g['fslot'].values(), default=-1) + 1
        g['xt_f'] = x
        x += nf * TPX
        if fwd[P]:
            x += 8
            g['xg_f'] = x
            x += GW + 24
        xs = []
        for op in padops.get(P, []):
            rs = [Y(z) for z in op[1:]]
            xs.append((min(rs), max(rs), op))
        xslot = pack(xs, 6)
        nx = max(xslot.values(), default=-1) + 1
        g['pad'] = [(op, x + 12 + 22 * xslot[op]) for op in padops.get(P, [])]
        x += 22 * nx + (8 if nx else 0)
        if rev[P]:
            x += 24
            g['xg_r'] = x
            x += GW + 8
        if P == N and selfend:
            g['xself'] = x + 6
            x += 30
        nr = max(g['rslot'].values(), default=-1) + 1
        g['xt_r'] = x
        x += nr * TPX
        x = max(x + 8, g['x0'] + 34)
        if P + 1 == N:
            x += max(probe.tw('out ' + o, probe.fs) for o in outs) + 10
        g['x1'] = x
        geo.append(g)
        x += 4
    xr = x + 10
    W = max(xr + max(probe.tw(short[v] + '  ') for v in ring.sigs) + 60, max(probe.tw(t, probe.fs) for t in heads + notes) + 60)
    bot = yrow[-1] + half[-1] + 10
    H = bot + 40
    cv = Canvas(W, H)
    name = f'W4_{a.name.upper()}_K{a.K}'
    cv.text(20, 30, f'{name}: {a.name} as a 4LAL ring with one-phase wide gates, {R} phases, {nrows} rows '
                    f'({len(ring.sigs)} lines), {tg:,} t-gates', font=cv.ft)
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
    for j in range(R // 4):
        a_, b_ = geo[4 * j]['x0'], geo[4 * j + 3]['x1']
        cv.line([(a_, band - 22), (b_, band - 22)], 1, '#999999')
        cv.text((a_ + b_) / 2, band - 26, f'COL{j}', font=cv.fs, anchor='ms', fill=GREY)
    for P0, P1, lab in ((0, N, f'forward, nodes 0-{N}'), (N, 2 * N, f'reverse, {N}-{2 * N}'), (2 * N, R, 'pad')):
        a_, b_ = geo[P0]['x0'], geo[P1 - 1]['x1']
        cv.line([(a_, band - 44), (b_, band - 44)], 2)
        cv.text((a_ + b_) / 2, band - 48, lab, font=cv.fb, anchor='ms')
    cv.text(20, band + 6, 'phase', font=cv.fs, fill=GREY)
    # lines
    sx, ex = {}, {}
    for g in geo:
        for v in fwd[g['P']]:
            sx[v] = g['xg_f'] + GW
        for v in rev[g['P']]:
            ex[v] = g['xg_r']
        if 'xself' in g:
            for v in selfend:
                ex[v] = g['xself']
    xa = 20 + labw
    for v in ring.sigs:
        y = Y(v)
        a_ = xa if start[v] is None else sx[v]
        b_ = xr if end[v] is None else ex[v]
        cv.line([(a_, y), (b_, y)])
        if start[v] is None:
            cv.text(xa - 6, y + 4, v, anchor='rs')
        else:
            cv.text(a_ + 3, y - 4, short[v], font=cv.fs, fill=GREY if v not in outs else BLUE)
        if end[v] is None:
            cv.text(xr + 6, y + 4, v, anchor='ls')
        elif v in selfend:
            cv.line([(b_, y - 6), (b_, y + 6)], 2)
        else:
            cv.text(b_ - 3, y - 4, short[v], font=cv.fs, fill=GREY, anchor='rs')
    # boxes and trunks
    for g in geo:
        for key, xg, sign in (('f', g.get('xg_f'), -1), ('r', g.get('xg_r'), 1)):
            if xg is None:
                continue
            nsl = max(g[key + 'slot'].values(), default=-1) + 1
            xt = {r: (g['xt_f'] + TPX * (nsl - 1 - g['fslot'][r]) if key == 'f' else g['xt_r'] + TPX * g['rslot'][r])
                  for lo, hi, r in g[key + 'trunks']}
            for lo, hi, r in g[key + 'trunks']:
                cv.line([(xt[r], lo), (xt[r], hi)], 1.4)
                cv.circle(xt[r], Y(r), 3, True)
            for v, ps in g[key + 'pins'].items():
                ty = Y(v)
                h = PINR * len(ps) + 8
                pin_x = xg if key == 'f' else xg + GW
                for r, py in ps:
                    cv.line([(xt[r], py), (pin_x, py)], 1.4)
                cv.poly([(xg, ty - h / 2), (xg + GW, ty - h / 2), (xg + GW, ty + h / 2), (xg, ty + h / 2)], 1.6)
                cv.text(xg + GW / 2, ty + 4, short[v] if len(short[v]) <= 5 else short[v][:5], font=cv.fs, anchor='ms')
        for op, xx in g['pad']:
            if op[0] == 'not':
                cv.circle(xx, Y(op[1]), 5.5, False)
                cv.line([(xx - 5.5, Y(op[1])), (xx + 5.5, Y(op[1]))], 1.2)
                cv.line([(xx, Y(op[1]) - 5.5), (xx, Y(op[1]) + 5.5)], 1.2)
            else:
                yc, yt = Y(op[1]), Y(op[2])
                cv.line([(xx, yc), (xx, yt)], 1.4)
                cv.circle(xx, yc, 3.5, True)
                cv.circle(xx, yt, 5.5, False)
                cv.line([(xx - 5.5, yt), (xx + 5.5, yt)], 1.2)
                cv.line([(xx, yt - 5.5), (xx, yt + 5.5)], 1.2)
    # the outputs at node N
    xb = geo[N - 1]['x1'] + 2
    for o in outs:
        y = Y(o)
        cv.line([(xb, y - 7), (xb, y + 7)], 2, BLUE)
        cv.text(xb - 4, y - 4, 'out ' + o, font=cv.fs, fill=BLUE, anchor='rs')
    outdir = os.path.join(OUT, 'draw')
    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, f'{name}_ring.png')
    cv.save(out)
    print(f'{name}: {len(words)} words agree; {nrows} rows, {R} phases -> {os.path.relpath(out, ROOT)}')
    for t in heads:
        print('  ' + t)


if __name__ == '__main__':
    main()
