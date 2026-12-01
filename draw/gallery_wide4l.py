"""gallery_wide4l.py -- a ring's distinct bolt-ons, one t-gate page each, and its schematic, for the READMEs.

    python draw/gallery_wide4l.py [NAME] [--K 5] [--nets 1]
        ->  benchmarks/drawings/<NAME>/: W4_<NAME>_K<K>_four.png, one bolt-on from each node's column of the ring's
            schematic (schem_wide4l.py; the schematic itself is kept beside the deck, schem_wide4l.py --keep), side by side; bolt-on_<i>_<gate>.png, one
            t-gate page (net_all_wide4l.py) per distinct network, the most used first; y_net_<i>_<gate>.png, the y network
            alone of the first --nets of them (default 1), its empty right side trimmed; README.md, the gallery page

Two bolt-ons are the same network when their subcircuits in the ring's deck are the same, line for line, once the nets are
renamed in the order the subcircuit names them (ports first): the same t-gates, wired the same way, read from the same
ports. Each page is drawn, and checked against the deck, by net_all_wide4l.py; the schematic by schem_wide4l.py, which also
checks it against the benchmark's BLIF (benchmarks/blif/, tools/fetch_bench.py). The pieces are cut out by the regions the
two programs record beside their pictures (*.boxes.json, *.panels.json), not by pixel coordinates written here.
"""
import argparse
import collections
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import BENCHMARKS, OUT  # noqa: E402
from gates4l import FONT, FONTB  # noqa: E402
from PIL import Image, ImageChops, ImageDraw, ImageFont  # noqa: E402


def networks(cir):
    """{subcircuit name: canonical text} of the ring's gate subcircuits (W_*)."""
    text = open(cir, newline='').read().replace('\r\n+', ' ').replace('\r\n', '\n')
    out = {}
    for name, ports, body in re.findall(r'(?ms)^\.SUBCKT (W_\w+) ([^\n]*)\n(.*?)^\.ENDS', text):
        ren = {}

        def r(w):
            return ren.setdefault(w, f'n{len(ren)}')
        for p in ports.split():
            if '=' not in p:
                r(p)
        lines = []
        for ln in body.split('\n'):
            ln = ln.split('$')[0].strip()
            if ln and not ln.startswith('*'):
                t = ln.split()
                lines.append(' '.join([t[0][0]] + [w if '=' in w else r(w) for w in t[1:]]))
        out[name] = '\n'.join(lines)
    return out


def generic(formula):
    """The formula with its inputs renamed a, b, c, ... in order of appearance, and -, ., + as the README writes them."""
    names = {}
    f = re.sub(r'[A-Za-z]\w*', lambda m: names.setdefault(m.group(0), chr(ord('a') + len(names))), formula)
    return f.replace('-', '¬').replace('.', '·')


def four(sch, boxes, picks, formula, out):
    """One bolt-on from each node's column of the schematic, cut out by its recorded region, set side by side, captioned."""
    fb, f = ImageFont.truetype(FONTB, 15), ImageFont.truetype(FONT, 14)
    im = Image.open(sch).convert('RGB')
    cuts = []
    for node, gate in picks:
        x0, y0, x1, y1 = next(b['box'] for b in boxes if b['gate'] == gate)
        cuts.append((node, gate, im.crop((x0 - 4, y0 - 4, x1 + 4, y1 + 4))))
    gap, top, bot = 40, 34, 34
    W = sum(c.width for _, _, c in cuts) + gap * (len(cuts) + 1)
    H = top + max(c.height for _, _, c in cuts) + bot
    pic = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(pic)
    x = gap
    for node, gate, c in cuts:
        d.text((x, 8), f'bolt-on at node {node}', font=fb, fill='black')
        pic.paste(c, (x, top))
        d.text((x, H - bot + 8), 'y = ' + formula[gate], font=f, fill='black')
        x += c.width + gap
    pic.save(out, optimize=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('name', nargs='?', default='o64')
    ap.add_argument('--K', type=int, default=5)
    ap.add_argument('--nets', type=int, default=1, help='how many y networks to cut out, the most used first')
    a = ap.parse_args()
    ring = f'W4_{a.name.upper()}_K{a.K}'
    cir = os.path.join(BENCHMARKS, ring, ring + '.cir')
    run = lambda *s: subprocess.run([sys.executable] + list(s), capture_output=True, text=True, check=True).stdout  # noqa: E731
    schem = run(os.path.join(ROOT, 'draw', 'schem_wide4l.py'), a.name, '--K', str(a.K))
    run(os.path.join(ROOT, 'draw', 'net_all_wide4l.py'), a.name, '--K', str(a.K))
    pages = os.path.join(OUT, 'draw', f'net_{ring}')
    sch = os.path.join(OUT, 'draw', ring + '_schem.png')
    boxes = json.load(open(sch[:-4] + '.boxes.json'))
    formula = {m.group(1).rstrip('_'): m.group(2).strip()
               for m in re.finditer(r'(?:^|;|:)\s*([A-Za-z]\w*) = ([^;\n]+)', schem, re.M)}
    gates = {}          # subcircuit -> (gate, node, positions)
    pos_txt = open(os.path.join(pages, 'positions.txt')).read()
    for m in re.finditer(r'^(\S+)\s+\(subcircuit (\S+), the bolt-on at node (\d+)\): (\d+) positions', pos_txt, re.M):
        gates[m.group(2)] = (m.group(1), int(m.group(3)), int(m.group(4)))
    nets = networks(cir)
    assert set(nets) == set(gates), 'positions.txt and the deck name different bolt-ons'
    assert {b['gate'] for b in boxes} == {g for g, _, _ in gates.values()}, 'the schematic and the deck name different bolt-ons'
    groups = collections.defaultdict(list)
    for sub in sorted(nets, key=lambda s: (gates[s][1], gates[s][0])):
        groups[nets[sub]].append(sub)
    order = sorted(groups.values(), key=lambda g: (-len(g), gates[g[0]][1], gates[g[0]][0]))
    gen = {g: generic(formula[g]) for g, _, _ in gates.values()}
    dst = os.path.join(BENCHMARKS, 'drawings', a.name)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    os.makedirs(dst)
    # one bolt-on per node: the most used network with a bolt-on there not yet shown (any, if every one there is shown)
    picks, shown = [], set()
    for node in sorted({b['node'] for b in boxes}):
        cands = [(gi, s) for gi, g in enumerate(order) for s in g if gates[s][1] == node]
        gi, s = next(((gi, s) for gi, s in cands if gi not in shown), cands[0])
        shown.add(gi)
        picks.append((node, gates[s][0]))
    four(sch, boxes, picks, gen, os.path.join(dst, ring + '_four.png'))
    rows = []
    for i, g in enumerate(order, 1):
        gate, node, pos = gates[g[0]]
        png = f'bolt-on_{i:02d}_{gate}.png'
        page = os.path.join(pages, f'n{node}_{gate}.png')
        shutil.copyfile(page, os.path.join(dst, png))
        if i <= a.nets:         # its y network alone (the T rail, as drawn), cut out by the region the drawing recorded
            box = next(p['box'] for p in json.load(open(page[:-4] + '.panels.json')) if p['network'] == 'y')
            net = Image.open(page).convert('RGB').crop(box)
            bg = Image.new('RGB', net.size, net.getpixel((net.width - 30, net.height // 2)))     # the panel's own color
            ink = ImageChops.difference(net, bg).convert('L').point(lambda v: 255 if v > 24 else 0)  # not its anti-aliased edge
            right = ink.getbbox()[2]                                                              # its last drawn column
            net.crop((0, 0, min(net.width, right + 24), net.height)).save(os.path.join(dst, f'y_net_{i:02d}_{gate}.png'),
                                                                           optimize=True)
        others = ', '.join(gates[s][0] for s in g[1:])
        rows.append((i, gate, node, pos, len(g), gen[gate], png, others))
    n = len(nets)
    md = [f'# {a.name}: its {len(order)} distinct bolt-ons', '',
          f'Generated by `python draw/gallery_wide4l.py {a.name}`: edit that, not this. Part of [the benchmarks](../../README.md).',
          '',
          f'The {a.name} ring\'s forward cascade has {n} bolt-ons, built from {len(order)} distinct t-gate networks. Each is drawn',
          'once below, on its t-gate grid, from the ring\'s deck and checked against it; the formula is its function with the',
          'inputs renamed in order. The whole schematic: [' + ring + '_schem.png](../../' + ring + '/' + ring + '_schem.png).', '']
    for i, gate, node, pos, k, f, png, others in rows:
        md += [f'## {i}. {gate} (node {node}): y = {f}', '',
               f'{2 * pos} t-gates ({pos} grid positions, each a dual-rail t-gate). Used {k} time{"s" if k > 1 else ""}'
               + (f' (also {others}).' if others else '.'), '',
               f'[![{gate}]({png})]({png})', '']
    with open(os.path.join(dst, 'README.md'), 'w', newline='\n', encoding='utf-8') as f:
        f.write('\n'.join(md))
    print(f'{ring}: {n} bolt-ons, {len(order)} distinct networks -> {os.path.relpath(dst, ROOT)}')
    print('  one per node: ' + ', '.join(f'node {k} {g}' for k, g in picks))
    for i, gate, node, pos, k, f, png, others in rows:
        print(f'  {i:2d}. {gate:6s} node {node}  {2 * pos:3d} t-gates  x{k:<3d} y = {f}')


if __name__ == '__main__':
    main()
