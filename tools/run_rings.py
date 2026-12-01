"""run_rings.py -- run the benchmark rings (benchmarks/W4_<NAME>_K<K>/) in ngspice, smallest first, a few at a time.

    python tools/run_rings.py NAME [NAME ...] | all  [--freq 10e6[,2e6,...]] [--periods auto|P] [--min-checks 4]
                              [--klu] [--gui] [--slots 3] [--limit-gb 8] [--reclaim]
    python tools/run_rings.py --status          every ngspice running: its ring, and with --gui the percentage in its title

NAME is a benchmark (apex5, ti74181, ...: the ring mapped with K = 5) or NAME_k4 for a ring mapped with another K
(ti74181_k4); all is every ring in benchmarks/. NAME may also be the path of another ring deck ending in .cir, such as
[Zulehner-19]'s construction that synth/synth4l.py writes (out/synth4l/S4_O64_K2/S4_O64_K2.cir); its run folder is named
after the deck. --freq is the four-phase power clock's frequency in Hz (the deck gets half:
tools/tree4l.py, CYCLES_PER_PERIOD). Each run has a folder of its own, out/run/W4_<NAME>_K<K>_<freq>_p<P>[_klu]/
(tools/tree4l.py prepare), and leaves its log.txt there; a line per run goes to out/run/rings.log as it starts and as it
finishes, with its checks and its energy per clock cycle. A run passes when ngspice reached the end of the simulation
(SIM COMPLETE) and every check passed; the command exits 1 unless every run passed.

  --periods auto (the default) gives each ring the fewest periods (at least 2) whose check loop covers --min-checks cycles: a
      ring of depth N checks 2*periods - X cycles, X = 2N/4 + 1, read from its while line.
  --klu adds .options klu: on a 6,832 t-gate ring it gave the same checks and energy as ngspice's default solver, 19x faster.
      KLU has given silently wrong answers on other circuits, so cross-check one bench against the default solver first.
  --gui runs the Windows GUI build in batch mode (ngspice.exe -b -o log.txt): its window title shows the transient's percentage.
  --slots: runs at a time; re-read every poll from out/run/rings.slots, so writing a new number there grows or shrinks the
      queue. ngspice's num_threads (th.cir) parallelizes only device evaluation: a run keeps about 1.3 cores busy, so about one
      run per physical core is right.
  --limit-gb: each ngspice process may commit this much at most (a Windows job; tree4l.limit_memory).
Restart after a shutdown: the same command. A run whose folder holds a log of a run that passed, made from the same inputs,
is not run again: the folder's INPUTS.sha256 fingerprints the bench and every file it includes (followed through its .inc
lines, th.cir among them; a library it does not include is left out), the clock, the periods, the solver and the contents
of the ngspice executable, and a change to any of them runs it again. A run passes only with at least one check. ngspice cannot resume a
run partway, so a run that was stopped, or that failed, starts again. A folder holding CLAIMED belongs to another run_rings
and is left alone (after a shutdown, --reclaim); a run left alone has no verdict, so the command then exits 1.
"""
import argparse
import glob
import hashlib
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import (BENCHMARKS, COMMON, OUT, cleanup, deck_files, limit_memory, ngspice, ngspice_gui,  # noqa: E402
                    prepare, summary)

RUNS = os.path.join(OUT, 'run')


def ring(name):
    """the ring's folder name for NAME or NAME_k<K>: W4_<NAME>_K<K>; for a deck's path, the deck's name"""
    if name.lower().endswith('.cir'):
        return os.path.splitext(os.path.basename(name))[0]
    m = re.fullmatch(r'(.+)_k(\d+)', name.lower())
    base, K = (m.group(1), m.group(2)) if m else (name.lower(), '5')
    return f'W4_{base.upper()}_K{K}'


def bench_path(name):
    if name.lower().endswith('.cir'):
        return os.path.abspath(name)
    bench = ring(name)
    return os.path.join(BENCHMARKS, bench, bench + '.cir')


def passed(log):
    """the run reached the end of its simulation, made at least one check, and every check passed"""
    counts = [(int(m.group(1)), int(m.group(2)))
              for m in re.finditer(r'UNITTEST\s+\S+\s+(\d+) checks\s+(\d+) failures', log)]
    return ('SIM COMPLETE' in log and bool(counts) and all(n > 0 and f == 0 for n, f in counts)
            and not re.search(r'UNIT FAIL|SIM ABORTED|is not available|" invalid', log))


def included(path):
    """the bench and every file it includes, followed through its .inc/.include lines (all of them, whatever .if they sit
    in), as the run folder will hold them: the framework and libraries, and th.cir (or the template prepare copies)"""
    th = os.path.join(COMMON, 'th.cir')
    avail = {os.path.basename(p).lower(): p for p in deck_files()}
    avail['th.cir'] = th if os.path.isfile(th) else os.path.join(COMMON, 'th_template.cir')
    seen, todo = [], [path]
    while todo:
        p = todo.pop(0)
        if p in seen:
            continue
        seen.append(p)
        for m in re.finditer(rb'^[ \t]*\.inc(?:lude)?[ \t]+"?([^"\s]+)', open(p, 'rb').read(), re.M | re.I):
            q = avail.get(os.path.basename(m.group(1).decode(errors='replace')).lower())
            if q and q not in seen:
                todo.append(q)
    return seen


_EXE_HASH = {}


def fingerprint(path, f, P, klu, exe):
    """what a run's verdict depends on: the bench and the files it includes (not a library it does not), the clock, the
    periods, the solver and the ngspice program itself (the contents of its executable)"""
    if exe not in _EXE_HASH:
        _EXE_HASH[exe] = hashlib.sha256(open(exe, 'rb').read()).hexdigest()
    h = hashlib.sha256()
    for p in included(path):
        h.update(os.path.basename(p).encode() + b'\0' + open(p, 'rb').read() + b'\0')
    h.update(f'{f} {P} {"klu" if klu else "default"} {_EXE_HASH[exe]}'.encode())
    return h.hexdigest()


def tgates(path):
    m = re.search(r't-gates built (\d+)', open(path, errors='replace').read(4000))
    return int(m.group(1)) if m else 0


def auto_periods(path, min_checks):
    m = re.search(r'while utk lt 2\*prds - (\d+)', open(path, errors='replace').read())
    return max(2, -(-(min_checks + int(m.group(1))) // 2))


def status():
    ps = ("Get-CimInstance Win32_Process -Filter \"Name like 'ngspice%'\" | % { $p = Get-Process -Id $_.ProcessId; "
          "'{0}|{1}|{2:N2}|{3:N1}|{4}' -f $_.ProcessId, $p.MainWindowTitle, ($p.WorkingSet64/1GB), "
          "((Get-Date) - $p.StartTime).TotalHours, $_.CommandLine }")
    out = subprocess.run(['powershell', '-NoProfile', '-c', ps], capture_output=True, text=True).stdout
    for ln in out.splitlines():
        if ln.count('|') >= 4:
            pid, title, gb, h, cmd = ln.split('|', 4)
            m = re.search(r'W4_(\w+?_K\d+)', cmd)
            pct = re.search(r'([\d.]+%)', title)
            what = pct.group(1) if pct else '(console build)' if 'ngspice_con' in cmd else (title.strip() or '(reading the deck)')
            print(f'{pid:>6} {m.group(1).lower() if m else "?":8} {what:>26}  {gb} GB  {h} h')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('names', nargs='*')
    ap.add_argument('--freq', default='10e6', help='power-clock frequencies in Hz, comma-separated (default 10e6)')
    ap.add_argument('--periods', default='auto')
    ap.add_argument('--min-checks', type=int, default=4)
    ap.add_argument('--klu', action='store_true')
    ap.add_argument('--gui', action='store_true')
    ap.add_argument('--slots', type=int, default=3)
    ap.add_argument('--limit-gb', type=float, default=8.0)
    ap.add_argument('--poll', type=float, default=30)
    ap.add_argument('--reclaim', action='store_true')
    ap.add_argument('--status', action='store_true')
    a = ap.parse_args()
    if a.status:
        return status()
    names = a.names
    if names == ['all']:
        names = []
        for p in glob.glob(os.path.join(BENCHMARKS, 'W4_*_K*')):
            base, K = os.path.basename(p)[3:].rsplit('_K', 1)
            names.append(base.lower() + ('' if K == '5' else f'_k{K}'))
    if not names:
        ap.error('name the rings, or all')
    exe = ngspice_gui() if a.gui else ngspice()
    if a.gui and not exe:
        sys.exit('--gui: no ngspice.exe (the Windows GUI build) beside the console build')
    print('memory cap', a.limit_gb, 'GB per process:', limit_memory(a.limit_gb), flush=True)
    os.makedirs(RUNS, exist_ok=True)
    slots_file, log_file = os.path.join(RUNS, 'rings.slots'), os.path.join(RUNS, 'rings.log')
    open(slots_file, 'w').write(f'{a.slots}\n')
    jobs = []
    for n in sorted(names, key=lambda n: tgates(bench_path(n))):
        path = bench_path(n)
        P = auto_periods(path, a.min_checks) if a.periods == 'auto' else int(a.periods)
        for f in a.freq.split(','):
            jobs.append((n, path, f, P, os.path.join(RUNS, f'{ring(n)}_{f}_p{P}' + ('_klu' if a.klu else ''))))

    def note(txt):
        print(txt, end='', flush=True)
        with open(log_file, 'a') as lg:
            lg.write(f'{time.strftime("%Y-%m-%d %H:%M")} {txt}')
    note(f'== {len(jobs)} runs: {" ".join(f"{n}:{f}:p{P}" for n, _, f, P, _ in jobs)}{" KLU" if a.klu else ""}'
         f'{" GUI" if a.gui else ""}, {a.limit_gb} GB cap\n')
    todo, running, failed, left = list(jobs), {}, [], []
    while todo or running:
        for key, (p, t0, bench, job) in list(running.items()):
            if p.poll() is None:
                continue
            del running[key]
            n, path, f, P, work = job
            if not a.gui:
                p.logf.close()
            log = open(os.path.join(work, 'log.txt'), errors='replace').read()
            cleanup(work, bench)
            os.remove(os.path.join(work, 'CLAIMED'))
            ok = p.returncode == 0 and passed(log)
            if not ok:
                failed.append(n)
            note(f'{n} at clock {f} Hz ({tgates(path):,} t-gates, {P} periods): {"passed" if ok else "FAILED"}, exit '
                 f'{p.returncode}, {(time.time() - t0) / 3600:.2f} h\n' + ''.join(f'   {k}\n' for k in summary(log)))
        try:
            slots = int(open(slots_file).read().split()[0])
        except (OSError, ValueError, IndexError):
            slots = a.slots
        while todo and len(running) < slots:
            job = todo.pop(0)
            n, path, f, P, work = job
            old, fp = os.path.join(work, 'log.txt'), fingerprint(path, f, P, a.klu, exe)
            fp_file = os.path.join(work, 'INPUTS.sha256')
            if os.path.exists(old) and not os.path.exists(os.path.join(work, 'CLAIMED')):
                same = os.path.exists(fp_file) and open(fp_file).read().split()[:1] == [fp]
                if same and passed(open(old, errors='replace').read()):
                    note(f'{n} at clock {f} Hz: passed before, same inputs ({os.path.relpath(work, ROOT)})\n')
                    continue
                note(f'{n} at clock {f} Hz: an earlier run ' + ('did not pass' if same else 'had other inputs, or none recorded')
                     + '; running it again\n')
            if os.path.exists(os.path.join(work, 'CLAIMED')) and not a.reclaim:
                note(f'{n} at clock {f} Hz: claimed by another run_rings, left alone (no verdict)\n')
                left.append(n)
                continue
            bench = prepare(path, work, f)
            open(fp_file, 'w').write(f'{fp}  bench and its includes, clock {f} Hz, {P} periods, '
                                     f'{"KLU" if a.klu else "default solver"}, {os.path.basename(exe)}\n')
            open(os.path.join(work, 'CLAIMED'), 'w').write(f'{os.getpid()} {time.ctime()}\n')
            s = open(os.path.join(work, bench), newline='').read()
            s, k = re.subn(r'periods=\d+', f'periods={P}', s, count=1)
            assert k == 1, n
            if a.klu:
                ls = s.split('\r\n')
                ls.insert(1, '.options klu                                                $ run_rings.py --klu')
                s = '\r\n'.join(ls)
            open(os.path.join(work, bench), 'w', newline='').write(s)
            if a.gui:
                p = subprocess.Popen([exe, '-b', '-o', 'log.txt', bench], cwd=work)
            else:
                logf = open(os.path.join(work, 'log.txt'), 'w')
                p = subprocess.Popen([exe, '-b', bench], cwd=work, stdout=logf, stderr=subprocess.STDOUT)
                p.logf = logf
            running[(n, f)] = (p, time.time(), bench, job)
            note(f'{n} at clock {f} Hz: started, pid {p.pid}, {P} periods\n')
        if todo or running:
            time.sleep(a.poll)
    note(f'== {len(jobs) - len(failed) - len(left)} of {len(jobs)} runs passed' + (f'; FAILED: {" ".join(failed)}' if failed else '')
         + (f'; left alone, no verdict: {" ".join(left)}' if left else '') + '\n')
    return 1 if failed or left else 0


if __name__ == '__main__':
    sys.exit(main())
