"""grid_net_wide4l.py -- one bolt-on of a wide ring as its twinned
networks on a grid (Erik, 2026-11-25): every t-gate at a row-column position, so it can be named, "t-gate R3C4".

Columns are the BDD's levels, col 1 next to the clock, the last column the output's; rows are t-gate rows, a switch on one row and its
twin (the same control line two nodes later) on the next. The y network takes the first rows, the -y network the rows after it, so
each position is one dual-rail t-gate of the bolt-on: its true rail is drawn (from L1), and its complement rail, the same switch
between the C rails from L3, is "the complement rail of R3C4". A bolt-on at node k makes its output at node k; its switches read
their control lines at node k-1 and its twins at node k+1 (Erik: symmetric, so mirrored it is the inverse). L1 is a bus along the top of each network; the wires between columns run in channels,
PC-board style; an edge that skips a level crosses the columns between on an empty row.

    from grid_net_wide4l import draw_grid; draw_grid(ring, v, out, sub_text=..., drawn_as=..., timing=False)
    (net_all_wide4l.py draws every bolt-on of a ring and writes the position lists.)

Checked: every drawn t-gate is a PASS of the subcircuit as written (T rails), every T-rail PASS there is drawn, and each position
is matched to its true-rail and complement-rail PASS instances, returned for the position list.
"""
import json
import os
import re
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from draw4l import Canvas, GREY, SAND, SAND2  # noqa: E402
from gates4l import BLUE, TP  # noqa: E402
from draw_wide4l import expr  # noqa: E402
from schem_wide4l import route_channel  # noqa: E402

RP = 22                     # row pitch
CM = 34                     # a channel's left margin (room for node names)


def short(s):
    return s.replace('new_', '').rstrip('_')


def place(nodes, root, depth, D, dead):
    """Rows for one network. Returns cols {node: column}, slots {node: [(row of the switch, child, literal)]}, dot {node: y in
    rows}, through {(net, column): row}, nrows. Rows count from 1; a slot is two rows (switch, twin)."""
    col = {i: D - depth[i] for i in nodes}
    live = {i: [(c, lit) for c, lit in ((nodes[i][2], 1), (nodes[i][1], 0)) if c != ('T', dead)] for i in nodes}
    slots, dot = {}, {}
    used = {c: set() for c in range(1, D + 1)}
    yrow = lambda r: r + 0.5                                              # noqa: E731  slot center (between r and r+1), in rows
    for c in range(D, 0, -1):
        ids = [i for i in nodes if col[i] == c]
        want = {}
        for i in ids:
            ps = [yrow(r) for j in slots for (r, ch, lit) in slots[j] if ch == ('N', i)]
            want[i] = sum(ps) / len(ps) if ps else 1.0
        cur = 1
        for i in sorted(ids, key=lambda i: (want[i], i)):
            n = 2 * len(live[i])
            start = max(cur, int(round(want[i] - n / 2 + 0.5)))
            slots[i] = [(start + 2 * s, ch, lit) for s, (ch, lit) in enumerate(live[i])]
            used[c] |= set(range(start, start + n))
            dot[i] = (yrow(slots[i][0][0]) + yrow(slots[i][-1][0])) / 2    # its slot's center, or midway between its two
            cur = start + n + 1
    # a node's two slots: the one whose wire goes higher on top (the clock's bus is at the top)
    for i in nodes:
        if len(slots[i]) == 2:
            ty = lambda ch: 0 if ch[0] == 'T' else dot[ch[1]]             # noqa: E731
            a, b = slots[i]
            if ty(a[1]) > ty(b[1]):
                slots[i] = [(a[0], b[1], b[2]), (b[0], a[1], a[2])]
    # wires passing through columns: an empty row each, nearest the wire's ends
    through = {}
    for i in nodes:
        for r, ch, lit in slots[i]:
            if ch[0] != 'N':
                continue
            for m in range(col[ch[1]] + 1, col[i]):
                if (ch[1], m) in through:
                    continue
                target = (dot[ch[1]] + yrow(r)) / 2
                free = [q for q in range(1, 200) if q not in used[m]]
                q = min(free, key=lambda q: (abs(q - target), q))
                used[m].add(q)
                through[(ch[1], m)] = q
    nrows = max(max(u) for u in used.values() if u)
    return col, slots, dot, through, nrows


def draw_grid(ring, v, out, timing=False, sub_text=None, drawn_as=None):
    a = SimpleNamespace(name=ring.name, K=ring.K)
    g = ring.gates[v]
    names = [short(x) for x in g['fi']]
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
    text_ = (sub_text or g['text']).replace('\r', '')
    xp = [ln.split() for ln in text_.splitlines() if ln.startswith('XP')]
    probe = Canvas(10, 10)
    BW = max(72, max(probe.tw('-' + n + ' @k+1', probe.fs) for n in names) + 12)
    CWc = BW + 60                                                           # a column: stubs, box, stubs

    nets = [('f', 0, 'y'), ('n', 1, '-y')]
    P_ = []                                                                 # per network: its placement and channels
    row0 = 0
    for kind, dead, yname in nets:
        col, slots, dot, through, nrows = place(nodes, root, depth, D, dead)
        P_.append(dict(kind=kind, dead=dead, yname=yname, col=col, slots=slots, dot=dot, through=through, nrows=nrows, row0=row0))
        row0 += nrows
    # channels (y in rows, relative to the network's first row; the bus at row 0)
    for p in P_:
        col, slots, dot, through = p['col'], p['slots'], p['dot'], p['through']
        p['ch'] = {}
        for m in range(1, D + 1):
            nets_ = {}
            for i in nodes:
                for r, ch, lit in slots[i]:
                    if col[i] != m:
                        continue
                    key = 'L1' if ch[0] == 'T' else ch[1]
                    nets_.setdefault(key, [None, []])[1].append(r + 0.5)
            for (j, mm), q in through.items():
                if mm == m:
                    nets_.setdefault(j, [None, []])[1].append(float(q))
            for key in nets_:
                if key == 'L1':
                    nets_[key][0] = 0.0
                elif col[key] == m - 1:
                    nets_[key][0] = dot[key]
                else:
                    nets_[key][0] = float(through[(key, m - 1)])
            sc = {k: (yl * RP, [y * RP for y in yrs]) for k, (yl, yrs) in nets_.items()}
            p['ch'][m] = (nets_, route_channel(sc))
    ntr = {m: max(p['ch'][m][1][1] for p in P_) for m in range(1, D + 1)}
    # x: [row labels] channel 1, col 1, channel 2, col 2 ... col D, output
    XL0 = 90
    xch, xcol = {}, {}
    x = XL0
    for m in range(1, D + 1):
        xch[m] = x
        x += CM + ntr[m] * TP + 14
        xcol[m] = x
        x += CWc
    xend = x
    W = max(xend + 200, 1100)
    top = 168
    PANEL_GAP = 70
    ys = []
    y = top + 40
    for p in P_:
        p['y0'] = y + 44                                                    # the bus
        y = p['y0'] + (p['nrows'] + 1) * RP + 24
        ys.append(y)
        y += PANEL_GAP
    H = y + (360 if timing else 10)
    nT = sum(1 for ln in xp if re.fullmatch(r'(n?yoT|m[fn]\d+T)', ln[1]))
    sop_ = expr(g['tt'], names)
    sop_ = sop_ if len(sop_) <= 120 else f'a sum of {sop_.count("+") + 1} products'
    heads = [(30, f'{short(v)}: one bolt-on of W4_{a.name.upper()}_K{a.K} on a t-gate grid, {g["tg"]} t-gates', 'ft', 'black'),
             (52, f'{short(v)} = {sop_}  (a BDD over {", ".join(names)})', 'fs', 'black'),
             (70, f'each position is a dual-rail t-gate ({nT} positions): its true rail is drawn, from clock L1; its complement '
                  f'rail switches the C rails the same way, from L3 ("the complement rail of R3C2")', 'fs', 'black'),
             (88, "a bolt-on at node k makes its output at node k: each switch reads its control line at node k-1 (black); its twin, "
                  "on the row below and in parallel, reads the same line at node k+1 (blue); mirrored (k-1 and k+1 exchanged), the "
                  "same bolt-on is its inverse, returning the output to rest", 'fs', 'black'),
             (106, "a t-gate is named by its row and column, e.g. t-gate R3C2; edges to the other terminal are left out; every node "
                   "the clock reaches falls with it, one of each pair conducting through the clock's whole pulse; a dot joins wires",
              'fs', GREY)]
    if drawn_as:
        heads.append((128, f'drawn in the schematic as  {drawn_as}', 'fb', BLUE))
    W = max(W, max(probe.tw(t, getattr(probe, f)) for _, t, f, _ in heads) + 50)
    cv = Canvas(W, H)
    for yy, t, f, fill in heads:
        cv.text(20, yy, t, font=getattr(cv, f), fill=fill)
    drawn, where = set(), {}

    def tbox(xc, yy, lit, cp):
        col_ = 'black' if cp == 'i' else BLUE
        cv.poly([(xc - BW / 2, yy - 8), (xc + BW / 2, yy - 8), (xc + BW / 2, yy + 8), (xc - BW / 2, yy + 8)], 1.4, fill=col_)
        cv.text(xc, yy + 4, lit + (' @k-1' if cp == 'i' else ' @k+1'), font=cv.fs, anchor='ms', fill=col_)

    panels = []                     # each network's region, for gallery_wide4l.py (written beside the picture)
    for pi, p in enumerate(P_):
        kind, dead, yname = p['kind'], p['dead'], p['yname']
        y0 = p['y0']
        Yr = lambda r: y0 + r * RP                                          # noqa: E731  row r's center; the bus is row 0
        cv.rect(20, y0 - 50, W - 20, ys[pi], SAND if pi == 0 else SAND2)
        panels.append(dict(network=yname, box=[20, round(y0 - 50), round(W - 20), round(ys[pi])]))
        for m in range(1, D + 1):
            cv.text(xcol[m] + CWc / 2, y0 - 10, f'col {m}', font=cv.fb, anchor='ms')
        cv.text(30, y0 - 32, f'the {yname} network: {yname}T is driven from L1 iff ' + ('f' if kind == 'f' else 'not f'), font=cv.fb)
        for r in range(1, p['nrows'] + 1):
            cv.text(XL0 - 14, Yr(r) + 4, f'row {p["row0"] + r}', font=cv.fs, anchor='rs', fill=GREY)
        cv.line([(xch[1] + 6, y0), (xend - CWc / 2, y0)], 3)
        cv.text(xch[1], y0 + 5, 'L1', font=cv.fb, anchor='rs')
        net_name = lambda i, r_='T': (('yo' if kind == 'f' else 'nyo') + r_) if i == root[1] else f'm{kind}{i}{r_}'  # noqa: E731
        # channels
        for m in range(1, D + 1):
            nets_, (trk, n_) = p['ch'][m]
            xa = xcol[m - 1] + CWc if m > 1 else xch[1]
            xb = xcol[m]
            xt = lambda t: xch[m] + CM + t * TP                             # noqa: E731
            for key, (yl, yrs) in nets_.items():
                ylp, yrp = Yr(yl), [Yr(q) for q in yrs]
                t = trk[key]
                if t is None:
                    cv.line([(xa, ylp), (xb, ylp)], 1.6)
                    continue
                if isinstance(t, tuple):
                    tl, tr_, ym = t
                    ymp = y0 + ym
                    cv.line([(xa, ylp), (xt(tl), ylp), (xt(tl), ymp), (xt(tr_), ymp)], 1.6)
                    ylp, t = ymp, tr_
                elif key != 'L1':
                    cv.line([(xa, ylp), (xt(t), ylp)], 1.6)
                x_ = xt(t)
                lo, hi = min([ylp] + yrp), max([ylp] + yrp)
                cv.line([(x_, lo), (x_, hi)], 1.6)
                for q in yrp:
                    cv.line([(x_, q), (xb, q)], 1.6)
                for yy in set([round(ylp, 1)] + [round(q, 1) for q in yrp]):
                    nseg = sum(1 for q in [ylp] + yrp if abs(q - yy) < 0.2) + (yy > lo + 0.2) + (yy < hi - 0.2)
                    if nseg >= 3 or (key == 'L1' and abs(yy - y0) < 0.2):
                        cv.circle(x_, yy, 3.2, True)
        # wires passing through columns
        for (j, m), q in p['through'].items():
            cv.line([(xcol[m], Yr(q)), (xcol[m] + CWc, Yr(q))], 1.6)
        # t-gates, nodes
        for i in nodes:
            m = p['col'][i]
            xl, xr = xcol[m], xcol[m] + CWc
            xc = (xl + xr) / 2
            for r, ch, lit in p['slots'][i]:
                ltxt = ('' if lit else '-') + names[nodes[i][0]]
                ys_ = Yr(r + 0.5)
                cv.line([(xl, ys_), (xl + 14, ys_)], 1.6)
                cv.line([(xr - 14, ys_), (xr, ys_)], 1.6)
                for dr, cp in ((0, 'i'), (1, 'q')):
                    yy = Yr(r + dr)                                 # the switch on row r, its twin on row r+1
                    cv.line([(xl + 14, ys_), (xl + 14, yy), (xc - BW / 2, yy)], 1.4)
                    cv.line([(xc + BW / 2, yy), (xr - 14, yy), (xr - 14, ys_)], 1.4)
                    tbox(xc, yy, ltxt, cp)
                    j = names.index(names[nodes[i][0]])
                    gate = f'{"" if lit else "n"}f{j}{cp}T'
                    src = 'L1' if ch[0] == 'T' else net_name(ch[1])
                    drawn.add((net_name(i), gate, gate[:-1] + 'C', src))
                    where[(net_name(i), gate, src)] = (p['row0'] + r + dr, m)
            yd = Yr(p['dot'][i])
            if len(p['slots'][i]) == 2:
                cv.line([(xr, Yr(p['slots'][i][0][0] + 0.5)), (xr, Yr(p['slots'][i][1][0] + 0.5))], 1.6)
            cv.circle(xr, yd, 4, True)
            if i != root[1]:
                cv.text(xr + 4, yd - 4, f'm{kind}{i}', font=cv.fs, fill=GREY)
            else:
                cv.line([(xr, yd), (xr + 60, yd)], 2.4)
                cv.text(xr + 66, yd + 5, yname + 'T  (node k)', font=cv.fb)
    want = {(ln[1], ln[2], ln[3], ln[4]) for ln in xp if re.fullmatch(r'(n?yoT|m[fn]\d+T)', ln[1])}
    if drawn != want:
        raise SystemExit(f'{short(v)}: drawing and netlist differ: drawn not in netlist {sorted(drawn - want)[:4]}, '
                         f'netlist not drawn {sorted(want - drawn)[:4]}')
    # positions: each T-rail PASS and its C-rail twin (the same nets with C for T)
    posl = []
    for ln in xp:
        nm, d, gT, gC, s_ = ln[:5]
        if not d.endswith('T') and d not in ('L1', 'L3'):
            continue
        key = (d, gT, s_)
        if key in where:
            r, c = where[key]
            dC = d[:-1] + 'C'
            sC = 'L3' if s_ == 'L1' else s_[:-1] + 'C'
            cl = next(x for x in xp if (x[1], x[2], x[3], x[4]) == (dC, gT, gC, sC))
            posl.append((r, c, nm, cl[0], d, gT, s_))
    assert len(posl) == len(want)
    if timing:
        timing_strip(cv, ys[-1] + PANEL_GAP)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cv.save(out)
    with open(out[:-4] + '.panels.json', 'w') as f:
        json.dump(panels, f)
    return sorted(posl)


def timing_strip(cv, ty):
    cv.text(20, ty, "timing (ticks; a node j's pulse ramps up in tick j, is high in tick j+1, ramps down in tick j+2):", font=cv.fb)
    t0x, tick = 200, 110
    rows = [('control x, node k-1 (switch)', 0, 'black'), ("y's clock, node k", 1, 'black'), ('control x, node k+1 (twin)', 2, BLUE)]
    for r_, (lab, j, col) in enumerate(rows):
        yb = ty + 60 + r_ * 70
        cv.text(t0x - 12, yb - 8, lab, font=cv.fs, anchor='rs', fill=col)
        pts = [(t0x, yb), (t0x + j * tick, yb), (t0x + (j + 1) * tick, yb - 36), (t0x + (j + 2) * tick, yb - 36),
               (t0x + (j + 3) * tick, yb), (t0x + 6 * tick, yb)]
        cv.line(pts, 2, col)
    for t in range(7):
        cv.line([(t0x + t * tick, ty + 14), (t0x + t * tick, ty + 222)], 1, '#bbbbbb')
        if t < 6:
            cv.text(t0x + (t + 0.5) * tick, ty + 238, f'tick k{t - 1:+d}' if t != 1 else 'tick k', font=cv.fs, anchor='ms', fill=GREY)
    yb = ty + 300
    cv.line([(t0x + 1 * tick, yb), (t0x + 4 * tick, yb)], 3)
    cv.text(t0x + 2.5 * tick, yb + 16, "y's clock moves (rise, high, fall): the pair must conduct through all three ticks", font=cv.fs, anchor='ms')
    cv.line([(t0x + 1 * tick, yb - 18), (t0x + 2 * tick, yb - 18)], 2)
    cv.line([(t0x + 3 * tick, yb - 18), (t0x + 4 * tick, yb - 18)], 2, BLUE)
    cv.text(t0x + 1.5 * tick, yb - 24, 'switch carries the rise', font=cv.fs, anchor='ms')
    cv.text(t0x + 3.5 * tick, yb - 24, 'twin carries the fall', font=cv.fs, anchor='ms', fill=BLUE)
    cv.text(t0x + 2.5 * tick, yb - 24, 'hand-over, clock flat', font=cv.fs, anchor='ms', fill=GREY)
