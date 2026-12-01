"""draw_bolton.py -- bolt-ons drawn at the t-gate level, in Erik's style
(draw/draw_plugin4l.py, which this generalizes): one column per phase, each 4LAL line drawn as
its 2LAL lines (x and -x), each a row of bit cells (R1 box from the phase's clock to the node, controlled from the left; R2 box,
controlled from the right). A bolt-on at node k sits in column k: its network from the clock in R1's position, controlled by the
node k-1 copies (blue, from the left); its twin in R2's position, controlled by the node k+1 copies (orange, from the right); bridges
(green) join each internal node to its twin. The output is carried (continues as a line), floats, or recovers a line's last node.

    python draw/draw_bolton.py          ->  lib/drawings/BO_*.png

Every drawing is checked first against the bolt-on's subcircuit in 4Lb.cir: every network t-gate drawn (T rail) is in the netlist, and
every T-rail t-gate of that polarity's network is drawn.
"""
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import LIB  # noqa: E402
from draw4l import Canvas, GREY, SAND  # noqa: E402
import gen_bolton as gb  # noqa: E402

CW = 250
BW, BH = 16, 36
BAND = 168
LW, GAP, STEP = 44, 60, 64
KBLUE, TWIN, BRIDGE = '#1f5fbf', '#c05a00', '#2a8a2a'
MINUS = '−'
PHI = 'φ'


def conv(f, base):
    """gen_bolton's formula -> the drawing tree, junctions named exactly as gen_bolton.network names them."""
    cnt = [0]

    def new():
        cnt[0] += 1
        return f'{base}_m{cnt[0]}'

    def c(f):
        if f[0] == 'L':
            return ('L', ('n' if f[2] else '') + f[1])
        if f[0] == 'O':
            return ('P', [c(k) for k in f[1]])
        kids, names = [], []
        for i, k in enumerate(f[1]):
            nm = new() if i < len(f[1]) - 1 else None
            kids.append(c(k))
            if nm:
                names.append(nm)
        return ('S', kids, names)
    return c(f)


def size(t):
    if t[0] == 'L':
        return LW, STEP
    ws, hs = zip(*(size(k) for k in t[1]))
    return (max(ws), sum(hs)) if t[0] == 'S' else (sum(ws) + GAP * (len(ws) - 1), max(hs))


def disp(v):
    return (MINUS + v[1:]) if v.startswith('n') else v


def sub(v, rename):
    """a drawn line name under the bolt-on's input renaming (bolt input -> the column's line), keeping the negation"""
    neg, x = (True, v[1:]) if v.startswith('n') and v[1:] in rename else (False, v)
    return ('n' if neg else '') + rename.get(x, x)


class Panel:
    def __init__(self, cv, px, py, rows, cb, tree, outbase, outline, mode, rename):
        """rows: [(drawn line, first column, last column)]; cb: the bolt-on's column (node k); outbase: 'y' or 'ny' (the bolt-on's
        output wire); outline: the drawn name of the output's line; mode: carry, float or recover; rename: bolt input -> line."""
        self.cv, self.px, self.py, self.rows, self.cb, self.tree = cv, px, py, rows, cb, tree
        self.outbase, self.outline, self.mode, self.rename = outbase, outline, mode, rename
        self.drawn, self.entries, self.junc = set(), [], {}

    def X(self, c):
        return self.px + 130 + c * CW

    def arrow(self, x1, y1, x2, y2, col='black', w=1.4):
        cv = self.cv
        cv.line([(x1, y1), (x2, y2)], w, col)
        a = math.atan2(y2 - y1, x2 - x1)
        L_, s = 9, 0.42
        cv.poly([(x2, y2), (x2 - L_ * math.cos(a - s), y2 - L_ * math.sin(a - s)), (x2 - L_ * math.cos(a + s), y2 - L_ * math.sin(a + s))],
                1, col, face=col)

    def box(self, x, ym):
        self.cv.poly([(x - BW / 2, ym - BH / 2), (x + BW / 2, ym - BH / 2), (x + BW / 2, ym + BH / 2), (x - BW / 2, ym + BH / 2)], 1.5)

    def clock_label(self, x, y, c):
        self.cv.text(x, y, f'{PHI}{c % 4}', font=self.cv.fs, anchor='ms', fill=GREY)

    def bitcell(self, c, ytop, yn, ybot, left, right, r1=True, r2=True):
        cv, x = self.cv, self.X(c)
        r1y, r2y = (ytop + yn) / 2, (yn + ybot) / 2
        cv.line([(x, ytop if r1 else yn), (x, yn), (x, ybot if r2 else yn)], 1.5)
        if r1:
            self.box(x, r1y)
            self.clock_label(x, ytop - 4, c)
            if left is not None:
                self.arrow(left[0], left[1], x - BW / 2, r1y)
        if r2:
            self.box(x, r2y)
            self.clock_label(x, ybot + 14, c)
            if right is not None:
                self.arrow(right[0], right[1], x + BW / 2, r2y)

    def node(self, x, y, label, col='black', font=None):
        self.cv.circle(x, y, 4, True)
        self.cv.text(x - 10, y - 6, label, font=font or self.cv.f, anchor='rs', fill=col)

    def net(self, t, xc, t0, y0, sgn, cs, os_, twin):
        Y = lambda u: y0 + sgn * u                                                  # noqa: E731
        w, h = size(t)
        cb = self.cb
        if t[0] == 'L':
            v = sub(t[1], self.rename)
            cv = self.cv
            cv.line([(xc, Y(t0)), (xc, Y(t0 + h))], 1.5)
            ym = Y(t0 + h / 2)
            self.box(xc, ym)
            ctl = v + str(cb + 1 if twin else cb - 1)
            side = xc + BW / 2 if twin else xc - BW / 2
            self.entries.append((ctl, side, ym, xc, sgn))
            cv.text(side + (6 if twin else -6), ym - 5, disp(v) + str(cb + 1 if twin else cb - 1), font=cv.fs,
                    anchor='ls' if twin else 'rs', fill=TWIN if twin else KBLUE)
            self.drawn.add((os_, (t[1], 'q' if twin else 'p'), cs))
            return (xc, xc), (xc, xc)
        if t[0] == 'S':
            u, prev, first = t0, cs, None
            for i, k in enumerate(t[1]):
                nxt = t[2][i] if i < len(t[1]) - 1 else os_
                a, b = self.net(k, xc, u, y0, sgn, prev, nxt, twin)
                if first is None:
                    first = a
                if i > 0:
                    j = self.junc.setdefault((prev, twin), [Y(u), xc, xc])
                    j[1], j[2] = min(j[1], a[0]), max(j[2], a[1])
                if i < len(t[1]) - 1:
                    j = self.junc.setdefault((nxt, twin), [Y(u + size(k)[1]), xc, xc])
                    j[1], j[2] = min(j[1], b[0]), max(j[2], b[1])
                u += size(k)[1]
                prev = nxt
                last = b
            return first, last
        x = xc - w / 2
        cxs = []
        for k in t[1]:
            kw, kh = size(k)
            cx = x + kw / 2
            cxs.append(cx)
            self.net(k, cx, t0, y0, sgn, cs, os_, twin)
            if kh < h:
                self.cv.line([(cx, Y(t0 + kh)), (cx, Y(t0 + h))], 1.5)
            x += kw + GAP
        self.cv.line([(cxs[0], Y(t0)), (cxs[-1], Y(t0))], 1.5)
        self.cv.line([(cxs[0], Y(t0 + h)), (cxs[-1], Y(t0 + h))], 1.5)
        return (cxs[0], cxs[-1]), (cxs[0], cxs[-1])

    def height(self):
        return 60 + len(self.rows) * BAND + 30 + 2 * size(self.tree)[1] + 50

    def draw(self, title):
        cv, cb = self.cv, self.cb
        n = len(self.rows)
        W_, H_ = size(self.tree)
        top = self.py + 60
        yplug = top + n * BAND
        ytop_p, ym = yplug + 30, yplug + 30 + H_
        ybot_p = ym + H_
        bottom = ybot_p + 40
        xb = self.X(cb)
        cv.rect(xb - CW / 2 + 8, top - 30, xb + CW / 2 - 8, bottom, SAND)
        cv.text(self.px + 10, self.py + 18, title, font=cv.fb)
        for c in range(5):
            cv.text(self.X(c), top - 12, f'{PHI}{c % 4}' + ('  (bolt-on)' if c == cb else ''), font=cv.fb, anchor='ms')
        nodes = {}
        for i, (ln, c0, c1) in enumerate(self.rows):
            y0 = top + i * BAND
            ytop, yn, ybot = y0 + 22, y0 + 84, y0 + 146
            for c in range(c0, c1 + 1):
                nodes[(ln, c)] = (self.X(c), yn)
            for c in range(c0, c1 + 1):
                left = nodes.get((ln, c - 1), (self.X(0) - 105, yn) if c == 0 else None)
                right = nodes.get((ln, c + 1), (self.X(4) + 105, yn) if c == 4 else None)
                self.bitcell(c, ytop, yn, ybot, left, right, r1=(c > c0 or c0 == 0), r2=(c < c1 or c1 == 4))
            for c in range(c0, c1 + 1):
                self.node(*nodes[(ln, c)], f'{disp(ln)}{c}')
            if c0 > 0:
                cv.text(self.X(c0) - 30, yn + 26, f'born at node {c0} (the bolt-on before)', font=cv.fs, anchor='rs', fill=GREY)
            if c1 < 4:
                cv.text(self.X(c1) + 30, yn + 26, f'ends at node {c1}', font=cv.fs, anchor='ls', fill=GREY)
        self.net(self.tree, xb, 0, ytop_p, +1, 'phi', self.outbase, False)
        self.net(self.tree, xb, 0, ybot_p, -1, 'phi', self.outbase, True)
        cv.line([(xb, ytop_p - 8), (xb, ytop_p)], 1.5)
        cv.line([(xb, ybot_p), (xb, ybot_p + 8)], 1.5)
        self.clock_label(xb, ytop_p - 12, cb)
        self.clock_label(xb, ybot_p + 22, cb)
        cv.circle(xb, ym, 5, True)
        cv.text(xb - 10, ym - 6, disp(self.outline) + str(cb), font=cv.fb, anchor='rs')
        li = ri = 0
        for (name, twin), (y, xl, xr) in sorted(self.junc.items()):
            if twin:
                continue
            y2, xl2, xr2 = self.junc[(name, True)]
            if (xl + xr) / 2 <= xb:
                lx = xb - W_ / 2 - 22 - 12 * li
                li += 1
                cv.line([(xl, y), (lx, y), (lx, y2), (xl2, y2)], 1.8, BRIDGE)
                cv.text(lx - 4, (y + y2) / 2 + 4, 'bridge', font=cv.fs, anchor='rs', fill=BRIDGE)
            else:
                lx = xb + W_ / 2 + 22 + 12 * ri
                ri += 1
                cv.line([(xr, y), (lx, y), (lx, y2), (xr2, y2)], 1.8, BRIDGE)
                cv.text(lx + 4, (y + y2) / 2 + 4, 'bridge', font=cv.fs, anchor='ls', fill=BRIDGE)
            cv.circle(xl if (xl + xr) / 2 <= xb else xr, y, 3.5, True)
            cv.circle(xl2 if (xl + xr) / 2 <= xb else xr2, y2, 3.5, True)
            cv.text(xl - 6, y - 5, name.split('_')[-1], font=cv.fs, anchor='rs', fill=GREY)
        names = [ln for ln, _, _ in self.rows]
        for c, col, base, sgn in ((cb - 1, KBLUE, self.X(cb - 1) + 50, +1), (cb + 1, TWIN, self.X(cb + 1) - 50, -1)):
            for i, ln in enumerate(names):
                ctl = ln + str(c)
                lx = base + sgn * 14 * (len(names) - 1 - i)
                es = []
                for v, sd, y, bx, sg in self.entries:
                    if v != ctl:
                        continue
                    blk = [b for _, _, y2, b, _ in self.entries if y2 == y and (b - bx) * (lx - bx) > 0 and b != bx]
                    if blk:
                        near = min(blk, key=lambda b: abs(b - bx))
                        xm, yh = (near + bx) / 2, y - sg * (BH / 2 + 7)
                        es.append((yh, [(lx, yh), (xm, yh), (xm, y), (sd, y)]))
                    else:
                        es.append((y, [(lx, y), (sd, y)]))
                if not es:
                    continue
                assert (ln, c) in nodes, (ln, c, 'a tap where the line does not exist')
                nx, ny = nodes[(ln, c)]
                ylow = max(y for y, _ in es)
                cv.line([(nx, ny), (lx, ny), (lx, ylow)], 1.4, col)
                cv.circle(nx, ny, 4, True)
                for y, path in es:
                    cv.line(path[:-1], 1.4, col)
                    self.arrow(*path[-2], *path[-1], col)
                    if y != ylow:
                        cv.circle(lx, y, 3, True, col)
        ol = disp(self.outline)
        if self.mode == 'carry':
            xn = {cb: (xb, ym)}
            for c in range(cb + 1, 5):
                xn[c] = (self.X(c), ym)
            for c in range(cb + 1, 5):
                right = xn[c + 1] if c < 4 else (self.X(4) + 105, ym)
                self.bitcell(c, ytop_p, ym, ybot_p, xn[c - 1], right)
            for c in range(cb + 1, 5):
                self.node(*xn[c], f'{ol}{c}', font=cv.fb)
            cv.text(self.px + 10, bottom - 6, f'{ol} is born at node {cb} and carried', font=cv.fs, anchor='ls', fill=GREY)
        elif self.mode == 'float':
            cv.text(self.px + 10, bottom - 6, f'{ol} floats: observed, never read; its twins return it to rest', font=cv.fs, anchor='ls', fill=GREY)
        else:   # recover: the line exists up to node cb; its own setter (R1, from node cb-1) is parallel to the network
            xn = {c: (self.X(c), ym) for c in range(cb)}
            xn[cb] = (xb, ym)
            for c in range(cb):
                left = xn.get(c - 1, (self.X(0) - 105, ym))
                self.bitcell(c, ytop_p, ym, ybot_p, left, xn[c + 1])
            for c in range(cb):
                self.node(*xn[c], f'{ol}{c}', font=cv.fb)
            xs = xb - W_ / 2 - 70
            cv.line([(xs, ytop_p - 8), (xs, ym), (xb, ym)], 1.5)
            self.box(xs, (ytop_p + ym) / 2)
            self.clock_label(xs, ytop_p - 12, cb)
            self.arrow(*xn[cb - 1], xs - BW / 2, (ytop_p + ym) / 2)
            cv.text(self.px + 10, bottom - 6, f'{ol} ends at node {cb}: the bolt-on returns it to rest (no R2 there)', font=cv.fs,
                    anchor='ls', fill=GREY)
        return bottom


def check(bolt, outbase, drawn):
    """the drawn T-rail switches of one polarity's network against BO_<name> in 4Lb.cir"""
    text = open(os.path.join(LIB, '4Lb.cir'), newline='').read()
    body = re.search(rf'^\.SUBCKT BO_{bolt.name} .*?^\.ENDS BO_{bolt.name}', text, re.M | re.S).group(0)
    net = [n for n in bolt.nets if n[0] == outbase][0]
    mine = {outbase + 'T'} | {m + 'T' for m in net[3]}
    want = set()
    for ln in body.splitlines():
        t = ln.split()
        if t and t[0].startswith('XP') and t[1] in mine:
            want.add((t[1], t[2], t[4]))
    got = {(d + 'T', f'{g}{tap}T', 'CT' if s == 'phi' else s + 'T') for d, (g, tap), s in drawn}
    if got != want:
        raise SystemExit(f'BO_{bolt.name} {outbase}: drawing and netlist differ: drawn only {sorted(got - want)}, '
                         f'netlist only {sorted(want - got)}')
    return len(got)


def figure(fname, title, notes, panels):
    """panels: [(caption, Bolt, outbase, rows, cb, outline, mode, rename)], drawn two per row (y and -y side by side)."""
    PW = 130 + 4 * CW + 150
    built = []
    for cap, b, ob, rows, cb, outline, mode, rename in panels:
        f = [g for base, g, _, _ in b.nets if base == ob][0]
        built.append((cap, b, ob, Panel(None, 0, 0, rows, cb, conv(f, ob), ob, outline, mode, rename)))
    head = 40 + 18 * len(notes) + 20
    rowh = [max(p.height() for _, _, _, p in built[i:i + 2]) for i in range(0, len(built), 2)]
    cv = Canvas(2 * PW + 20, head + sum(rowh) + 40)
    cv.text(20, 28, title, font=cv.ft)
    for i, (s, grey) in enumerate(notes):
        cv.text(20, 50 + 18 * i, s, font=cv.f, fill=GREY if grey else 'black')
    y = head
    k = 0
    for i, (cap, b, ob, p) in enumerate(built):
        p.cv, p.px, p.py = cv, (i % 2) * (PW + 20), y
        p.draw(cap)
        k += check(b, ob, p.drawn)
        if i % 2 == 1:
            y += rowh[i // 2]
    out = os.path.join(LIB, 'drawings', fname)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cv.save(out)
    print(f'{k} network t-gates drawn (T rail) = 4Lb.cir\'s -> {os.path.relpath(out, ROOT)}')


def rows_for(f_lines, spans=None):
    """each 4LAL line the networks read, as its two 2LAL lines x and -x"""
    spans = spans or {}
    out = []
    for x in f_lines:
        s, e = spans.get(x, (0, 4))
        out += [(x, s, e), ('n' + x, s, e)]
    return out


def main():
    M = MINUS
    common = [('One column per phase; each 4LAL line drawn as its two 2LAL lines (x and ' + M + 'x), each a row of bit cells: R1 from '
               'the phase\'s clock, controlled from the left; R2 controlled from the right.', False),
              ('A bolt-on at node k (sand column): its network from ' + PHI + 'k in R1\'s place, controlled by the node k' + M + '1 copies '
               '(blue); its twin in R2\'s place, controlled by the node k+1 copies (orange); bridges (green) join internal nodes to their '
               'twins.', False),
              ('T electrical rail drawn; the C rail is the same from the complementary clock. Drawn from 4Lb.cir and checked against it. '
               'Crossing wires without a dot are not connected.', True)]
    for b, cap, rows_lines in ((gb.NOT, 'NOT', ['a']), (gb.AND2, 'AND2', ['a', 'b']), (gb.TOF['TOF'], 'Toffoli target', ['a', 'b', 't']),
                               (gb.AND3, 'AND3', ['a', 'b', 'c']), (gb.AND4, 'AND4', ['a', 'b', 'c', 'd']),     # batch 2
                               (gb.OR2, 'OR2', ['a', 'b']), (gb.OR3, 'OR3', ['a', 'b', 'c']), (gb.OR4, 'OR4', ['a', 'b', 'c', 'd'])):
        (y, f), = b.outs
        T = lambda g: gb.text(g).replace('-', M)                                    # noqa: E731
        figure(f'BO_{b.name}.png', f'Bolt-on {cap}: y = {T(f)}, drawn in a generic column, carried from node 1', common,
               [(f'(a)  y = {T(f)}', b, 'y', rows_for(rows_lines), 1, 'y', 'carry', {}),
                (f'(b)  {M}y = {T([g for base, g, _, _ in b.nets if base == "ny"][0])}', b, 'ny', rows_for(rows_lines), 1, 'ny', 'carry', {})])
    # CNOT as two XOR bolt-ons, exactly as UT_B4_CNOT's column: u born at node 2 (taps 1, 3); t ends at node 3 (taps 2, 4)
    x = gb.XOR
    (y, f), = x.outs
    figure('BO_CNOT.png', 'CNOT from two XOR bolt-ons, as in UT_B4_CNOT: the new target u = t XOR c is born at '
           'node 2; the old target t ends at node 3, recovered by u XOR c', common + [
               ('(a), (b): the bolt-on at node 2 reads t and c at nodes 1 and 3 and makes u (both its lines). (c), (d): the same bolt-on at '
                'node 3 reads u and c at nodes 2 and 4; its output is t\'s last node, which it returns to rest.', False)],
           [('(a)  u = t·' + M + 'c + ' + M + 't·c', x, 'y', rows_for(['c', 't']), 2, 'u', 'carry', {}),
            ('(b)  ' + M + 'u = (' + M + 't + c)(t + ' + M + 'c)', x, 'ny', rows_for(['c', 't']), 2, 'nu', 'carry', {}),
            ('(c)  t = u·' + M + 'c + ' + M + 'u·c, at t\'s last node', x, 'y', rows_for(['c', 'u'], {'u': (2, 4)}), 3, 't', 'recover',
             {'t': 'u'}),
            ('(d)  ' + M + 't = (' + M + 'u + c)(u + ' + M + 'c), at ' + M + 't\'s last node', x, 'ny', rows_for(['c', 'u'], {'u': (2, 4)}),
             3, 'nt', 'recover', {'t': 'u'})])


if __name__ == '__main__':
    main()
