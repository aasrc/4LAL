"""lutmap.py -- LUT mapping with ABC, and reading the result.

A benchmark is LUT-mapped with ABC (strash; dc2; if -K K), in the YoWASP build of Yosys (pip install yowasp-yosys):
every K-input lookup table becomes one bolt-on in synth_wide4l.py. abc_luts writes nothing; make_lut_blif.py keeps
its output in benchmarks/mapped/, so a ring can be rebuilt without Yosys.
"""
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import BLIF  # noqa: E402

DUMMY_V = 'module d(input a, input b, output y); assign y = a & b; endmodule\n'


def abc_luts(name, K):
    """LUT-mapped BLIF text of benchmarks/blif/<name>.blif (ABC runs inside YoWASP's sandbox, which sees only the current
    folder and below: so it runs in benchmarks/blif/)."""
    from yowasp_yosys import run_yosys
    cwd = os.getcwd()
    os.chdir(BLIF)
    try:
        with tempfile.TemporaryDirectory(dir=BLIF) as tmp:
            rel = os.path.basename(tmp)
            with open(os.path.join(rel, 'd.v'), 'w') as f:
                f.write(DUMMY_V)
            with open(os.path.join(rel, 'r.abc'), 'w', newline='\n') as f:
                f.write('read_blif %s.blif\nstrash\ndc2\nif -K %d\nwrite_blif %s/o.blif\n' % (name, K, rel))
            run_yosys(['-q', '-p', 'read_verilog %s/d.v; techmap; abc -script %s/r.abc' % (rel, rel)])
            with open(os.path.join(rel, 'o.blif')) as f:
                return f.read()
    finally:
        os.chdir(cwd)


def read_luts(text):
    """(inputs, outputs, {lut: (fanins, truth table)}); bit j of a truth-table index is fanin j."""
    text = text.replace('\r', '').replace('\\\n', ' ')
    ins, outs, luts, cur = [], [], {}, None
    for line in text.split('\n'):
        tok = line.split('#')[0].split()
        if not tok:
            continue
        if tok[0] == '.inputs':
            ins += tok[1:]
        elif tok[0] == '.outputs':
            outs += tok[1:]
        elif tok[0] == '.names':
            cur = [tok[-1], tok[1:-1], []]
            luts[cur[0]] = cur
        elif tok[0].startswith('.'):
            cur = None
        else:
            cur[2].append((tok[0], tok[1]) if cur[1] else ('', tok[0]))
    res = {}
    for name, (_, fanins, rows) in luts.items():
        n = len(fanins)
        on = rows[0][1] == '1' if rows else False
        tt = []
        for p in range(1 << n):
            hit = any(all(c == '-' or int(c) == (p >> j) & 1 for j, c in enumerate(cube)) for cube, _ in rows)
            tt.append(int(hit == on) if rows else 0)
        res[name] = (fanins, tt)
    return ins, outs, res


def levels(ins, luts):
    lev = {i: 0 for i in ins}

    def L(s):
        if s not in lev:
            fanins, _ = luts[s]
            lev[s] = 1 + max([L(x) for x in fanins], default=-1)
        return lev[s]
    for s in luts:
        L(s)
    return lev


def cone(out, ins, luts):
    seen, sup, stack = [], set(), [out]
    while stack:
        s = stack.pop()
        if s in ins:
            sup.add(s)
            continue
        if s in seen:
            continue
        seen.append(s)
        stack += luts[s][0]
    return seen, sup


def evaluate(luts, ins, word):
    val = dict(word)

    def ev(s):
        if s not in val:
            fanins, tt = luts[s]
            val[s] = tt[sum(ev(x) << j for j, x in enumerate(fanins))]
        return val[s]
    return ev


def safe(s):
    """a line name usable in SPICE node names and ngspice vectors"""
    s = re.sub(r'[^A-Za-z0-9]', '', s)
    return s.upper()
