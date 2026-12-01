"""sched_cmp.py -- straightforward vs advanced schedule: Zulehner-19's AIG ring and the fanout-1 merged bolt-ons (s given),
counted.

    python synth/sched_cmp.py [S]
"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ('lib', 'synth', 'draw', 'tools')]
from tree4l import AIG  # noqa: E402
import count_merge4l as cm
from count2lal import OIG, pipelined
s = int(sys.argv[1]) if len(sys.argv) > 1 else 4
ours = {'ti74181': 7760, 'c880': 76944, 'mac8': 177552}
names = list(cm.TABLE1) + list(ours)
print(f'{"name":8} {"Z sf":>9} {"Z adv":>9} {"Z sf/adv":>8} {"bolt sf":>9} {"bolt adv":>9} {"b sf/adv":>8} {"Zsf/bsf":>8} {"Zadv/badv":>9}')
import math
g1 = g2 = g3 = g4 = 1.0
for n in names:
    g = cm.aiger.read(os.path.join(AIG, n + '.aag'))
    o = OIG(g)
    zsf = 16 * pipelined(o, None)
    zadv = min(16 * pipelined(o, k) for k in range(2, 11))
    O, r, lv = cm.build(g, s)
    bsf = cm.schedule(g, O, r, lv, None)[0]
    badv = min(cm.schedule(g, O, r, lv, k)[0] for k in range(2, 11))
    print(f'{n:8} {zsf:>9,} {zadv:>9,} {zsf/zadv:>7.2f}x {bsf:>9,} {badv:>9,} {bsf/badv:>7.2f}x {zsf/bsf:>7.2f}x {zadv/badv:>8.2f}x', flush=True)
    g1 *= zsf/zadv; g2 *= bsf/badv; g3 *= zsf/bsf; g4 *= zadv/badv
m = len(names); print(f'{"geomean":8} {"":>9} {"":>9} {g1**(1/m):>7.2f}x {"":>9} {"":>9} {g2**(1/m):>7.2f}x {g3**(1/m):>7.2f}x {g4**(1/m):>8.2f}x')
