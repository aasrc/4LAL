"""depth_wide4l.py -- one benchmark's rings at several series limits K, their schematics side by side at one scale: how a
deeper bolt-on (more t-gates in series) makes a ring with fewer layers.

    python draw/depth_wide4l.py [NAME] [--K 2-6]   ->  benchmarks/depth/<NAME>_K2-6.png

Each ring must be built first (synth/synth_wide4l.py NAME --K K). Each schematic is drawn by schem_wide4l.py --keep, which
checks it against the benchmark's BLIF and keeps it beside the ring's deck (the full-size copy a page can link to); the
caption over each, its layers and t-gates, is read from the deck's header, as the synthesizer wrote it. The picture is
quantized to 256 colors, which keeps it small; the schematics beside the decks keep full color.
"""
import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import BENCHMARKS  # noqa: E402
from gates4l import FONTB  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

GAP, HEAD = 80, 170


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('name', nargs='?', default='o64')
    ap.add_argument('--K', default='2-6', help='the series limits, a range FIRST-LAST (default 2-6)')
    a = ap.parse_args()
    lo, hi = (int(k) for k in a.K.split('-'))
    Ks = list(range(lo, hi + 1))
    panels = []
    for K in Ks:
        ring = f'W4_{a.name.upper()}_K{K}'
        cir = os.path.join(BENCHMARKS, ring, ring + '.cir')
        if not os.path.exists(cir):
            raise SystemExit(f'{cir} not found: build the ring first (synth/synth_wide4l.py {a.name} --K {K})')
        out = subprocess.run([sys.executable, os.path.join(ROOT, 'draw', 'schem_wide4l.py'), a.name, '--K', str(K), '--keep'],
                             capture_output=True, text=True)
        if out.returncode:
            raise SystemExit(f'schem_wide4l.py {a.name} --K {K} failed:\n{out.stdout}{out.stderr}')
        head = open(cir, errors='replace').read(4000)
        layers = int(re.search(r'N = (\d+) phases forward', head).group(1))
        tg = int(re.search(r't-gates built (\d+)', head).group(1))
        im = Image.open(os.path.join(BENCHMARKS, ring, ring + '_schem.png')).convert('RGB')
        panels.append((K, layers, tg, im))
        print(f'  K = {K}: {layers} layers, {tg:,} t-gates; schematic {im.width} x {im.height}')
    W = sum(im.width for *_, im in panels) + GAP * (len(panels) + 1)
    H = max(im.height for *_, im in panels) + HEAD + GAP
    pic = Image.new('RGB', (W, H), 'white')
    d = ImageDraw.Draw(pic)
    big, small = ImageFont.truetype(FONTB, 60), ImageFont.truetype(FONTB, 44)
    x = GAP
    for K, layers, tg, im in panels:
        d.text((x, 20), f'K = {K}', fill='black', font=big)
        d.text((x, 95), f'{layers} layers, {tg:,} t-gates', fill='black', font=small)
        pic.paste(im, (x, HEAD))
        x += im.width + GAP
    dst = os.path.join(BENCHMARKS, 'depth')
    os.makedirs(dst, exist_ok=True)
    png = os.path.join(dst, f'{a.name}_K{Ks[0]}-{Ks[-1]}.png')
    pic.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(png, optimize=True)
    print(f'{a.name}: {len(panels)} rings side by side, {W} x {H} -> {os.path.relpath(png, ROOT)}')


if __name__ == '__main__':
    main()
