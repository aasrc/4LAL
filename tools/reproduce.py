"""reproduce.py -- regenerate and re-run everything in this repository, stage by stage (REPRODUCE.md says what each takes).

    python tools/reproduce.py [--stages fetch,static,lib,rings,checks] [--slots N] [--limit-gb 8] [--dry-run]

Stages, in order (each one stops the run if it fails; run the same command again to go on, finished ring runs are kept):
  fetch   the benchmarks' BLIFs: tools/fetch_bench.py (py7zr), tools/make_ti74181.py and tools/make_mac.py 8 (YoWASP Yosys)
  static  tools/selftest.py --all --schematics: the library, its drawings, every ring, its schematic, the galleries and the depth figure
          regenerated and compared byte for byte, with every static check (an hour or two)
  lib     lib/run_ut4l.py: every unit-test bench in ngspice with the power clock at 2, 10 and 40 MHz, then at 10 MHz with reset (hours)
  rings   tools/run_rings.py all --klu: every benchmark ring in ngspice with a 10 MHz power clock, N at a time (days)
  checks  the other ngspice results in the READMEs: Zulehner-19's two o64 rings (synth/synth4l.py, then KLU at 10 MHz), the
          default-solver cross-checks of KLU (i6, i3, o64 at six in series) and the ti74181 ring at 2, 10 and 40 MHz (a day)
"""
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAGES = ['fetch', 'static', 'lib', 'rings', 'checks']


def commands(stage, a):
    py = sys.executable
    if stage == 'fetch':
        return [[py, 'tools/fetch_bench.py'], [py, 'tools/make_ti74181.py'], [py, 'tools/make_mac.py', '8']]
    if stage == 'static':
        return [[py, 'tools/selftest.py', '--all', '--schematics']]
    if stage == 'lib':
        return [[py, 'lib/run_ut4l.py', '--freq', '2e6,10e6,40e6', '-j', str(a.slots)],
                [py, 'lib/run_ut4l.py', '--freq', '10e6', '--rst', '-j', str(a.slots)]]
    if stage == 'rings':
        return [[py, 'tools/run_rings.py', 'all', '--klu', '--freq', '10e6', '--min-checks', '4', '--slots', str(a.slots),
                 '--limit-gb', str(a.limit_gb)]]
    if stage == 'checks':
        rr = [py, 'tools/run_rings.py']
        opts = ['--slots', str(a.slots), '--limit-gb', str(a.limit_gb)]
        return [[py, 'synth/synth4l.py', 'o64', '--k', 'paper'], [py, 'synth/synth4l.py', 'o64'],
                rr + ['out/synth4l/S4_O64_K2/S4_O64_K2.cir', 'out/synth4l/S4_O64/S4_O64.cir', '--klu', '--freq', '10e6'] + opts,
                rr + ['i6', 'i3', 'o64_k6', '--freq', '10e6'] + opts,
                rr + ['ti74181', '--freq', '2e6,10e6,40e6', '--periods', '10'] + opts]
    raise ValueError(stage)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--stages', default=','.join(STAGES), help='comma-separated, from ' + ', '.join(STAGES))
    ap.add_argument('--slots', type=int, default=max(1, min(6, (os.cpu_count() or 2) // 2 - 2)),
                    help='ngspice runs at a time (default: about one per physical core less two, at most 6, which fit in '
                         '32 GB with the largest rings)')
    ap.add_argument('--limit-gb', type=int, default=8, help='memory cap per ngspice run (Windows only)')
    ap.add_argument('--dry-run', action='store_true', help='print the commands, run nothing')
    a = ap.parse_args()
    stages = [s.strip() for s in a.stages.split(',') if s.strip()]
    bad = [s for s in stages if s not in STAGES]
    if bad:
        sys.exit(f'unknown stage {bad}: choose from {STAGES}')
    for stage in STAGES:
        if stage not in stages:
            continue
        for cmd in commands(stage, a):
            shown = ' '.join(['python'] + cmd[1:])
            print(f'[{stage}] {shown}', flush=True)
            if a.dry_run:
                continue
            r = subprocess.run(cmd, cwd=ROOT)
            if r.returncode:
                sys.exit(f'[{stage}] failed (exit {r.returncode}): {shown}\nfix it and run the same reproduce.py command again')
    print('done' if not a.dry_run else 'dry run: nothing run')


if __name__ == '__main__':
    main()
