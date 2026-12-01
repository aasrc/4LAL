"""draw_ip.py -- one IP unit as one schematic, at the t-gate level, in the bench's
node numbering (the unit from node 1 to node 4, its bolt-ons in columns 2 and 3), in Erik's style (draw_bolton.py):

  * rows: every line as its two 2LAL lines; the register's tapped lines over all columns; the old target t ending at node 3 (no R2 at
    t3), the new target u born at node 2 (no R1 at u2);
  * below, the bolt-ons' networks, one block each, wired up to the node they drive: in column 2 the new target's (u and -u); in
    column 3 the decompute (t and -t), which returns the old target to rest at its last node. Network from the clock (top), its twin
    (bottom), bridges green; switches controlled from the left (blue, node k-1) and from the right (orange, node k+1).

    python draw/draw_ip.py            ->  lib/drawings/IP_CNOT.png, IP_TOF.png

Each block is checked against its bolt-on's subcircuit in 4Lb.cir (draw_bolton.check), and the unit against IP_<name>: its bolt-ons'
columns and the nets they drive.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import LIB  # noqa: E402
import draw_bolton as db  # noqa: E402
import gen_bolton as gb  # noqa: E402
from draw_bolton import Canvas, GREY, SAND, BAND, BH, BW, KBLUE, TWIN, BRIDGE, MINUS, PHI, size, conv, disp, check  # noqa: E402

CWI = 640          # column width
LB = 230           # lane offset from a column (blue lanes right of column k-1, orange left of column k+1)
E = 1              # the unit's entry node in the bench


class Net(db.Panel):
    def X(self, c):
        return self.px + 130 + c * CWI


def lanes(cv, nets, nodes, rownames, cb, compact=False):
    """the control lanes of the networks in column cb: node cb-1 copies from the left, cb+1 from the right, one lane per row"""
    X = nets[0].X
    entries = [e for n in nets for e in n.entries]
    for c, col, base, sgn in ((cb - 1, KBLUE, X(cb - 1) + LB, +1), (cb + 1, TWIN, X(cb + 1) - LB, -1)):
        for i, ln in enumerate(rownames):
            ctl = ln + str(c)
            lx = base + sgn * 14 * (len(rownames) - 1 - i)
            es = []
            for v, sd, y, bx, sg in entries:
                if v != ctl:
                    continue
                blk = [b for _, _, y2, b, _ in entries if y2 == y and (b - bx) * (lx - bx) > 0 and b != bx]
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
            dash = compact and ln.startswith('n')       # compact rows: a tap from the -x line is dashed (and labeled -x)
            cv.line([(nx, ny), (lx, ny), (lx, ylow)], 1.4, col, dash=dash)
            cv.circle(nx, ny, 4, True)
            for y, path in es:
                cv.line(path[:-1], 1.4, col, dash=dash)
                nets[0].arrow(*path[-2], *path[-1], col)
                if y != ylow:
                    cv.circle(lx, y, 3, True, col)


def ren(f, rename):
    """a formula with its lines renamed (bolt-on inputs -> the unit's lines)"""
    if f[0] == 'L':
        return ('L', rename.get(f[1], f[1]), f[2])
    return (f[0], [ren(k, rename) for k in f[1]])


def bridges(cv, p, xb, W_):
    li = ri = 0
    for (name, twin), (y, xl, xr) in sorted(p.junc.items()):
        if twin:
            continue
        y2, xl2, xr2 = p.junc[(name, True)]
        left = (xl + xr) / 2 <= xb
        if left:
            lx = xb - W_ / 2 - 22 - 12 * li
            li += 1
            cv.line([(xl, y), (lx, y), (lx, y2), (xl2, y2)], 1.8, BRIDGE)
        else:
            lx = xb + W_ / 2 + 22 + 12 * ri
            ri += 1
            cv.line([(xr, y), (lx, y), (lx, y2), (xr2, y2)], 1.8, BRIDGE)
        cv.circle(xl if left else xr, y, 3.5, True)
        cv.circle(xl2 if left else xr2, y2, 3.5, True)
        cv.text(xl - 6, y - 5, name.split('_')[-1], font=cv.fs, anchor='rs', fill=GREY)


def draw_unit(ip, fname, title, notes, compact=None):
    """compact='y' or 'ny': one row per 4LAL line (its node stands for both 2LAL lines, x and -x), and only the networks to that polarity;
    the two compact drawings share one geometry, so they can be flipped between."""
    taps, owned = ip.taps, ip.spans
    rows = []
    for x in taps:
        rows += [(x, 0, 4)] + ([] if compact else [('n' + x, 0, 4)])
    for x, (s, e) in owned.items():           # a line entering the unit comes from the register before it (node 0)
        s0 = 0 if x in ip.entry else s + E
        rows += [(x, s0, e + E)] + ([] if compact else [('n' + x, s0, e + E)])
    rownames = [r for r, _, _ in rows] if not compact else [p + r for r, _, _ in rows for p in ('', 'n')]
    # the four networks: (column, bolt, output wire base, the line it drives, rename bolt inputs -> unit lines)
    blocks = []
    for k, b, ins, outs in ip.bolts:
        (y, f), = b.outs
        for base in ('y', 'ny'):
            g = f if base == 'y' else gb.dual(f)
            line = ('n' if base == 'ny' else '') + outs[y]
            blocks.append((k + E, b, base, line, dict(ins), conv(g, base)))
    head = 40 + 18 * len(notes) + 30
    top = head + 60
    yrows_end = top + len(rows) * BAND
    hmax = {}                                  # a bolt-on's block as tall as its taller polarity, so both compact drawings register
    for cb, b, base, line, rename, t in blocks:
        hmax[(cb, line.lstrip('n'))] = max(hmax.get((cb, line.lstrip('n')), 0), 2 * size(t)[1] + 90)
    if compact:
        blocks = [bl for bl in blocks if bl[2] == compact]
    bh = [hmax[(cb, line.lstrip('n'))] for cb, b, base, line, rename, t in blocks]
    H = yrows_end + sum(bh) + 60
    W = 130 + 4 * CWI + 150
    cv = Canvas(W, H)
    cv.text(20, 28, title, font=cv.ft)
    for i, (s, grey) in enumerate(notes):
        cv.text(20, 50 + 18 * i, s, font=cv.f, fill=GREY if grey else 'black')
    painter = Net(cv, 0, head, rows, 2, None, None, None, None, {})
    if compact:
        W = 130 + 4 * CWI + 150
    X = painter.X
    for k in ip.columns:
        c = k + E
        cv.rect(X(c) - CWI / 2 + 8, top - 30, X(c) + CWI / 2 - 8, H - 20, SAND)
    cv.text(X(2) - CWI / 2 + 16, top - 36, f'IP unit IP_{ip.name}: bolt-ons in columns {PHI}2 and {PHI}3', font=cv.fb, anchor='ls')
    for c in range(5):
        cv.text(X(c), top - 12, f'{PHI}{c % 4}', font=cv.fb, anchor='ms')
    nodes, rowy = {}, {}
    for i, (ln, c0, c1) in enumerate(rows):
        y0 = top + i * BAND
        ytop, yn, ybot = y0 + 22, y0 + 84, y0 + 146
        rowy[ln] = yn
        for c in range(c0, c1 + 1):
            nodes[(ln, c)] = (X(c), yn)
            if compact:
                nodes[('n' + ln, c)] = (X(c), yn)
        for c in range(c0, c1 + 1):
            left = nodes.get((ln, c - 1), (X(0) - 105, yn) if c == 0 else None)
            right = nodes.get((ln, c + 1), (X(4) + 105, yn) if c == 4 else None)
            painter.bitcell(c, ytop, yn, ybot, left, right, r1=(c > c0 or c0 == 0), r2=(c < c1 or c1 == 4))
        for c in range(c0, c1 + 1):
            painter.node(*nodes[(ln, c)], f'{disp(ln)}{c}')
        if compact:
            cv.text(X(0) - 70, yn - 30, f'{ln}, {MINUS}{ln}', font=cv.fb, anchor='ms')
        if c0 > 0:
            cv.text(X(c0) - 30, yn + 26, f'born at node {c0}', font=cv.fs, anchor='rs', fill=GREY)
        if c1 < 4:
            cv.text(X(c1) + 30, yn + 26, f'ends at node {c1}: no R2', font=cv.fs, anchor='ls', fill=GREY)
    # the networks, one block each
    y = yrows_end + 20
    nets_by_col = {}
    total = 0
    for i, (cb, b, base, line, rename, tree) in enumerate(blocks):
        W_, H_ = size(tree)
        p = Net(cv, 0, 0, rows, cb, tree, base, line, 'block', rename)
        xb = X(cb)
        ytop_p, ym, ybot_p = y + 30, y + 30 + H_, y + 30 + 2 * H_
        p.net(tree, xb, 0, ytop_p, +1, 'phi', base, False)
        p.net(tree, xb, 0, ybot_p, -1, 'phi', base, True)
        cv.line([(xb, ytop_p - 8), (xb, ytop_p)], 1.5)
        cv.line([(xb, ybot_p), (xb, ybot_p + 8)], 1.5)
        p.clock_label(xb, ytop_p - 12, cb)
        p.clock_label(xb, ybot_p + 22, cb)
        bridges(cv, p, xb, W_)
        # the output, wired up to the node it drives (column 2 on the left, column 3 on the right)
        side = -1 if cb == 2 else +1
        xo = xb + side * (W_ / 2 + 60 + 14 * (i % 2))
        nx, ny = nodes[(line, cb)]
        cv.circle(xb, ym, 5, True)
        cv.line([(xb, ym), (xo, ym), (xo, ny + 10), (nx + side * 10, ny + 10), (nx, ny)], 2.0)
        what = 'makes' if owned[line.lstrip('n') if line.lstrip('n') in owned else line][0] + E == cb else 'decomputes'
        cv.text(xo + side * 8, ym - 6, f'{disp(line)}{cb}  ({what})', font=cv.fb, anchor='rs' if side < 0 else 'ls')
        g = gb.dual(b.outs[0][1]) if base == 'ny' else b.outs[0][1]
        cv.text(X(0), ym + 4, f'{disp(line)} = '
                + gb.text(ren(g, rename)).replace('-', MINUS), font=cv.f, anchor='ms', fill=GREY)
        total += check(b, base, p.drawn)
        nets_by_col.setdefault(cb, []).append(p)
        y += bh[i]
    for cb, ps in nets_by_col.items():
        lanes(cv, ps, nodes, rownames, cb, bool(compact))
    # the unit against its subcircuit: each bolt-on in its column, driving the right net
    text = open(os.path.join(LIB, '4Lb.cir'), newline='').read()
    body = re.search(rf'^\.SUBCKT IP_{ip.name} .*?^\.ENDS IP_{ip.name}', text, re.M | re.S).group(0)
    for i, (k, b, ins, outs) in enumerate(ip.bolts):
        ln = [l for l in body.splitlines() if l.startswith(f'XBO{i} ')][0].split()
        (y_, _), = b.outs
        assert ln[-5 - len(b.internal()) - 1].startswith(f'BO_{b.name}'.split()[0]) or f'BO_{b.name}' in ln
        assert f'{outs[y_]}{k}T' in ln and f'L{k % 4}' in ln, (ip.name, i)
    out = os.path.join(LIB, 'drawings', fname)
    cv.save(out)
    print(f'IP_{ip.name}: {total} network t-gates drawn (T rail) = 4Lb.cir\'s -> {os.path.relpath(out, ROOT)}')


def main():
    M = MINUS
    common = [('Rows: each 4LAL line as its two 2LAL lines (x and ' + M + 'x), bit cells R1 (from the phase\'s clock, controlled from the left) '
               'and R2 (controlled from the right). Sand: the IP unit\'s two bolt-on columns.', False),
              ('Each block below is one bolt-on network from ' + PHI + 'k: switches controlled by node k' + M + '1 copies (blue), twins by '
               'node k+1 copies (orange), internal nodes bridged (green); its output is wired up to the node it drives.', False),
              ('T electrical rail drawn; the C rail is the same from the complementary clock. Drawn from 4Lb.cir and checked against it. '
               'Crossing wires without a dot are not connected.', True)]
    draw_unit(gb.IP_CNOT, 'IP_CNOT.png', 'IP unit CNOT: t becomes t XOR c; the old target decomputed', common + [
        ('Column 2 makes the new target u = t XOR c (both its lines). Column 3 is the same bolt-on read the other way, t = u XOR c: its '
         'outputs drive t3 and ' + M + 't3, the old target\'s last nodes, and return them to rest (a fanin of identical values).', False)])
    draw_unit(gb.IP_TOF['TOF'], 'IP_TOF.png', 'IP unit Toffoli: t becomes t XOR a.b; the old target decomputed',
              common + [('Column 2 makes the new target u = t XOR a.b. Column 3, the same bolt-on read the other way, t = u XOR a.b, returns '
                         'the old target\'s last nodes t3 and ' + M + 't3 to rest. The controls a, b are the register\'s, tapped at nodes 1 to 4.',
                         False)])


def main_compact():
    M = MINUS
    for ip, nm, what in ((gb.IP_CNOT, 'IP_CNOT', 't becomes t XOR c'), (gb.IP_TOF['TOF'], 'IP_TOF', 't becomes t XOR a.b')):
        for pol, lab in (('y', 'x'), ('ny', 'nx')):
            other = 'the networks to ' + M + 'x' if pol == 'y' else 'the networks to x'
            notes = [('One row per 4LAL line: its node stands for both of its 2LAL lines, x and ' + M + 'x, whose bit cells are the same. '
                      'A tap labeled ' + M + 'a comes from the ' + M + 'a line (dashed).', False),
                     (('Drawn: the networks to the x lines. ' if pol == 'y' else 'Drawn: the networks to the ' + M + 'x lines. ')
                      + f'The companion drawing ({nm}_{"nx" if pol == "y" else "x"}.png, same geometry) has {other}: the duals of these, '
                      'series and parallel exchanged and every label negated.', False),
                     ('T electrical rail; the C rail is the same from the complementary clock. Blue taps node k' + M + '1, orange (twins) '
                      'node k+1, green bridges. Checked against 4Lb.cir. Crossing wires without a dot are not connected.', True)]
            draw_unit(ip, f'{nm}_{lab}.png', f'IP unit {ip.name}, compact: {what}; '
                      + ('the x lines' if pol == 'y' else 'the ' + M + 'x lines'), notes, compact=pol)


def check_steer(b, out, src, drawn):
    """the drawn T-rail switches of one steered network (out <- src) against SB_<name> in 4Lb.cir"""
    text = open(os.path.join(LIB, '4Lb.cir'), newline='').read()
    body = re.search(rf'^\.SUBCKT SB_{b.name} .*?^\.ENDS SB_{b.name}', text, re.M | re.S).group(0)
    net = [n for n in b.nets if n[0] == out and n[1] == src][0]
    mine = {out + 'T'} | {m + 'T' for m in net[4]}
    srcs = {src + 'T'} | {m + 'T' for m in net[4]}
    want = set()
    for ln in body.splitlines():
        t = ln.split()
        if t and t[0].startswith('XP') and t[1] in mine and t[4] in srcs | mine:
            want.add((t[1], t[2], t[4]))
    got = {(d + 'T', f'{g}{tap}T', src + 'T' if s == 'phi' else s + 'T') for d, (g, tap), s in drawn}
    if got != want:
        raise SystemExit(f'SB_{b.name} {out}<-{src}: drawing and netlist differ: drawn only {sorted(got - want)}, '
                         f'netlist only {sorted(want - got)}')
    return len(got)


def draw_steer_unit(ip, fname, title, notes, compact):
    """a steered unit (one column) in the compact style: rows per 4LAL line; the networks to the compact polarity's new line, each from
    its source (the old target's node at the same index) instead of a clock: network from the source at the top, twin at the bottom."""
    (k, b, ins, outs), = ip.bolts
    cb = k + E
    rows = []
    for x in ip.taps:
        rows.append((x, 0, 4))
    for x, (s, e) in ip.spans.items():
        rows.append((x, 0 if x in ip.entry else s + E, e + E if x not in ip.exit else 4))
    rownames = [p + r for r, _, _ in rows for p in ('', 'n')]
    nets = [n for n in b.nets if n[0] == compact]
    hmax = max(2 * size(conv(n[2], f'{n[0]}_{n[1]}'))[1] + 110 for n in b.nets)
    head = 40 + 18 * len(notes) + 30
    top = head + 60
    yrows_end = top + len(rows) * BAND
    H = yrows_end + len(nets) * hmax + 60
    W = 130 + 4 * CWI + 150
    cv = Canvas(W, H)
    cv.text(20, 28, title, font=cv.ft)
    for i, (s, grey) in enumerate(notes):
        cv.text(20, 50 + 18 * i, s, font=cv.f, fill=GREY if grey else 'black')
    painter = Net(cv, 0, head, rows, cb, None, None, None, None, {})
    X = painter.X
    cv.rect(X(cb) - CWI / 2 + 8, top - 30, X(cb) + CWI / 2 - 8, H - 20, SAND)
    cv.text(X(cb) - CWI / 2 + 16, top - 36, f'steered unit IP_{ip.name}: one column, {PHI}{cb}', font=cv.fb, anchor='ls')
    for c in range(5):
        cv.text(X(c), top - 12, f'{PHI}{c % 4}', font=cv.fb, anchor='ms')
    nodes = {}
    for i, (ln, c0, c1) in enumerate(rows):
        y0 = top + i * BAND
        ytop, yn, ybot = y0 + 22, y0 + 84, y0 + 146
        for c in range(c0, c1 + 1):
            nodes[(ln, c)] = nodes[('n' + ln, c)] = (X(c), yn)
        for c in range(c0, c1 + 1):
            left = nodes.get((ln, c - 1), (X(0) - 105, yn) if c == 0 else None)
            right = nodes.get((ln, c + 1), (X(4) + 105, yn) if c == 4 else None)
            painter.bitcell(c, ytop, yn, ybot, left, right, r1=(c > c0 or c0 == 0), r2=(c < c1 or c1 == 4))
        for c in range(c0, c1 + 1):
            painter.node(*nodes[(ln, c)], f'{disp(ln)}{c}')
        cv.text(X(0) - 70, yn - 30, f'{ln}, {MINUS}{ln}', font=cv.fb, anchor='ms')
        if c0 > 0:
            cv.text(X(c0) - 30, yn + 26, f'born at node {c0}: no R1', font=cv.fs, anchor='rs', fill=GREY)
        if c1 < 4:
            cv.text(X(c1) + 30, yn + 26, f'ends at node {c1}: no R2, drains through the new line', font=cv.fs, anchor='ls', fill=GREY)
    tline, uline = ins[b.src], outs['y']
    y = yrows_end + 20
    total, ps = 0, []
    for i, (o, src, f, sw, ms) in enumerate(nets):
        tree = conv(f, f'{o}_{src}')
        W_, H_ = size(tree)
        p = Net(cv, 0, 0, rows, cb, tree, o, uline, 'block', dict(ins))
        xb = X(cb)
        ytop_p, ym, ybot_p = y + 40, y + 40 + H_, y + 40 + 2 * H_
        p.net(tree, xb, 0, ytop_p, +1, 'phi', o, False)
        p.net(tree, xb, 0, ybot_p, -1, 'phi', o, True)
        bridges(cv, p, xb, W_)
        # the source: the old target's node at this index, wired to the network's top and the twin's bottom (dashed for -t)
        sline = ('n' if src.startswith('n') else '') + tline
        sx, sy = nodes[(sline, cb)]
        xs = xb + W_ / 2 + 70 + 16 * i
        dash = src.startswith('n')
        cv.line([(xb, ytop_p), (xb, ytop_p - 14), (xs, ytop_p - 14), (xs, ybot_p + 14), (xb, ybot_p + 14), (xb, ybot_p)], 2.0, dash=dash)
        cv.line([(xs, ytop_p - 14), (xs, sy + 12 + 6 * i), (sx + 12, sy + 12 + 6 * i), (sx, sy)], 2.0, dash=dash)
        cv.text(xs + 8, ytop_p - 18, f'from {disp(sline)}{cb}', font=cv.fb, anchor='ls')
        # the output: the new line's node at this index
        nx, ny = nodes[(('n' if o == 'ny' else '') + uline, cb)]
        xo = xb - W_ / 2 - 70 - 16 * i
        cv.circle(xb, ym, 5, True)
        cv.line([(xb, ym), (xo, ym), (xo, ny + 12 + 6 * i), (nx - 12, ny + 12 + 6 * i), (nx, ny)], 2.0)
        cv.text(xo - 8, ym - 6, f'{disp(("n" if o == "ny" else "") + uline)}{cb}', font=cv.fb, anchor='rs')
        lab = 'straight' if (src == 't') == (o == 'y') else 'crossed'
        cv.text(X(0), ym + 4, f'{lab}: {disp(("n" if o == "ny" else "") + uline)} <- {disp(sline)} through '
                + gb.text(ren(f, dict(ins))).replace('-', MINUS), font=cv.f, anchor='ms', fill=GREY)
        total += check_steer(b, o, src, p.drawn)
        ps.append(p)
        y += hmax
    lanes(cv, ps, nodes, rownames, cb, True)
    out = os.path.join(LIB, 'drawings', fname)
    cv.save(out)
    print(f'IP_{ip.name}: {total} network t-gates drawn (T rail) = 4Lb.cir\'s -> {os.path.relpath(out, ROOT)}')


def main_steer():
    M = MINUS
    for ip, nm, what in ((gb.IP_SCNOT, 'IP_SCNOT', 't becomes t XOR c'), (gb.IP_STOF['TOF'], 'IP_STOF', 't becomes t XOR a.b')):
        for pol, lab in (('y', 'x'), ('ny', 'nx')):
            notes = [('One row per 4LAL line (its node stands for x and ' + M + 'x; taps and sources from ' + M + 'x lines dashed). One column: '
                      'the new target u takes its charge from the old target t at the same node, straight when the control is 0, crossed '
                      'when it is 1.', False),
                     (('Drawn: the networks to the u line. ' if pol == 'y' else 'Drawn: the networks to the ' + M + 'u line. ')
                      + f'The companion drawing ({nm}_{"nx" if pol == "y" else "x"}.png, same geometry) has the other two: the same '
                      'networks with the sources t and ' + M + 't exchanged.', False),
                     ('T electrical rail; the C rail is the same between the C rails. Blue taps node k' + M + '1, orange (twins) node k+1, '
                      'green bridges. Checked against 4Lb.cir. Crossing wires without a dot are not connected.', True)]
            draw_steer_unit(ip, f'{nm}_{lab}.png', f'Steered unit {ip.name[1:]}, compact: {what}; '
                            + ('the u line' if pol == 'y' else 'the ' + M + 'u line'), notes, pol)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--compact':
        main_compact()
        sys.exit()
    if len(sys.argv) > 1 and sys.argv[1] == '--steer':
        main_steer()
        sys.exit()
    main()
