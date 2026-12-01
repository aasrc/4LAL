"""capped.py -- run a script with every process it starts capped at GB of memory (a Windows job; tree4l.limit_memory), so a
large build cannot take the machine down:  python tools/capped.py GB script.py args..."""
import os
import runpy
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import limit_memory  # noqa: E402

print('memory cap', sys.argv[1], 'GB:', limit_memory(float(sys.argv[1])), flush=True)
sys.argv = sys.argv[2:]
runpy.run_path(sys.argv[0], run_name='__main__')
