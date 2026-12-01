"""net_all_wide4l.py -- every bolt-on of a ring on a t-gate grid
(grid_net_wide4l.py: its y and -y networks, T rails, each t-gate at a row and column, named R<r>C<c>), in node order, each page headed with the formula
the schematic (schem_wide4l.py) draws for it; and one PDF of them all, the timing strip on the first page.

    python draw/net_all_wide4l.py [NAME] [--K 5]
        ->  out/draw/net_W4_<NAME>_K<K>/n<node>_<gate>.png, positions.txt  and  out/draw/W4_<NAME>_K<K>_bolt-ons.pdf

Checked: each page's T-rail t-gates against the gate's subcircuit as written in the bench .cir (every PASS drawn is there, every
T-rail PASS there is drawn); each drawn formula against the gate's truth table on every fanin word.
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import BENCHMARKS, OUT  # noqa: E402
from synth_wide4l import WRing  # noqa: E402
from grid_net_wide4l import draw_grid  # noqa: E402
from schem_wide4l import formula, text, ev  # noqa: E402
from PIL import Image  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name', nargs='?', default='ti74181')
    ap.add_argument('--K', type=int, default=5)
    ap.add_argument('--no-xor', action='store_true')
    a = ap.parse_args()
    ring = WRing(a.name, a.K)
    name = f'W4_{a.name.upper()}_K{a.K}'
    cir = os.path.join(BENCHMARKS, name, name + '.cir')
    src = open(cir, errors='replace').read().replace('\r', '')
    subs = {m.group(1).upper(): m.group(0) for m in re.finditer(r'^\.SUBCKT\s+(\S+)(.*?)^\.ENDS', src, re.S | re.M | re.I)}
    short = lambda s: s.replace('new_', '').rstrip('_')                  # noqa: E731
    outdir = os.path.join(OUT, 'draw', f'net_{name}')
    os.makedirs(outdir, exist_ok=True)
    pages, tg, plines = [], 0, []
    order = sorted(ring.gates, key=lambda v: (ring.lev[v], v))
    for n, v in enumerate(order):
        fi, tt = ring.luts[v]
        f = formula(tuple(tt), tuple(fi), not a.no_xor)
        for w in range(1 << len(fi)):
            assert ev(f, {x: (w >> j) & 1 for j, x in enumerate(fi)}) == tt[w], v
        out = os.path.join(outdir, f'n{ring.lev[v]}_{short(v)}.png')
        posl = draw_grid(ring, v, out, timing=(n == 0), sub_text=subs[f'W_{ring.nm[v]}'.upper()],
                         drawn_as=f'{short(v)} = {text(f, nm=short)}   (the bolt-on at node {ring.lev[v]})')
        plines.append(f'{short(v)}  (subcircuit W_{ring.nm[v]}, the bolt-on at node {ring.lev[v]}): {len(posl)} positions')
        for r, c, xt, xc, d, gT, s_ in posl:
            plines.append(f'  R{r}C{c}   true rail {xt:<6} complement rail {xc:<6}  {s_} -> {d}, gate {gT[:-1]}')
        tg += ring.gates[v]['tg']
        pages.append(out)
    head = (f'{name}: every t-gate of every bolt-on by its grid position (row R, column C), with the PASS instances it names in '
            f"the bolt-on's subcircuit as now written (true rail, complement rail), its source and drain nets (true rail) and its gate "
            f"control (i: the switch, at node k-1; q: the twin, at node k+1)")
    with open(os.path.join(outdir, 'positions.txt'), 'w') as fo:
        for ln in [head] + plines:
            print(ln, file=fo)
    ims = [Image.open(p).convert('RGB') for p in pages]
    pdf = os.path.join(OUT, 'draw', f'{name}_bolt-ons.pdf')
    ims[0].save(pdf, save_all=True, append_images=ims[1:], resolution=110)
    print(f'{name}: {len(pages)} bolt-ons drawn, every T-rail t-gate = the .cir\'s ({tg:,} network t-gates, both rails); '
          f'-> {os.path.relpath(outdir, ROOT)}, {os.path.relpath(pdf, ROOT)}')


if __name__ == '__main__':
    main()
