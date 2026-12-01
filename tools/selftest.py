"""selftest.py -- check that the repository is consistent: every generated file is what its tool makes, and every static
check passes. Needs Python 3 and Pillow; no Yosys, and ngspice only with --ngspice.

    python tools/selftest.py [--all] [--schematics] [--ngspice]

In a scratch copy of the repository (so nothing here is overwritten), it
  1. regenerates the library (lib/gen4l.py, gen_bolton.py, gen_wide4l.py, gen_and4.py) and the cell drawings
     (draw/draw_bolton.py, draw_ip.py, draw_plugin4l.py), and compares each file with the one kept here, byte for byte;
  2. checks every 4L.cir cell at switch level (draw/draw4l.py --check), builds Zulehner-19's pipelined full adder from 4L.cir
     cells (synth/synth4l.py fa) and checks it, and reproduces Zulehner-19's Table 1 counts (synth/count2lal.py);
  3. rebuilds the ti74181 ring (or, with --all, every ring in benchmarks/) from its kept LUT mapping, with its static checks
     (the ring against the benchmark's BLIF on every word, or on directed and random words beyond 16 inputs; every bolt-on at
     switch level), and compares it with the kept deck. Without the ring's BLIF in benchmarks/blif/ (tools/fetch_bench.py,
     tools/make_ti74181.py, tools/make_mac.py: all need the network, the last two Yosys), the ring is checked against its kept
     mapping instead, and the summary says so;
     and remakes each gallery in benchmarks/drawings/ (draw/gallery_wide4l.py) and compares it, byte for byte;
     With --schematics, also redraws every ring's schematic kept beside its deck and compares it (about an hour), and
     remakes each figure in benchmarks/depth/ (draw/depth_wide4l.py) and compares it;
  4. with --ngspice, runs two unit-test benches (UT_4L_NOT, UT_W4_AO22) with a 10 MHz power clock and checks that they pass.
Exit status 1 on any failure. A part that needs a missing BLIF (a gallery, a schematic) is skipped, and the last line counts
the parts not checked in full.
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
fails = []
# The kept pictures were drawn on Windows with Pillow 12.1. Elsewhere Pillow finds other fonts, and another Pillow can
# resample differently (13.0 changed a few pixels of a scaled-down drawing), so a picture can differ in its pixels while
# being right: there, a picture is checked only by its drawing program (against the netlist) and for being made at all.
KEPT_PILLOW = '12.1'


def _pillow():
    try:
        import PIL
        return PIL.__version__
    except ImportError:
        return '?'


PIXELS_EXACT = sys.platform == 'win32' and _pillow().startswith(KEPT_PILLOW + '.')
skipped = []
notes = []                                  # parts checked less than in full (a missing BLIF)


def run(cwd, *args, ok_text=None, timeout=3600):
    r = subprocess.run([PY] + list(args), cwd=cwd, capture_output=True, text=True, errors='replace', timeout=timeout)
    out = (r.stdout + r.stderr).strip()
    good = r.returncode == 0 and (ok_text is None or ok_text in out)
    print(f'  {"ok  " if good else "FAIL"} {" ".join(args)}' + ('' if good else '\n' + out[-1500:]))
    if not good:
        fails.append(' '.join(args))
    return out


def same(tmp, rel):
    a, b = os.path.join(tmp, rel), os.path.join(ROOT, rel)
    if rel.endswith('.png') and not PIXELS_EXACT and os.path.exists(a):
        skipped.append(rel)
        return True
    if not os.path.exists(a) or open(a, 'rb').read() != open(b, 'rb').read():
        fails.append(f'{rel} differs from what its tool makes')
        return False
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--all', action='store_true', help='rebuild every ring, not only ti74181 (minutes to an hour)')
    ap.add_argument('--schematics', action='store_true',
                    help="also redraw every ring's kept schematic (draw/schem_wide4l.py --keep) and compare it (about an hour)")
    ap.add_argument('--ngspice', action='store_true', help='also run two unit-test benches in ngspice (minutes)')
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(ROOT, tmp, dirs_exist_ok=True, ignore=shutil.ignore_patterns('.git', 'out', '__pycache__'))
        print('1. the library and the cell drawings, regenerated')
        for g in ('lib/gen4l.py', 'lib/gen_bolton.py', 'lib/gen_wide4l.py', 'lib/gen_and4.py',
                  'draw/draw_bolton.py', 'draw/draw_ip.py', 'draw/draw_plugin4l.py'):
            run(tmp, g)
        kept = [os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, 'lib', '*.cir')) +
                glob.glob(os.path.join(ROOT, 'lib', 'drawings', '*.png'))]
        n = sum(same(tmp, rel) for rel in kept)
        print(f'  {n} of {len(kept)} files in lib/ are byte for byte what the tools make')
        print('2. static checks of the library and the counts')
        run(tmp, 'draw/draw4l.py', '--check')
        run(tmp, 'synth/synth4l.py', 'fa', ok_text='static:')
        run(tmp, 'synth/count2lal.py', ok_text='exact in 20 of 20')
        print('3. rings, rebuilt from their kept mappings, and the galleries')
        rings = sorted(os.path.basename(p) for p in glob.glob(os.path.join(ROOT, 'benchmarks', 'W4_*_K*')))
        if not a.all:
            rings = [r for r in rings if r == 'W4_TI74181_K5']
        for name in rings:                      # without its BLIF, a ring is checked against its kept mapping only
            bench, K = name[3:].rsplit('_K', 1)
            if not os.path.exists(os.path.join(ROOT, 'benchmarks', 'blif', bench.lower() + '.blif')):
                notes.append(f'{name} checked against its kept mapping, not the benchmark (no BLIF)')
            run(tmp, 'tools/capped.py', '8', 'synth/synth_wide4l.py', bench.lower(), '--K', K, ok_text='static:')
            if same(tmp, os.path.join('benchmarks', name, name + '.cir')):
                print(f'       {name}.cir is byte for byte the kept deck')
        for gal in sorted(glob.glob(os.path.join(ROOT, 'benchmarks', 'drawings', '*'))):
            g = os.path.basename(gal)
            if not os.path.exists(os.path.join(ROOT, 'benchmarks', 'blif', g + '.blif')):
                print(f'  skip the {g} gallery: no benchmarks/blif/{g}.blif (tools/fetch_bench.py)')
                notes.append(f'the {g} gallery skipped (no BLIF)')
                continue
            run(tmp, 'draw/gallery_wide4l.py', g, ok_text='distinct networks')
            kept = [os.path.relpath(q, ROOT) for q in glob.glob(os.path.join(gal, '*'))]
            made = {os.path.basename(q) for q in glob.glob(os.path.join(tmp, 'benchmarks', 'drawings', g, '*'))}
            if made != {os.path.basename(q) for q in kept}:
                fails.append(f'the {g} gallery makes other files than those kept')
            elif all([same(tmp, rel) for rel in kept]):
                print(f'       the {g} gallery ({len(kept)} files) is byte for byte the kept one')
        if a.schematics:
            print("3b. the rings' schematics, redrawn")
            for png in sorted(glob.glob(os.path.join(ROOT, 'benchmarks', 'W4_*_K*', 'W4_*_K*_schem.png'))):
                name = os.path.basename(png)[:-len('_schem.png')]
                bench, K = name[3:].rsplit('_K', 1)
                if not os.path.exists(os.path.join(ROOT, 'benchmarks', 'blif', bench.lower() + '.blif')):
                    print(f'  skip {name}: no benchmarks/blif/{bench.lower()}.blif (tools/fetch_bench.py)')
                    notes.append(f'the {name} schematic skipped (no BLIF)')
                    continue
                run(tmp, 'tools/capped.py', '6', 'draw/schem_wide4l.py', bench.lower(), '--K', K, '--keep', ok_text='agree')
                if same(tmp, os.path.relpath(png, ROOT)):
                    print(f'       {name}_schem.png is byte for byte the kept one')
            for png in sorted(glob.glob(os.path.join(ROOT, 'benchmarks', 'depth', '*_K*-*.png'))):
                g, ks = os.path.basename(png)[:-4].rsplit('_K', 1)
                if not os.path.exists(os.path.join(ROOT, 'benchmarks', 'blif', g + '.blif')):
                    print(f'  skip the {g} depth figure: no benchmarks/blif/{g}.blif (tools/fetch_bench.py)')
                    notes.append(f'the {g} depth figure skipped (no BLIF)')
                    continue
                run(tmp, 'tools/capped.py', '6', 'draw/depth_wide4l.py', g, '--K', ks, ok_text='side by side')
                if same(tmp, os.path.relpath(png, ROOT)):
                    print(f'       {os.path.basename(png)} is byte for byte the kept one')
        if a.ngspice:
            print('4. two unit-test benches in ngspice')
            run(tmp, 'lib/run_ut4l.py', 'UT_4L_NOT.cir', 'UT_W4_AO22.cir', '--freq', '10e6', '-j', '2', ok_text='2 of 2 runs ok')
    if skipped:
        print(f'  ({len(skipped)} pictures were made and checked against their netlists but not compared byte for byte:'
              f' the kept ones were drawn on Windows with Pillow {KEPT_PILLOW}, and this is {sys.platform} with Pillow {_pillow()})')
    if notes:
        print(f'  not checked in full ({len(notes)}; python tools/fetch_bench.py, tools/make_ti74181.py and tools/make_mac.py '
              'make the BLIFs): ' + '; '.join(notes))
    print('selftest: ' + ('all passed' if not fails else f'{len(fails)} FAILED: ' + '; '.join(fails))
          + (f' ({len(notes)} parts not checked in full, listed above)' if notes and not fails else ''))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
