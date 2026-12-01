"""tree4l.py -- the repository's folders, and what every script that runs ngspice shares.

Each script puts lib/, synth/, draw/ and tools/ on its import path and imports from here:

    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
    from tree4l import ...

Generated decks go where they are kept (lib/, benchmarks/); everything else a script writes goes under out/, which
is not part of the repository (.gitignore): run folders, logs, drawings of the rings. The benchmarks' BLIF files are
fetched into benchmarks/blif/ (tools/fetch_bench.py), also not part of the repository.
"""
import ctypes
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMMON = os.path.join(ROOT, 'common')          # the deck framework: aa.cir, aaend.cir, 2L.cir, model cards
LIB = os.path.join(ROOT, 'lib')                # 4L.cir, 4Lb.cir, 4Lw.cir, 4Lw2.cir and the unit-test benches
BENCHMARKS = os.path.join(ROOT, 'benchmarks')  # one folder per ring, W4_<NAME>_K<K>/
BLIF = os.path.join(BENCHMARKS, 'blif')        # fetched, not kept
MAPPED = os.path.join(BENCHMARKS, 'mapped')    # the LUT mappings, <name>_K<K>.blif (ABC's output, kept)
AIG = os.path.join(BENCHMARKS, 'aig')          # and-inverter graphs, <name>.aag (ABC's dc2, tools/make_aig.py; kept)
OUT = os.path.join(ROOT, 'out')                # everything else a script writes
WORDS = os.path.join(BENCHMARKS, 'words')      # directed check words, <name>.txt (tools/find_words.py; kept)

# A static check beyond 2^16 input words uses random words, and at even odds an output such as o64's (an OR of 65 products)
# is 1 on every one of them, so a ring stuck at 1 would pass. The bits of word i are 1 with probability BIASES[i % 5] / 16.
BIASES = (8, 1, 15, 4, 12)


def check_words(ni, n, seed, name=None):
    """The input words of a static check, and how many of them are directed: every word when there are at most n; otherwise
    the benchmark's directed words (WORDS/<name>.txt, in its BLIF's input order) and n random words of mixed bias
    (BIASES), Random(seed)."""
    import itertools
    import random
    if 2 ** ni <= n:
        return list(itertools.product((0, 1), repeat=ni)), 0
    kept = []
    path = os.path.join(WORDS, f'{name}.txt') if name else None
    if path and os.path.exists(path):
        for ln in open(path):
            bits = ln.split('#')[0].strip()
            if bits:
                assert len(bits) == ni and set(bits) <= {'0', '1'}, f'{path}: {bits[:20]}... is not a word of {ni} bits'
                kept.append(tuple(int(b) for b in bits))
    rnd = random.Random(seed)
    return kept + [tuple(int(rnd.randrange(16) < BIASES[i % len(BIASES)]) for _ in range(ni)) for i in range(n)], len(kept)


def both_values(seen, consts=()):
    """The outputs that a static check saw at only one value (seen: output -> set of values), constants left out: a ring
    stuck at that value would have passed, so the check stops and says how to add a word that shows the other."""
    one = sorted(o for o, v in seen.items() if len(v) < 2 and o not in consts)
    if one:
        raise SystemExit(f'the check words never show {", ".join(f"{o}={1 - min(seen[o])}" for o in one[:8])}'
                         f'{" ..." if len(one) > 8 else ""}: a ring stuck at one value would pass; add a word for each '
                         f'with tools/find_words.py (needs Yosys)')


def out(*parts):
    """A path under out/, its folder made."""
    p = os.path.join(OUT, *parts)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def ngspice():
    """The ngspice to run: $NGSPICE, else the console build or ngspice on the PATH, else ~/spice64/bin/ngspice_con.exe
    (the Windows release unpacked in the home folder)."""
    for exe in (os.environ.get('NGSPICE'), shutil.which('ngspice_con'), shutil.which('ngspice'),
                os.path.join(os.path.expanduser('~'), 'spice64', 'bin', 'ngspice_con.exe')):
        if exe and os.path.isfile(exe):
            return exe
    sys.exit('no ngspice found; set NGSPICE to its path')


def ngspice_gui():
    """The Windows GUI build beside the console build (it shows a run's progress in its window title), or None."""
    exe = ngspice()
    gui = os.path.join(os.path.dirname(exe), 'ngspice.exe')
    return gui if os.name == 'nt' and os.path.isfile(gui) else None


def limit_memory(gb):
    """Put this process, and the processes it starts, in a Windows job whose processes may each commit gb at most, so
    that one large run cannot take the machine down. Returns whether it took (always False off Windows)."""
    if os.name != 'nt':
        return False
    import ctypes.wintypes as w

    class BASIC(ctypes.Structure):
        _fields_ = [('PerProcessUserTimeLimit', ctypes.c_int64), ('PerJobUserTimeLimit', ctypes.c_int64),
                    ('LimitFlags', w.DWORD), ('MinimumWorkingSetSize', ctypes.c_size_t),
                    ('MaximumWorkingSetSize', ctypes.c_size_t), ('ActiveProcessLimit', w.DWORD),
                    ('Affinity', ctypes.c_size_t), ('PriorityClass', w.DWORD), ('SchedulingClass', w.DWORD)]

    class IOC(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ('ReadOperationCount', 'WriteOperationCount', 'OtherOperationCount',
                                                   'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]

    class EXT(ctypes.Structure):
        _fields_ = [('BasicLimitInformation', BASIC), ('IoInfo', IOC), ('ProcessMemoryLimit', ctypes.c_size_t),
                    ('JobMemoryLimit', ctypes.c_size_t), ('PeakProcessMemoryUsed', ctypes.c_size_t),
                    ('PeakJobMemoryUsed', ctypes.c_size_t)]

    k = ctypes.WinDLL('kernel32')
    k.CreateJobObjectW.restype = w.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    k.GetCurrentProcess.restype = w.HANDLE
    job = k.CreateJobObjectW(None, None)
    e = EXT()
    e.BasicLimitInformation.LimitFlags = 0x100          # JOB_OBJECT_LIMIT_PROCESS_MEMORY
    e.ProcessMemoryLimit = int(gb * 2 ** 30)
    return bool(job and k.SetInformationJobObject(job, 9, ctypes.byref(e), ctypes.sizeof(e))
                and k.AssignProcessToJobObject(job, k.GetCurrentProcess()))


def deck_files():
    """The files a bench includes, wherever it is run: common/ and lib/'s cell libraries."""
    fs = [os.path.join(COMMON, f) for f in sorted(os.listdir(COMMON))
          if f.endswith(('.cir', '.spice')) or f.startswith('modelcard')]
    return fs + [os.path.join(LIB, f) for f in ('4L.cir', '4Lb.cir', '4Lw.cir', '4Lw2.cir')]


# The deck framework (common/aa.cir) counts a period of eight ticks, for logic families whose stage spans eight. The four-phase power clock
# of 2LAL and 4LAL repeats every four ticks, so one period of the deck holds two clock cycles: a deck's frequency parameter
# (Hz, xl, xh) is half the power clock's frequency, and its UTENERGY line (Ecy) is the energy of two clock cycles. The tools
# and the pages of this repository speak of the power clock: they halve the frequency going in and the energy coming out.
CYCLES_PER_PERIOD = 2


def deck_hz(clock_hz):
    """the deck's frequency parameter for a power-clock frequency in Hz"""
    return f'{float(clock_hz) / CYCLES_PER_PERIOD:g}'


def cycle_energy(lines):
    """'ENERGY per clock cycle' lines for the UTENERGY lines among lines (their Ecy is per period, two clock cycles)"""
    out = []
    for ln in lines:
        m = re.match(r'\s*UTENERGY\s+(\S+).*?Ecy\s+([-0-9.eE+]+)', ln)
        if m:
            out.append(f'ENERGY per clock cycle {float(m.group(2)) / CYCLES_PER_PERIOD * 1e15:.1f} fJ ({m.group(1)})')
    return out


def prepare(path, work, freq=None, extra=()):
    """A run folder for the bench at path: the framework and libraries copied beside it, th.cir made from
    th_template.cir unless common/th.cir exists (the per-machine settings; output kept inside the folder, in gp/), and
    the bench's own gnuplot commented out (a batch run has no screen). freq, the power clock's frequency in Hz, replaces
    the bench's own (the deck is given half of it: see CYCLES_PER_PERIOD). extra: more files to copy beside it. Returns
    the bench's name in the folder."""
    bench = os.path.basename(path)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(os.path.join(work, 'gp', '4LAL'))      # aa.cir's dir4lal, where a bench's plots go
    for p in deck_files() + list(extra):
        if os.path.basename(p) not in ('th_template.cir', bench):
            shutil.copy(p, work)
    th = os.path.join(COMMON, 'th.cir')
    s = open(th if os.path.isfile(th) else os.path.join(COMMON, 'th_template.cir'), newline='',
             encoding='utf8', errors='surrogateescape').read()
    s = re.sub(r'setcs dir = "[^"]*"', 'setcs dir = "gp"', s)
    open(os.path.join(work, 'th.cir'), 'w', newline='', encoding='utf8', errors='surrogateescape').write(s)
    s = open(path, newline='').read()
    lines, off = [], False
    for ln in s.split('\r\n'):
        if re.match(r'\s*gnuplot\s', ln, re.I):
            off = True
            lines.append('* ' + ln)
        elif off and ln.startswith('+'):
            lines.append('* ' + ln)
        else:
            off = False
            lines.append(ln)
    s = '\r\n'.join(lines)
    if freq:
        hz = deck_hz(freq)
        s = re.sub(r'xl=-?[0-9.eE+]+(\s+)xn=1(\s+)xh=-?[0-9.eE+]+',
                   lambda m: f'xl=-{hz}{m.group(1)}xn=1{m.group(2)}xh=-{hz}', s, count=1)
    open(os.path.join(work, bench), 'w', newline='').write(s)
    return bench


def cleanup(work, bench):
    """Remove the copied framework from a run folder once the run is over, keeping the bench and its output."""
    for f in os.listdir(work):
        if f != bench and (f.endswith('.cir') or f.endswith('.spice') or f.startswith('modelcard')):
            os.remove(os.path.join(work, f))


def summary(log):
    """The result lines of a bench's ngspice log, and the count of checks ngspice could not evaluate."""
    bad = sum(1 for ln in log.splitlines() if re.search(r'is not available|" invalid', ln))
    keep = [ln.strip() for ln in log.splitlines()
            if re.match(r'\s*(UNITTEST|UTENERGY|UNIT FAIL|SIM ABORTED|SIM COMPLETE)', ln)]
    return keep + cycle_energy(keep) + ([f'CHECKS INVALID: {bad} lines of the log name a vector that is not there or an '
                                         'expression ngspice refused'] if bad else [])
