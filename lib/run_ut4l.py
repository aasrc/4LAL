"""run_ut4l.py -- run the library's unit-test benches in ngspice and report their own checks.

    python lib/run_ut4l.py [BENCH.cir ...] [--freq 10e6[,2e6,...]] [--rst] [--work DIR] [--keep-raw] [-j N]

With no benches, every lib/UT_*.cir (the cells in Frank's form UT_4L_*, the bolt-ons UT_B4_*, the one-phase wide gates
UT_W4_*). Each bench runs in batch mode in a folder of its own, out/run/<bench>[_<freq>][_rst]/ by default (tools/tree4l.py
prepare: the framework and libraries copied beside it, its own gnuplot commands commented out), with a rawfile written for
level scans (--keep-raw keeps it; the copied decks are deleted after the run). --freq is the four-phase power clock's
frequency in Hz, a comma-separated list: each bench runs at each frequency (without it, at the bench's own, 10 MHz; the deck
is given half: tools/tree4l.py, CYCLES_PER_PERIOD). --rst runs it with rst=1: reset transistors in place of the .ic.
Reported per run: each check's UNITTEST line and coverage (UTCOVER), the CSV TOTAL rows, the deck's UTENERGY line (per
period of eight ticks) and the energy per clock cycle (half of it), SIM COMPLETE, and any UNIT FAIL or SIM ABORTED line.
A bench is ok when ngspice reached SIM COMPLETE, made at least one check, and no check failed. UTCOVER is reported for the
reader and not judged: a bench need not see every input word.

A negative control is a bench built to fail: UT_W4_AO22S, AO22 without its twins, whose stranded charge makes most of its
checks fail. It is reported as "fails, as expected" when it has failures, and as unexpected when it passes. Exit status 1
if any other bench failed or a run's summary is missing, or a negative control passed.
"""

EXPECTED_TO_FAIL = {'UT_W4_AO22S'}
import argparse
import concurrent.futures
import glob
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import LIB, OUT, cleanup, cycle_energy, ngspice, prepare as prepare_run  # noqa: E402


def prepare(bench, work, freq, raw, rst=False):
    name = prepare_run(os.path.join(LIB, bench), work, freq)
    if raw:
        p = os.path.join(work, 'aaend.cir')
        s = open(p, newline='', encoding='utf8').read()
        a = re.search(r'let loop = loop \+ 1\r?\n', s).group(0)
        s = s.replace(a, 'set filetype=binary\r\nwrite xc$&loop+r all\r\n' + a, 1)
        open(p, 'w', newline='', encoding='utf8').write(s)
    if rst:                                      # the simple reset in place of the .ic (gen4l's rst parameter)
        p = os.path.join(work, name)
        s = open(p, newline='').read()
        s, n = re.subn(r'(\s)rst=0(\s)', r'\1rst=1\2', s, count=1)
        if not n:
            raise SystemExit(f'{bench}: no rst=0 parameter to set')
        open(p, 'w', newline='').write(s)
    return name


def run(bench, freq, args):
    stem = os.path.splitext(bench)[0] + (f'_{freq}' if freq else '') + ('_rst' if args.rst else '')
    work = os.path.join(args.work, stem)
    prepare(bench, work, freq, args.keep_raw, args.rst)
    r = subprocess.run([ngspice(), '-b', bench], cwd=work, capture_output=True, text=True, errors='replace')
    log = r.stdout + r.stderr
    open(os.path.join(work, 'log.txt'), 'w').write(log)
    lines = [ln.strip() for ln in log.splitlines() if re.match(r'\s*(UNITTEST|UTCOVER|UTENERGY|UNIT FAIL|SIM ABORTED|SIM COMPLETE)', ln)]
    totals = []
    for f in glob.glob(os.path.join(work, '*+UNITTEST.csv')):
        for ln in open(f, errors='replace'):
            w = ln.strip().split(',')
            if len(w) > 9 and w[1].lower() == 'total':          # the case differs between ngspice versions (42: TOTAL)
                totals.append((w[2], int(w[7]), int(w[9])))
    cleanup(work, bench)                          # the copied decks (about 100 MB a bench); the bench, log, CSVs and rawfile stay
    ok = (r.returncode == 0 and any(ln.startswith('SIM COMPLETE') for ln in lines) and totals
          and all(n > 0 and f == 0 for _, n, f in totals) and not any(ln.startswith(('UNIT FAIL', 'SIM ABORTED')) for ln in lines))
    return stem, r.returncode, lines, sorted(set(totals)), ok


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('benches', nargs='*')
    ap.add_argument('--freq', help='power-clock frequencies in Hz, comma-separated (default: the bench\'s own, 10e6)')
    ap.add_argument('--work', default=os.path.join(OUT, 'run'))
    ap.add_argument('--keep-raw', action='store_true')
    ap.add_argument('--rst', action='store_true', help='run with rst=1: reset transistors in place of the .ic')
    ap.add_argument('-j', type=int, default=4)
    a = ap.parse_args(argv)
    benches = [os.path.basename(b) for b in a.benches] or sorted(os.path.basename(p) for p in glob.glob(os.path.join(LIB, 'UT_*.cir')))
    jobs = [(b, f) for b in benches for f in (a.freq.split(',') if a.freq else [None])]
    bad = 0
    with concurrent.futures.ThreadPoolExecutor(a.j) as ex:
        for (b, _), (stem, rc, lines, totals, ok) in zip(jobs, ex.map(lambda bf: run(bf[0], bf[1], a), jobs)):
            control = os.path.splitext(b)[0] in EXPECTED_TO_FAIL
            complete = rc == 0 and any(ln.startswith('SIM COMPLETE') for ln in lines)
            if control:
                good = complete and not ok and any(f for _, _, f in totals)
                verdict = ('ok: fails, as expected (negative control)' if good else
                           'UNEXPECTED: a negative control that passed' if ok else 'FAILED (did not complete)')
            else:
                good, verdict = ok, 'ok' if ok else 'FAILED'
            print(f'{stem}: {verdict} (ngspice exit {rc})')
            for ln in lines:
                print('   ' + ln)
            for ln in cycle_energy(lines):
                print('   ' + ln)
            for lab, n, f in totals:
                print(f'   CSV total {lab}: {n} checks, {f} failures')
            bad += not good
    print(f'{len(jobs) - bad} of {len(jobs)} runs ok')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
