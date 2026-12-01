"""draw_net_wide4l.py -- one gate of the wide-gate ring as its twinned networks (T rails; the C
rails are the same from L3), with a timing strip: the gate's clock and the two copies of a control line that drive a switch and its twin.

    python draw/draw_net_wide4l.py [GATE] [--name ti74181 --K 5]   ->  out/draw/W4_<NAME>_K<K>_<GATE>_net.png

Drawn from the gate's BDD, the same data its subcircuit is written from, and checked against the subcircuit text: every PASS drawn is
in the netlist and every T-rail PASS of the netlist is drawn.
"""
import argparse
import os
import re
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import OUT  # noqa: E402
from synth_wide4l import WRing  # noqa: E402
from draw4l import Canvas, GREY, SAND, SAND2  # noqa: E402
from gates4l import BLUE  # noqa: E402
from draw_wide4l import expr  # noqa: E402

ES, TW = 30, 11                             # edge offset at a node, twin offset


def draw_net(ring, v, out, timing=True, sub_text=None, drawn_as=None):
    """Gate v of the ring as its twinned networks, to out. sub_text: its subcircuit as the bench file has it (checked against
    the drawing; default the text synth_wide4l writes); drawn_as: the formula the schematic draws for it, for the header."""
    a = SimpleNamespace(name=ring.name, K=ring.K)
    g = ring.gates[v]
    fi = g['fi']
    short = lambda s: s.replace('new_', '').rstrip('_')                   # noqa: E731
    names = [short(x) for x in fi]
    root, nodes = g['root'], g['nodes']
    depth = {root[1]: 0}
    changed = True
    while changed:
        changed = False
        for i, (x, lo, hi) in nodes.items():
            if i in depth:
                for c in (lo, hi):
                    if c[0] == 'N' and depth.get(c[1], -1) < depth[i] + 1:
                        depth[c[1]] = depth[i] + 1
                        changed = True
    D = max(depth.values()) + 1
    # every BDD node on a row of its own (root first, then by depth, each depth ordered by its parents' rows), so that no wire runs
    # along a row through another node; every edge to a node gets its own vertical lane in the gap left of its switch pair
    row = {root[1]: 0}
    for d in range(1, D):
        ids = [i for i in nodes if depth[i] == d]
        par = {i: [row[j] for j, (x, lo, hi) in nodes.items() if j in row and ('N', i) in (lo, hi)] for i in ids}
        for i in sorted(ids, key=lambda i: (sum(par[i]) / len(par[i]) if par[i] else 0, i)):
            row[i] = len(row)
    text_pass = {tuple(ln.split()[1:5]) for ln in (sub_text or g['text']).splitlines() if ln.startswith('XP')}
    probe = Canvas(10, 10)
    BW = max(72, max(probe.tw(('-' + n) + ' @k+2', probe.fs) for n in names) + 12)   # switch box width
    SW, NSR, LP = BW + 118, 112, 8                                # switch pair span, row pitch, lane pitch
    nlane = {d: sum(1 for i in nodes if depth[i] == d for c in nodes[i][1:] if c[0] == 'N') for d in range(D)}
    gapw = {d: 24 + LP * nlane[d] for d in range(D)}
    XR = 0
    Xd = {0: XR}
    for d in range(1, D):
        Xd[d] = Xd[d - 1] - SW - gapw[d - 1]
    XLrel = Xd[D - 1] - SW - gapw[D - 1] - 10
    XL = 80
    shift = XL - XLrel
    X = lambda i: Xd[depth[i]] + shift                                    # noqa: E731

    nets = [('f', 0, 'y'), ('n', 1, '-y')]
    panel_h = len(nodes) * NSR + 30
    W = max(X(root[1]) + 260, 1000)
    top = 128
    H = top + 2 * (panel_h + 60) + (350 if timing else 10)
    cv = Canvas(W, H)
    cv.text(20, 30, f'{short(v)}: one gate of W4_{a.name.upper()}_K{a.K} as its twinned networks, {g["tg"]} t-gates', font=cv.ft)
    sop_ = expr(g['tt'], names)
    sop_ = sop_ if len(sop_) <= 120 else f'a sum of {sop_.count("+") + 1} products'
    cv.text(20, 52, f'{short(v)} = {sop_}  (a BDD over {", ".join(names)}); T rails drawn, from clock L1; the C rails are the '
                    f'same from L3 ({g["tg"] // 2} more t-gates)', font=cv.fs)
    cv.text(20, 70, "each switch is a t-gate driven by its control line's copy on node k (black, the phase's inputs); its twin, in parallel, "
                    "by the same line's copy on node k+2 (blue)", font=cv.fs)
    if drawn_as:
        cv.text(20, 106, f'drawn in the schematic as  {drawn_as}', font=cv.fb, fill=BLUE)
    cv.text(20, 88, 'edges to the other terminal are left out; a node the clock cannot reach stays at rest; every node the clock reaches '
                    "falls with it, because one of each pair conducts through the clock's whole pulse; a dot joins wires", font=cv.fs, fill=GREY)
    drawn = set()

    def switch(x1, x2, y, lit, src, dst):
        """a switch and its twin in parallel between x1 (source side) and x2, on row y"""
        neg = lit.startswith('-')
        j = names.index(lit.lstrip('-'))
        xm = (x1 + x2) / 2
        cv.line([(x1, y), (x1 + 14, y)], 1.6)
        cv.line([(x2 - 14, y), (x2, y)], 1.6)
        for dy, col, cp in ((-TW, 'black', 'i'), (TW, BLUE, 'q')):
            yy = y + dy
            cv.line([(x1 + 14, y), (x1 + 14, yy), (xm - BW / 2, yy)], 1.4)
            cv.line([(xm + BW / 2, yy), (x2 - 14, yy), (x2 - 14, y)], 1.4)
            cv.poly([(xm - BW / 2, yy - 8), (xm + BW / 2, yy - 8), (xm + BW / 2, yy + 8), (xm - BW / 2, yy + 8)], 1.4, fill=col)
            cv.text(xm, yy + 4, lit + (' @k' if cp == 'i' else ' @k+2'), font=cv.fs, anchor='ms', fill=col)
            gate = f'{"n" if neg else ""}f{j}{cp}T'
            drawn.add((dst, gate, gate[:-1] + 'C', src))
    for p, (kind, dead, yname) in enumerate(nets):
        y0 = top + 30 + p * (panel_h + 60)
        cv.rect(20, y0 - 30, W - 20, y0 + panel_h - 20, SAND if p == 0 else SAND2)
        cv.text(30, y0 - 12, f'the {yname} network: {yname}T is driven from L1 iff ' + ('f' if kind == 'f' else 'not f'), font=cv.fb)
        Yn = {i: y0 + 50 + row[i] * NSR for i in nodes}
        cv.line([(XL, y0 - 4), (XL, y0 + panel_h - 40)], 3)
        cv.text(XL - 8, y0 + 4, 'L1', font=cv.fb, anchor='rs')
        net_name = lambda i, r='T': (('yo' if kind == 'f' else 'nyo') + r) if i == root[1] else f'm{kind}{i}{r}'  # noqa: E731
        lanes = {d: 0 for d in range(D)}
        entries = {}                                                # child -> x of each lane that reaches its row
        for i in sorted(nodes, key=lambda i: row[i]):
            x, y = X(i), Yn[i]
            cv.circle(x, y, 4, True)
            if i != root[1]:
                ny = y + 4 if sum(c != ('T', dead) for c in nodes[i][1:]) == 2 else y + 26   # clear of its switches' stubs
                cv.text(x - 6, ny, f'm{kind}{i}', font=cv.fs, fill=GREY, anchor='rs')
            var, lo, hi = nodes[i]
            edges = [(c, ('' if c is hi else '-') + names[var]) for c in (hi, lo) if c != ('T', dead)]
            offs = [0] if len(edges) == 1 else [-ES, ES]
            if len(edges) == 2:
                cv.line([(x, y - ES), (x, y + ES)], 1.6)
            for (c, lit), off in sorted(zip(edges, offs), key=lambda e: Yn[e[0][0][1]] if e[0][0][0] == 'N' else -1):
                ye = y + off
                x1 = x - SW
                src = 'L1' if c[0] == 'T' else net_name(c[1])
                switch(x1, x, ye, lit, src, net_name(i))
                if c[0] == 'T':                                     # straight to the clock: its height is clear of every row
                    cv.line([(XL, ye), (x1, ye)], 1.6)
                    cv.circle(XL, ye, 3.5, True)
                else:
                    xv = x1 - 12 - LP * lanes[depth[i]]
                    lanes[depth[i]] += 1
                    yc = Yn[c[1]]
                    cv.line([(x1, ye), (xv, ye), (xv, yc)], 1.6)
                    entries.setdefault(c[1], []).append(xv)
        for c, xs in entries.items():                               # each node's row, from its farthest lane in to the node
            cv.line([(max(xs), Yn[c]), (X(c), Yn[c])], 1.6)
            for xv in xs:
                if xv != max(xs):
                    cv.circle(xv, Yn[c], 3.5, True)
        if root[1] in nodes:
            cv.line([(X(root[1]), Yn[root[1]]), (X(root[1]) + 60, Yn[root[1]])], 2.4)
            cv.text(X(root[1]) + 66, Yn[root[1]] + 5, (yname + 'T') + '  (node k+1)', font=cv.fb)
    want = {p for p in text_pass if p[0].endswith('T') and not p[0].startswith(('mfC', 'mnC'))
            and re.fullmatch(r'(n?yoT|m[fn]\d+T)', p[0])}
    if drawn != want:
        raise SystemExit(f'drawing and netlist differ: drawn not in netlist {sorted(drawn - want)[:4]}, netlist not drawn {sorted(want - drawn)[:4]}')

    if not timing:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        cv.save(out)
        return len(drawn)
    # the timing strip: node j ramps up in tick j, is high in tick j+1, ramps down in tick j+2 (gen4l: high at ticks j+1 to j+2)
    ty = top + 2 * (panel_h + 60) + 20
    cv.text(20, ty, 'timing (ticks; a node j\'s pulse ramps up in tick j, is high in tick j+1, ramps down in tick j+2):', font=cv.fb)
    t0x, tick = 200, 110
    rows = [('control x, node k (switch)', 0, 'black'), ('y\'s clock, node k+1', 1, 'black'), ('control x, node k+2 (twin)', 2, BLUE)]
    for r_, (lab, j, col) in enumerate(rows):
        yb = ty + 60 + r_ * 70
        cv.text(t0x - 12, yb - 8, lab, font=cv.fs, anchor='rs', fill=col)
        pts = [(t0x, yb), (t0x + j * tick, yb), (t0x + (j + 1) * tick, yb - 36), (t0x + (j + 2) * tick, yb - 36),
               (t0x + (j + 3) * tick, yb), (t0x + 6 * tick, yb)]
        cv.line(pts, 2, col)
    for t in range(7):
        cv.line([(t0x + t * tick, ty + 14), (t0x + t * tick, ty + 222)], 1, '#bbbbbb')
        if t < 6:
            cv.text(t0x + (t + 0.5) * tick, ty + 238, f'tick k+{t}' if t else 'tick k', font=cv.fs, anchor='ms', fill=GREY)
    yb = ty + 300
    cv.line([(t0x + 1 * tick, yb), (t0x + 4 * tick, yb)], 3)
    cv.text(t0x + 2.5 * tick, yb + 16, 'y\'s clock moves (rise, high, fall): the pair must conduct through all three ticks', font=cv.fs, anchor='ms')
    cv.line([(t0x + 1 * tick, yb - 18), (t0x + 2 * tick, yb - 18)], 2)
    cv.line([(t0x + 3 * tick, yb - 18), (t0x + 4 * tick, yb - 18)], 2, BLUE)
    cv.text(t0x + 1.5 * tick, yb - 24, 'switch carries the rise', font=cv.fs, anchor='ms')
    cv.text(t0x + 3.5 * tick, yb - 24, 'twin carries the fall', font=cv.fs, anchor='ms', fill=BLUE)
    cv.text(t0x + 2.5 * tick, yb - 24, 'hand-over, clock flat', font=cv.fs, anchor='ms', fill=GREY)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cv.save(out)
    return len(drawn)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('gate', nargs='?', default='n25')
    ap.add_argument('--name', default='ti74181')
    ap.add_argument('--K', type=int, default=5)
    a = ap.parse_args()
    ring = WRing(a.name, a.K)
    v = next(x for x in ring.gates if x.replace('new_', '').rstrip('_') == a.gate or x == a.gate)
    short = v.replace('new_', '').rstrip('_')
    out = os.path.join(OUT, 'draw', f'W4_{a.name.upper()}_K{a.K}_{short}_net.png')
    n = draw_net(ring, v, out)
    print(f"{short}: {n} T-rail t-gates drawn = the netlist's; -> {os.path.relpath(out, ROOT)}")


if __name__ == '__main__':
    main()
