"""make_lut_blif.py -- the K-LUT mappings that synth_wide4l.py reads, benchmarks/mapped/<name>_K<K>.blif, made with ABC
(YoWASP Yosys: pip install yowasp-yosys) from benchmarks/blif/<name>.blif. An existing mapping is kept.

    python synth/make_lut_blif.py NAME [NAME ...] [--K 5]
"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import MAPPED  # noqa: E402
import lutmap  # noqa: E402
args = sys.argv[1:]
K = 5
if '--K' in args:
    i = args.index('--K'); K = int(args[i + 1]); del args[i:i + 2]
for name in args:
    p = os.path.join(MAPPED, f'{name}_K{K}.blif')
    if not os.path.exists(p):
        open(p, 'w').write(lutmap.abc_luts(name, K))
    print(name, 'ok')
