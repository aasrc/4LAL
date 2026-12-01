"""gates4l.py -- drawing primitives for the 4LAL drawers: a supersampled canvas, AND and OR gate shapes, formula trees
drawn as gates, and the series-parallel reduction of a t-gate network to a formula (draw4l.py, schem_wide4l.py and the
others). Pillow is the only package needed.
"""
import math
import os

from PIL import Image, ImageDraw, ImageFont

def reduce_network(edges, src, dst, cellname):
    """Series-parallel reduction of one plane network; returns a formula tree.
    Leaves: ('L', control, polarity); inner nodes: ('AND' | 'OR', [children])."""
    E = [[a, b, e] for a, b, e in edges]
    while True:
        changed = False
        groups = {}
        for i, (a, b, e) in enumerate(E):
            groups.setdefault(frozenset((a, b)), []).append(i)
        for k, idx in groups.items():
            if len(idx) > 1:
                a, b = E[idx[0]][0], E[idx[0]][1]
                merged = [a, b, ('OR', [E[i][2] for i in idx])]
                E = [x for i, x in enumerate(E) if i not in idx] + [merged]
                changed = True
                break
        if changed:
            continue
        deg = {}
        for a, b, e in E:
            deg[a] = deg.get(a, 0) + 1
            deg[b] = deg.get(b, 0) + 1
        for n, d in deg.items():
            if n in (src, dst):
                continue
            if d == 1:                          # a dead branch conducts to nowhere: no effect on the output
                E = [x for x in E if n not in (x[0], x[1])]
                changed = True
                break
            if d == 2:
                (i1, e1), (i2, e2) = [(i, x) for i, x in enumerate(E) if n in (x[0], x[1])]
                o1 = e1[0] if e1[1] == n else e1[1]
                o2 = e2[0] if e2[1] == n else e2[1]
                dist = _bfs(E, src)
                first, second = (e1, e2) if dist.get(o1, 99) <= dist.get(o2, 99) else (e2, e1)
                ofirst = o1 if first is e1 else o2
                osecond = o2 if first is e1 else o1
                E = [x for i, x in enumerate(E) if i not in (i1, i2)] + [[ofirst, osecond, ('AND', [first[2], second[2]])]]
                changed = True
                break
        if not changed:
            break
    if len(E) != 1 or {E[0][0], E[0][1]} != {src, dst}:
        raise ValueError(f'{cellname}: network of {dst} is not series-parallel from {src}')
    return _flatten(E[0][2])


def _bfs(E, s):
    dist = {s: 0}
    frontier = [s]
    while frontier:
        nxt = []
        for x in frontier:
            for a, b, e in E:
                for p, q in ((a, b), (b, a)):
                    if p == x and q not in dist:
                        dist[q] = dist[x] + 1
                        nxt.append(q)
        frontier = nxt
    return dist


def _flatten(f):
    if f[0] == 'L':
        return f
    kids = []
    for c in f[1]:
        c = _flatten(c)
        if c[0] == f[0]:
            kids.extend(c[1])
        else:
            kids.append(c)
    return (f[0], kids)


def evalf(f, val):
    if f[0] == 'L':
        return 1 if val.get(f[1], 0) == f[2] else 0
    vs = [evalf(c, val) for c in f[1]]
    return int(all(vs)) if f[0] == 'AND' else int(any(vs))


SS = 3                      # supersampling


P = 22                      # leaf / pin pitch


H = 40                      # gate body height


GW = 50                     # gate width


LW = GW + 26                # one tree level


TP = 11                     # channel track pitch


LINE = 2                    # line width (final px)


def font_file(*names):
    """The first of these font files that exists, or None. Arial on Windows and macOS; on Linux, Liberation Sans, which has
    Arial's metrics. Drawings made with another font, or another Pillow, differ slightly in their pixels; the formulas
    drawn do not. Only Windows is tested so far (beta test)."""
    return next((p for p in names if os.path.isfile(p)), None)


FONT = font_file('C:/Windows/Fonts/arial.ttf', '/System/Library/Fonts/Supplemental/Arial.ttf', '/Library/Fonts/Arial.ttf',
                 '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf',
                 '/usr/share/fonts/liberation-sans/LiberationSans-Regular.ttf')


FONTB = font_file('C:/Windows/Fonts/arialbd.ttf', '/System/Library/Fonts/Supplemental/Arial Bold.ttf',
                  '/Library/Fonts/Arial Bold.ttf', '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
                  '/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf')


def truetype(path, size):
    """A font of this size from path; with no font file found, Pillow's own (Pillow 10.1 or later)."""
    return ImageFont.truetype(path, size) if path else ImageFont.load_default(size)


RED = '#d62728'


SAND = '#f3eedd'                    # sand: the patch behind a bolt-on (2LAL and 4LAL)


BLUE = '#1f5fbf'


ORANGE = '#f28c00'


LEAN = False                # lean(): a palette image at final size, a byte a pixel in place of 27 and no second copy


def lean():
    """Draw without supersampling into a 256-color image: what a layer of a whole benchmark needs. The picture is
    the same but for anti-aliasing; c5315's layer 1 is 1.2 gigapixels, which took 9 GB as RGB even without supersampling."""
    global SS, LEAN
    SS, LEAN = 1, True


class Canvas:
    def __init__(self, w, h):
        if LEAN:
            self.im = Image.new('P', (int(w), int(h)), 0)
            self.im.putpalette([255, 255, 255])         # index 0 is white; ImageDraw adds each color as it is first used
        else:
            self.im = Image.new('RGB', (int(w * SS), int(h * SS)), 'white')
        self.d = ImageDraw.Draw(self.im)
        self.f = truetype(FONT, 13 * SS)
        self.fs = truetype(FONT, 11 * SS)
        self.fb = truetype(FONTB, 13 * SS)
        self.ft = truetype(FONTB, 16 * SS)
        self.mx = None              # mirror axis: geometry is reflected about x = mx, text stays readable

    def X(self, x):
        return x if self.mx is None else 2 * self.mx - x

    def _seg(self, pts, w, fill):
        self.d.line([(self.X(x) * SS, y * SS) for x, y in pts], fill=fill, width=int(w * SS), joint='curve')

    def line(self, pts, w=LINE, fill='black', dash=False):
        if not dash:
            self._seg(pts, w, fill)
            return
        on, off = 7.0, 5.0
        phase, draw = 0.0, True                         # dashes run on across the corners of a polyline
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            L = math.hypot(x2 - x1, y2 - y1)
            t = 0.0
            while t < L:
                step = min((on if draw else off) - phase, L - t)
                if draw:
                    a, b = t / L, (t + step) / L
                    self._seg([(x1 + (x2 - x1) * a, y1 + (y2 - y1) * a), (x1 + (x2 - x1) * b, y1 + (y2 - y1) * b)], w, fill)
                t += step
                phase += step
                if phase >= (on if draw else off) - 1e-9:
                    phase, draw = 0.0, not draw

    def poly(self, pts, w=LINE, fill='black', dash=False, face='white'):
        q = [(self.X(x) * SS, y * SS) for x, y in pts]
        if face:
            self.d.polygon(q, fill=face)
        self.line(list(pts) + [pts[0]], w, fill, dash)

    def circle(self, x, y, r, filled, fill='black', dash=False):
        if dash:                                       # a dashed ring
            n = 12
            for k in range(0, n, 2):
                a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
                self.line([(x + r * math.cos(a0 + (a1 - a0) * u / 4), y + r * math.sin(a0 + (a1 - a0) * u / 4))
                           for u in range(5)], LINE, fill)
            return
        xx = self.X(x)
        b = [(xx - r) * SS, (y - r) * SS, (xx + r) * SS, (y + r) * SS]
        self.d.ellipse(b, fill=fill if filled else 'white', outline=fill, width=int(LINE * SS))

    def rect(self, x1, y1, x2, y2, fill):
        """A filled rectangle (a shaded level), reflected with the rest of the geometry."""
        xa, xb = sorted((self.X(x1), self.X(x2)))
        self.d.rectangle([xa * SS, y1 * SS, xb * SS, y2 * SS], fill=fill)

    def text(self, x, y, s, font=None, anchor='ls', fill='black'):
        if self.mx is not None:
            anchor = {'l': 'r', 'r': 'l'}.get(anchor[0], anchor[0]) + anchor[1:]
        self.d.text((self.X(x) * SS, y * SS), s, font=font or self.f, anchor=anchor, fill=fill)

    def tw(self, s, font=None):
        return (font or self.f).getlength(s) / SS

    def save(self, path):
        im = self.im if SS == 1 else self.im.resize((self.im.width // SS, self.im.height // SS), Image.LANCZOS)
        tmp = path + '.tmp.png'
        im.save(tmp)
        try:
            os.replace(tmp, path)
        except OSError:                             # the old image is open in a viewer: keep it, write *_new.png
            alt = path[:-4] + '_new.png'
            os.replace(tmp, alt)
            print(f'  ({os.path.basename(path)} is in use; wrote {os.path.basename(alt)})')


def and_shape(x0, y, h=H):
    r, ry = H / 2, h / 2
    pts = [(x0, y - ry), (x0 + GW - r, y - ry)]
    pts += [(x0 + GW - r + r * math.cos(a), y + ry * math.sin(a))
            for a in [-math.pi / 2 + k * math.pi / 24 for k in range(25)]]
    pts += [(x0, y + ry)]
    return pts


def or_back(x0, y, py, h=H):
    t = (py - y) / (h / 2)
    return x0 + 9 * math.cos(t * math.pi / 2) if abs(t) <= 1 else x0


def or_shape(x0, y, h=H):
    r = h / 2
    top = [(2 * (1 - u) * u * 0.62 * GW + u * u * GW + x0,
            (1 - u) ** 2 * (y - r) + 2 * (1 - u) * u * (y - r) + u * u * y) for u in [k / 16 for k in range(17)]]
    bot = [(px, 2 * y - py) for px, py in reversed(top)]
    back = [(or_back(x0, y, y + r - k * h / 16, h), y + r - k * h / 16) for k in range(1, 16)]
    return top + bot + back


def body_h(pin_ys):
    """A gate's body covers all its inputs (no extension lines, which can read as wires joining them)."""
    return max(H, max(pin_ys) - min(pin_ys) + 0.9 * P)


class Tree:
    """Layout of one plane output's formula."""

    def __init__(self, node, f):
        self.node, self.f = node, f
        self.gates = []             # (depth, y, kind, pins[(y, child_kind, payload)])
        self.leaves = []            # (y, control, polarity, gate_index, leaf)
        self.depth = 0

    def band(self, f):
        if f[0] == 'L':
            return P
        return sum(self.band(c) for c in f[1]) + 0.3 * P * (len(f[1]) - 1)

    def place(self, top):
        f = self.f if self.f[0] != 'L' else ('PASS', [self.f])
        self.height = self.band(f)
        self.y = self._place(f, top, 0)[0]
        return self.height

    def _place(self, f, top, depth):
        self.depth = max(self.depth, depth + 1)
        gi = len(self.gates)
        self.gates.append(None)
        cur = top
        pins = []
        for c in f[1]:
            if c[0] == 'L':
                y = cur + P / 2
                pins.append((y, 'L', c))
                self.leaves.append((y, c[1], c[2], gi, c))
                cur += P
            else:
                cy, ci = self._place(c, cur, depth + 1)
                pins.append((cy, 'G', ci))
                cur += self.band(c)
            cur += 0.3 * P
        y = (pins[0][0] + pins[-1][0]) / 2
        self.gates[gi] = (depth, y, f[0], pins)
        return y, gi

