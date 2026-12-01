"""make_aig.py -- the and-inverter graphs of the benchmarks, made with ABC as Zulehner-19 made theirs (section 6: dc2).

For each benchmark this runs  read_blif blif/<name>.blif; strash; dc2; write_aiger aig/<name>.aig  in benchmarks/ and keeps
an ASCII copy, benchmarks/aig/<name>.aag, which count2lal.py, synth4l.py and the counting scripts read. The repository
keeps the .aag files, so those run without ABC.

ABC comes from YoWASP Yosys (pip install yowasp-yosys): a WebAssembly Yosys with ABC linked in, so no compiler is needed.
ABC is reached through Yosys's abc pass with a script file; Yosys is given a one-gate dummy module to have something to
hand ABC, and the script's own read_blif replaces it. YoWASP sees only the current folder and below, so every path is
relative to benchmarks/.

    python tools/make_aig.py [name ...]       (default: every benchmarks/blif/*.blif)
"""
import glob
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
import aiger  # noqa: E402
from tree4l import BENCHMARKS  # noqa: E402

DUMMY_V = 'module d(input a, input b, output y); assign y = a & b; endmodule\n'


def main(argv):
    from yowasp_yosys import run_yosys
    os.chdir(BENCHMARKS)
    os.makedirs('aig', exist_ok=True)
    names = argv or sorted(os.path.splitext(os.path.basename(p))[0] for p in glob.glob('blif/*.blif'))
    with tempfile.TemporaryDirectory(dir=BENCHMARKS) as tmp:
        rel = os.path.basename(tmp)
        with open(os.path.join(tmp, 'd.v'), 'w') as f:
            f.write(DUMMY_V)
        for name in names:
            script = os.path.join(rel, 'run.abc')
            with open(script, 'w', newline='\n') as f:
                f.write(f'read_blif blif/{name}.blif\nstrash\ndc2\nwrite_aiger aig/{name}.aig\n')
            if os.path.exists(f'aig/{name}.aig'):
                os.remove(f'aig/{name}.aig')
            run_yosys(['-q', '-p', f'read_verilog {rel}/d.v; techmap; abc -script {script.replace(os.sep, "/")}'])
            if not os.path.exists(f'aig/{name}.aig'):
                print(f'{name}: ABC wrote no AIG')
                continue
            g = aiger.read(f'aig/{name}.aig')
            aiger.write_aag(g, f'aig/{name}.aag')
            os.remove(f'aig/{name}.aig')
            print('%-8s PI %3d  PO %3d  AND %5d' % (name, g.ni, g.no, g.na))


if __name__ == '__main__':
    main(sys.argv[1:])
