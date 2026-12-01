"""find_words.py -- directed check words for a benchmark's static checks, benchmarks/words/<name>.txt.

    python tools/find_words.py NAME [NAME ...] [--words N]      (needs YoWASP Yosys: pip install yowasp-yosys)

Beyond 16 inputs a ring's static check (synth/synth_wide4l.py, synth/synth4l.py) uses random words of mixed bias
(tree4l.check_words), and it stops if an output is seen at only one value, since a ring stuck at that value would pass. Some
outputs are 0, or 1, on almost every word: c2670's G150 is 1 on every one of 65,536 random words at even odds, and at any
of the biases. For each output that N random check words (default 4096) show at one value only, this asks Yosys's SAT
solver for a word that gives the other value (sat -prove on the benchmark's BLIF, or on its kept LUT mapping when Yosys
cannot read the BLIF), checks that word against the BLIF here, and writes it to benchmarks/words/<name>.txt: one word per
line, in the BLIF's input order, with the output and value it shows as a comment. The file is kept, so the static checks
need no Yosys. An output that SAT proves constant is reported and gets no word: the synthesizer treats it as a constant
when ABC does, and otherwise the check stops on it.
"""
import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import BLIF, MAPPED, WORDS, check_words  # noqa: E402
from synth_wide4l import eval_sop, read_sop        # noqa: E402

YOSYS = 'import sys; from yowasp_yosys import run_yosys; sys.exit(run_yosys(sys.argv[1:]))'


def sat_word(blif, out, value, ins):
    """A word on which out is not value, from Yosys's sat -prove; None if Yosys proves out == value on every word."""
    r = subprocess.run([sys.executable, '-c', YOSYS, '-p',
                        f'read_blif {blif}; hierarchy -auto-top; flatten; sat -prove {out} {value} -show-inputs'],
                       capture_output=True, text=True, cwd=ROOT, timeout=3600)
    if 'SUCCESS!' in r.stdout:
        return None
    if 'FAIL!' not in r.stdout or 'Signal Name' not in r.stdout:
        raise RuntimeError(f'Yosys on {blif}, {out}: {(r.stdout + r.stderr)[-600:]}')
    vals = {}
    for ln in r.stdout[r.stdout.index('Signal Name'):].splitlines():
        m = re.match(r'\s+\\(\S+)\s+(\d+)\s', ln)
        if m:
            vals[m.group(1)] = int(m.group(2))
    return tuple(vals.get(x, 0) for x in ins)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('names', nargs='+')
    ap.add_argument('--words', type=int, default=4096, help='random check words to look through first (default 4096)')
    a = ap.parse_args()
    os.makedirs(WORDS, exist_ok=True)
    for name in a.names:
        path = os.path.join(BLIF, name + '.blif')
        bi, bo, sop = read_sop(open(path).read())
        seen = {o: set() for o in bo}
        for w in check_words(len(bi), a.words, 2)[0]:
            r = eval_sop(sop, bi, w)
            for o in bo:
                seen[o].add(r[o])
        one = [o for o in bo if len(seen[o]) < 2]
        lines, consts = [], []
        for o in one:
            v = min(seen[o])
            w = None
            for src in (path, os.path.join(MAPPED, f'{name}_K5.blif')):
                try:
                    w = sat_word(os.path.relpath(src, ROOT).replace(os.sep, '/'), o, v, bi)
                    break
                except RuntimeError as e:
                    if src != path:
                        raise
                    print(f'  {name}: Yosys cannot read the BLIF ({str(e).strip().splitlines()[-1][:80]}); using the LUT mapping')
            if w is None:
                consts.append(f'{o}={v}')
                continue
            got = eval_sop(sop, bi, w)[o]
            if got == v:
                raise SystemExit(f'{name}: the SAT word for {o} gives {got} in the BLIF, not {1 - v}')
            lines.append(''.join(map(str, w)) + f'  # {o}={1 - v}')
        print(f'{name}: {len(bi)} inputs; of {len(bo)} outputs, {len(one)} at one value in {a.words} random words: '
              f'{len(lines)} words found' + (f', constant: {" ".join(consts)}' if consts else ''))
        out = os.path.join(WORDS, name + '.txt')
        if lines:
            with open(out, 'w', newline='\n') as f:
                f.write(f'# {name}: directed check words, one per line in the BLIF\'s input order (tools/find_words.py)\n')
                f.write('\n'.join(lines) + '\n')
            print(f'  wrote {os.path.relpath(out, ROOT)}')
        elif os.path.exists(out):
            os.remove(out)
            print(f'  removed {os.path.relpath(out, ROOT)}: no output needs a word')


if __name__ == '__main__':
    main()
