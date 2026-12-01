"""draw_plugin4l.py -- the vector column with a bolt-on, in Erik's style: one column per phase (phi0 phi1 phi2 phi3 phi0), each line a 2LAL bit cell (R1 box from the
phase's clock to the line's node, controlled by the node one column left; R2 box, controlled by the node one column right).
In column phi1 a bolt-on: a t-gate network from phi1 in R1's position, controlled by the lines' node-0 copies, and its twin in
R2's position, controlled by the node-2 copies, the internal nodes bridged. (a) x = a.b + c.d; (b) -x = (-a + -b)(-c + -d).

    python draw/draw_plugin4l.py   ->  lib/drawings/W4_BOLTON_AO22.png

Drawn from trees that mirror L4_AO22C (4Lw.cir) and checked against its T-rail netlist: every bolt-on t-gate drawn is in the
netlist and every T-rail bolt-on t-gate of the netlist is drawn; the lines' own stage (PHAS2, a.i -> a.o) is checked present.
"""
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import LIB, OUT  # noqa: E402
from draw4l import Canvas, GREY, SAND  # noqa: E402

CW = 250                     # column width (one phase)
BW, BH = 16, 36              # t-gate box
BAND = 168                   # a line's band
LW, GAP, STEP = 44, 60, 64   # bolt-on leaf width, gap between parallel branches, leaf height
KBLUE, TWIN, BRIDGE = '#1f5fbf', '#c05a00', '#2a8a2a'
MINUS = '−'
PHI = 'φ'

# bolt-on trees: ('L', line) a switch on that line; ('S', kids, junction names); ('P', kids)
TREE_X = ('P', [('S', [('L', 'a'), ('L', 'b')], ['m1']), ('S', [('L', 'c'), ('L', 'd')], ['m2'])])
TREE_NX = ('S', [('P', [('L', 'na'), ('L', 'nb')]), ('P', [('L', 'nc'), ('L', 'nd')])], ['m3'])


def size(t):
    if t[0] == 'L':
        return LW, STEP
    ws, hs = zip(*(size(k) for k in t[1]))
    return (max(ws), sum(hs)) if t[0] == 'S' else (sum(ws) + GAP * (len(ws) - 1), max(hs))


def disp(v):
    return (MINUS + v[1:]) if v.startswith('n') else v


class Panel:
    def __init__(self, cv, px, py, lines, out, tree, letter, fname):
        self.cv, self.px, self.py, self.lines, self.out, self.tree = cv, px, py, lines, out, tree
        self.letter, self.fname = letter, fname
        self.drawn, self.entries, self.junc = set(), [], {}

    def X(self, c):
        return self.px + 130 + c * CW

    def arrow(self, x1, y1, x2, y2, col='black', w=1.4):
        cv = self.cv
        cv.line([(x1, y1), (x2, y2)], w, col)
        a = math.atan2(y2 - y1, x2 - x1)
        L, s = 9, 0.42
        cv.poly([(x2, y2), (x2 - L * math.cos(a - s), y2 - L * math.sin(a - s)), (x2 - L * math.cos(a + s), y2 - L * math.sin(a + s))],
                1, col, face=col)

    def box(self, x, ym):
        self.cv.poly([(x - BW / 2, ym - BH / 2), (x + BW / 2, ym - BH / 2), (x + BW / 2, ym + BH / 2), (x - BW / 2, ym + BH / 2)], 1.5)

    def clock_label(self, x, y, c):
        self.cv.text(x, y, f'{PHI}{c % 4}', font=self.cv.fs, anchor='ms', fill=GREY)

    def bitcell(self, name, c, ytop, yn, ybot, left, right):
        """column c of a line: R1 box from the clock at ytop to the node yn (controlled from the left), R2 box from yn to ybot"""
        cv, x = self.cv, self.X(c)
        r1, r2 = (ytop + yn) / 2, (yn + ybot) / 2
        cv.line([(x, ytop), (x, yn), (x, ybot)], 1.5)
        self.box(x, r1)
        self.box(x, r2)
        self.clock_label(x, ytop - 4, c)
        self.clock_label(x, ybot + 14, c)
        if left is not None:
            self.arrow(left[0], left[1], x - BW / 2, r1)
        if right is not None:
            self.arrow(right[0], right[1], x + BW / 2, r2)

    def node(self, x, y, label, col='black', font=None):
        self.cv.circle(x, y, 4, True)
        self.cv.text(x - 10, y - 6, label, font=font or self.cv.f, anchor='rs', fill=col)

    # ---- the bolt-on network, drawn from its tree ----
    def net(self, t, xc, t0, y0, sgn, cs, os_, twin):
        """draw tree t centered at xc, from t0 (along the half, from the clock end at y0, direction sgn); returns the span
        (xl, xr) of its terminals at each end"""
        Y = lambda u: y0 + sgn * u                                                  # noqa: E731
        w, h = size(t)
        if t[0] == 'L':
            v = t[1]
            cv = self.cv
            cv.line([(xc, Y(t0)), (xc, Y(t0 + h))], 1.5)
            ym = Y(t0 + h / 2)
            self.box(xc, ym)
            ctl = v + ('2' if twin else '0')
            side = xc + BW / 2 if twin else xc - BW / 2
            self.entries.append((ctl, side, ym, xc, sgn))
            cv.text(side + (6 if twin else -6), ym - 5, disp(ctl), font=cv.fs, anchor='ls' if twin else 'rs',
                    fill=TWIN if twin else KBLUE)
            self.drawn.add((os_, ctl, cs))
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

    def draw(self, title):
        cv = self.cv
        n = len(self.lines)
        W_, H_ = size(self.tree)
        top = self.py + 60
        yplug = top + n * BAND
        ytop_p, ym = yplug + 30, yplug + 30 + H_
        ybot_p = ym + H_
        bottom = ybot_p + 40
        x1 = self.X(1)
        cv.rect(x1 - CW / 2 + 8, top - 30, x1 + CW / 2 - 8, bottom, SAND)
        cv.text(self.px + 10, self.py + 18, title, font=cv.fb)
        for c in range(5):
            cv.text(self.X(c), top - 12, f'{PHI}{c % 4}' + ('  (bolt-on)' if c == 1 else ''), font=cv.fb, anchor='ms')
        nodes = {}
        for i, ln in enumerate(self.lines):
            y0 = top + i * BAND
            ytop, yn, ybot = y0 + 22, y0 + 84, y0 + 146
            for c in range(5):
                nodes[(ln, c)] = (self.X(c), yn)
            for c in range(5):
                left = nodes[(ln, c - 1)] if c > 0 else (self.X(0) - 105, yn)
                right = nodes[(ln, c + 1)] if c < 4 else (self.X(4) + 105, yn)
                self.bitcell(ln, c, ytop, yn, ybot, left, right)
            for c in range(5):
                self.node(*nodes[(ln, c)], f'{disp(ln)}{c}')
        # the bolt-on: network (clock at the top), twin (clock at the bottom), output at ym
        self.net(self.tree, x1, 0, ytop_p, +1, 'phi1', self.out, False)
        self.net(self.tree, x1, 0, ybot_p, -1, 'phi1', self.out, True)
        cv.line([(x1, ytop_p - 8), (x1, ytop_p)], 1.5)
        cv.line([(x1, ybot_p), (x1, ybot_p + 8)], 1.5)
        self.clock_label(x1, ytop_p - 12, 1)
        self.clock_label(x1, ybot_p + 22, 1)
        cv.circle(x1, ym, 5, True)
        cv.text(x1 - 10, ym - 6, disp(self.out) + '1', font=cv.fb, anchor='rs')
        # bridges: each internal node to its twin
        li = ri = 0
        for (name, twin), (y, xl, xr) in sorted(self.junc.items()):
            if twin:
                continue
            y2, xl2, xr2 = self.junc[(name, True)]
            if (xl + xr) / 2 <= x1:
                lx = x1 - W_ / 2 - 22 - 12 * li
                li += 1
                cv.line([(xl, y), (lx, y), (lx, y2), (xl2, y2)], 1.8, BRIDGE)
                cv.text(lx - 4, (y + y2) / 2 + 4, 'bridge', font=cv.fs, anchor='rs', fill=BRIDGE)
            else:
                lx = x1 + W_ / 2 + 22 + 12 * ri
                ri += 1
                cv.line([(xr, y), (lx, y), (lx, y2), (xr2, y2)], 1.8, BRIDGE)
                cv.text(lx + 4, (y + y2) / 2 + 4, 'bridge', font=cv.fs, anchor='ls', fill=BRIDGE)
            cv.circle(xl if (xl + xr) / 2 <= x1 else xr, y, 3.5, True)
            cv.circle(xl2 if (xl + xr) / 2 <= x1 else xr2, y2, 3.5, True)
            cv.text(xl - 6, y - 5, name, font=cv.fs, anchor='rs', fill=GREY)
        # control lanes: node-0 copies drop from the left, node-2 copies from the right
        for c, col, base, sgn in ((0, KBLUE, self.X(0) + 50, +1), (2, TWIN, self.X(2) - 50, -1)):
            for i, ln in enumerate(self.lines):
                ctl = ln + str(c)
                lx = base + sgn * 14 * (len(self.lines) - 1 - i)
                es = []
                for v, sd, y, bx, sg in self.entries:
                    if v != ctl:
                        continue
                    # a box of the same row between the lane and this one: go over it, down between the branches
                    blk = [b for _, _, y2, b, _ in self.entries if y2 == y and (b - bx) * (lx - bx) > 0 and b != bx]
                    if blk:
                        near = min(blk, key=lambda b: abs(b - bx))
                        xm, yh = (near + bx) / 2, y - sg * (BH / 2 + 7)      # on the clock side of the box
                        es.append((yh, [(lx, yh), (xm, yh), (xm, y), (sd, y)]))
                    else:
                        es.append((y, [(lx, y), (sd, y)]))
                if not es:
                    continue
                nx, ny = nodes[(ln, c)]
                ylow = max(y for y, _ in es)
                cv.line([(nx, ny), (lx, ny), (lx, ylow)], 1.4, col)
                cv.circle(nx, ny, 4, True)
                for y, path in es:
                    cv.line(path[:-1], 1.4, col)
                    self.arrow(*path[-2], *path[-1], col)
                    if y != ylow:
                        cv.circle(lx, y, 3, True, col)
        # the output continues as an ordinary line: x2, x3, x4 in their columns
        xn = {1: (x1, ym)}
        for c in range(2, 5):
            xn[c] = (self.X(c), ym)
        for c in range(2, 5):
            right = xn[c + 1] if c < 4 else (self.X(4) + 105, ym)
            self.bitcell(self.out, c, ytop_p, ym, ybot_p, xn[c - 1], right)
        for c in range(2, 5):
            self.node(*xn[c], f'{disp(self.out)}{c}', font=cv.fb)
        cv.text(self.X(0), ym + 4, f'{disp(self.out)} starts at node 1', font=cv.fs, anchor='ms', fill=GREY)
        return bottom


def check(drawn_all):
    """the drawn bolt-on t-gates against L4_AO22C's T rail"""
    text = open(os.path.join(LIB, '4Lw.cir'), newline='').read()
    m = re.search(r'^\.SUBCKT L4_AO22C .*?^\.ENDS L4_AO22C', text, re.M | re.S)
    body = m.group(0)
    want = set()
    for ln in body.splitlines():
        t = ln.split()
        if t and t[0].startswith('XP') and t[1].endswith('T'):
            want.add((t[1], t[2], t[4]))
    nm = {'phi1': 'L1', 'x': 'yoT', 'nx': 'nyoT'}

    def net(s):
        return nm.get(s, s + 'T')

    def gate(v):
        return v[:-1] + ('iT' if v[-1] == '0' else 'qT')
    got = {(net(d), gate(g), net(s)) for d, g, s in drawn_all}
    if got != want:
        raise SystemExit(f'drawing and netlist differ: drawn only {sorted(got - want)}, netlist only {sorted(want - got)}')
    for x in 'abcd':
        for p in ('', 'n'):
            if not re.search(rf'^X{p}{x} {p}{x}iT {p}{x}iC {p}{x}oT {p}{x}oC L0 L1 L2 L3 nsub psub PHAS2', body, re.M):
                raise SystemExit(f'no PHAS2 for line {p}{x}')
    return len(got)


def main():
    PW = 130 + 4 * CW + 150
    probe_h = 60 + 4 * BAND + 30 + 2 * 128 + 50
    head = 120
    W, H = 2 * PW + 20, head + probe_h + 40
    cv = Canvas(W, H)
    cv.text(20, 28, 'The vector column with a bolt-on: 2LAL bit cells drawn one column per phase; '
                    'in phase ' + PHI + '1 a bolt-on', font=cv.ft)
    cv.text(20, 50, 'R1 position: a t-gate network from ' + PHI + '1, controlled by the lines\' node-0 copies (blue, from the left). '
                    'R2 position: its twin, the same network controlled by the node-2 copies (orange, from the right).', font=cv.f)
    cv.text(20, 68, 'Bridges (green) join each internal node to its twin, so the internal nodes follow ' + PHI + '1 through its rise '
                    '(network) and its fall (twin). The output then continues as an ordinary line.', font=cv.f)
    cv.text(20, 86, 'Drawn from L4_AO22C (4Lw.cir) and checked against its netlist. T electrical rail; the C rail is the same from '
                    + PHI + '3. Crossing wires without a dot are not connected.', font=cv.f, fill=GREY)
    cv.text(20, 104, 'In the bench, x\'s buffer to x2 also puts a box controlled by x2 in R2\'s place at x1 (PHAS2), in parallel with '
                     'the twin; it is redundant there and left out.', font=cv.f, fill=GREY)
    a = Panel(cv, 0, head, ['a', 'b', 'c', 'd'], 'x', TREE_X, 'a', 'x')
    a.draw('(a)  x = a·b + c·d, from the lines a, b, c, d')
    b = Panel(cv, PW + 20, head, ['na', 'nb', 'nc', 'nd'], 'nx', TREE_NX, 'b', 'nx')
    b.draw(f'(b)  {MINUS}x = ({MINUS}a + {MINUS}b)({MINUS}c + {MINUS}d), from the lines {MINUS}a, {MINUS}b, {MINUS}c, {MINUS}d '
           '(x\'s other line in 4LAL)')
    k = check(a.drawn | b.drawn)
    out = os.path.join(LIB, 'drawings', 'W4_BOLTON_AO22.png')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cv.save(out)
    print(f'{k} bolt-on t-gates drawn (T rail) = L4_AO22C\'s; lines\' PHAS2 present -> {os.path.relpath(out, ROOT)}')


if __name__ == '__main__':
    main()
