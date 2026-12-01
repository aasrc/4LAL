# Terms and references

Part of [aasrc/4LAL](README.md). The terms are defined in [4LAL and bolt-ons](4LAL.md).

## Terms

- **4LAL.** Quad-rail 2LAL: each signal and its negation, each a 2LAL rail pair. In every cycle exactly one of the two pairs
  pulses, and the other stays at rest. Described in [Anantharam-04] (Fig. 2(g) and (h)) and used in [Zulehner-19], unnamed in
  both.
- **Bolt-on.** A circuit that can be attached to 2LAL or 4LAL nodes at a particular tick, without altering the 2LAL or 4LAL
  circuitry that it attaches to. A bolt-on creates new signals (or decomputes existing ones). The bolt-on concept applies to
  both 2LAL and 4LAL, but in 2LAL it cannot overcome 2LAL's inability to form negations: a 2LAL bolt-on computes only
  functions that need no negated input. Defined in [Bolt-ons and their model](4LAL.md#bolt-ons-and-their-model).
- **Clock bolt-on, clocked bolt-on.** A bolt-on whose networks are driven by the clock, as distinct from one whose source is
  a line (steering). Defined in [Bolt-ons and their model](4LAL.md#bolt-ons-and-their-model).
- **Dual rail.** As in [Anantharam-04] and [Zulehner-19]: a 2LAL signal's two wires, T and C, which swing in opposite
  directions so that a t-gate's nFET and pFET are both driven. Every network exists once on each rail, with the same
  topology. "Dual" alone is not used here for the negation network.
- **Frank's form.** The 2LAL and quad-rail gates of [Anantharam-04] (Fig. 2(e) and (h)), as built in this repository's
  4L.cir: an AND's series chain takes its charge from its first input's buffered copy on the same clock, so the node between
  its two t-gates is that copy, a line the register carries anyway.
- **Forward and reverse cascade, ring.** The forward cascade computes. The reverse cascade, its mirror image, decomputes and
  returns every value to rest. A ring closes the two for simulation.
- **In-place update.** A descriptive phrase, not a name: a circuit that replaces a line's value, so that the old line ends
  where the new one begins. It alters the 2LAL stage it attaches to, so it is not a bolt-on, though it may be built from
  two. Not a synonym of steering. Defined in [Bolt-ons and their model](4LAL.md#bolt-ons-and-their-model).
- **Intermediate signal.** The output of an inner gate when a function is built as a tree of 2-input gates, as in
  [Zulehner-19]: a line carried, node by node, until the reverse cascade decomputes it. A bolt-on computes the function in
  one stage and has none.
- **IP unit.** A 2LAL or 4LAL circuit occupying multiple ticks and performing a consistent function. Defined in [Bolt-ons and their model](4LAL.md#bolt-ons-and-their-model).
- **Line.** One signal's chain of nodes, one node per tick: two wires (T and C rails) in 2LAL, four in 4LAL.
- **Negation network.** In 4LAL, the network that drives a line's negation ¬*y*: it conducts when *f* is false. Its
  topology is usually the series-parallel dual of *f*'s network, with literals complemented; an OR of short products
  can have fewer t-gates in series. Defined in [Bolt-ons and their model](4LAL.md#bolt-ons-and-their-model).
- **Setter, retractor.** The paths that set a node and return it to rest. For a register node *k*, the setter is the t-gate
  from node *k*−1 and the retractor the one from node *k*+1. Frank's *saved intermediate value* is a line whose setter is its
  AND's first t-gate, and whose retractor is the next stage or the decomputation.
- **Steering.** A descriptive phrase, not a name: a network whose source is an existing line instead of the clock. It
  routes that line's pulse to *y* or ¬*y*, straight or crossed (swapping the rail pairs, 4LAL only). A steering network
  that leaves its source line running adds a line and is a bolt-on; one that ends its source line is an in-place update.
  Defined in [Bolt-ons and their model](4LAL.md#bolt-ons-and-their-model).
- **t-gate.** A transmission gate: an nFET and a pFET in parallel (two transistors), switched by a dual-rail control. Every
  count in these pages is of t-gates. A position in a drawing's grid, such as **R3C4**, is a *dual-rail t-gate*: one t-gate on
  each rail, T and C (four transistors); "the complement rail of R3C4" is its C-rail t-gate. It would presumably correspond
  to an `XR3C4 ... PASS` in spice.
- **Tick, node *k*.** A tick is a quarter of a power-clock cycle. A line's node *k* is driven by clock phase *k* mod 4 and holds
  its value one tick later than node *k*−1.
- **Twin.** A copy of an existing t-gate logic network where all corresponding pairs of intermediate nodes between the two
  networks are connected together (the connections are drawn as *bridges*). It is the RESET network of charge-recovery logic
  [Younis-94], driven here by the register's copies of the inputs at node *k*+1. Defined in [Bolt-ons and their model](4LAL.md#bolt-ons-and-their-model).

## References

- [Anantharam-04] V. Anantharam, M. He, K. Natarajan, H. Xie, M. P. Frank, "Driving fully-adiabatic logic circuits using
  custom high-Q MEMS resonators," Proc. ESA/VLSI 2004, pp. 5–11. 2LAL (developed at the University of Florida in 2000),
  its gates, and quad-rail signaling.
- [Koller-92] J. G. Koller, W. C. Athas, "Adiabatic switching, low energy computing, and the physics of storing and erasing
  information," Proc. PhysComp '92 (Workshop on Physics and Computation), Dallas, 1992, pp. 267–270.
- [Zulehner-19] A. Zulehner, M. P. Frank, R. Wille, "Design automation for adiabatic circuits," ASP-DAC 2019
  (arXiv:1809.02421).
- [S2LAL] M. P. Frank, R. W. Brocato, B. D. Tierney, N. A. Missert, A. H. Hsia, "Reversible computing with fast, fully static,
  fully adiabatic CMOS," IEEE ICRC 2020, pp. 1–8 (arXiv:2009.00448).
- [Cuccaro-04] S. A. Cuccaro, T. G. Draper, S. A. Kutin, D. P. Moulton, "A new quantum ripple-carry addition circuit,"
  2004 (arXiv:quant-ph/0410184).
- [Frank-99] M. P. Frank, *Reversibility for Efficient Computing*, Ph.D. thesis, MIT, 1999.
- [Rengarajan-21] K. S. Rengarajan, S. Mondal, R. Kapre, "Challenges to adopting adiabatic circuits for systems-on-a-chip,"
  IET Circuits, Devices & Systems 15(6), pp. 581–593, 2021 (doi:10.1049/cds2.12053).
- [Thornton-26] M. A. Thornton, "RENESIS: Energy-aware synthesis of adiabatic logic from irreversible netlists,"
  arXiv:2608.17139v2, August 2026. Open-source tool: github.com/mitch-thornton/renesis-low-energy-circuit-synthesis.
- [Ushioda-26] Yuya Ushioda, *Design automation and optimization of fully pipelined 2LAL adiabatic logic circuits*, Ph.D. thesis, JAIST, 2026.
- [Younis-94] S. G. Younis, *Asymptotically Zero Energy Computing Using Split-Level Charge Recovery Logic*, Ph.D. thesis,
  MIT, 1994 (AI-TR-1500). CRL and SCRL; Section 3.2.1, the fully symmetric CRL gate, has the RESET network that a bolt-on's
  twin repeats.
- [Landauer-61] R. Landauer, "Irreversibility and heat generation in the computing process," IBM J. Res. Dev. 5(3),
  pp. 183–191, 1961.
- [RevLib] R. Wille, D. Große, L. Teuber, G. W. Dueck, R. Drechsler, "RevLib: An online resource for reversible functions
  and reversible circuits," Proc. ISMVL 2008, pp. 220–225.

### The benchmark circuits

- [LGSynth91] S. Yang, *Logic Synthesis and Optimization Benchmarks User Guide, Version 3.0*, MCNC, 1991. Most circuits of
  [Zulehner-19] Table 1.
- [IWLS93] K. McElvain, *IWLS'93 Benchmark Set: Version 4.0*, 1993.
- [ISCAS-85] F. Brglez, H. Fujiwara, "A neutral netlist of 10 combinational benchmark circuits and a target translator in
  Fortran," Proc. ISCAS 1985. c880, c2670, c5315, c7552.
- [Hansen-99] M. C. Hansen, H. Yalcin, J. P. Hayes, "Unveiling the ISCAS-85 benchmarks: a case study in reverse
  engineering," IEEE Design & Test 16(3), 1999. The 74181 (`tools/make_ti74181.py`).
- [Fiser] P. Fišer's benchmark collection, https://ddd.fit.cvut.cz/www/prj/Benchmarks/, from which `tools/fetch_bench.py`
  downloads the BLIF files (they are not redistributed here).
