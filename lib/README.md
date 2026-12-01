# 4LAL: the library

Part of [aasrc/4LAL](../README.md). Terms and references are in [REFERENCES.md](../REFERENCES.md); bolt-ons are explained in [4LAL.md](../4LAL.md).

Cells in order of increasing complexity, each with its datasheet, its t-gate drawing and a unit-test bench.

| cell | function | kind | network t-gates / series | status | t-gate drawing |
|---|---|---|---|---|---|
| null bolt-on | the register alone | – | 0 | built and simulated | – |
| NOT | *y* = ¬*a* | rail swap (4LAL) | 0 | built and simulated | [NOT](drawings/BO_NOT.png) |
| CNOT | *t* ^= *c* | steered, in place | 16 / 2 | built and simulated | clock form: [bolt-on](drawings/BO_CNOT.png), [over its nodes](drawings/IP_CNOT.png) |
| Toffoli, and with one or both controls inverted | *t* ^= *a*·*b* (¬*a*·*b*, ¬*a*·¬*b*) | steered, in place | 32 / 3 | built and simulated | clock form: [bolt-on](drawings/BO_TOF.png), [over its nodes](drawings/IP_TOF.png) |
| Peres | *b* ^= *a*; *c* ^= *a*·*b* | steered, in place | 48 / 3 | built and simulated (also the clock form, 160 / 3; Frank's form, 64) | – |
| 3-bit incrementer, decrementer | *x* ± 1 | Peres and NOT | (Frank's form, 64) | built and simulated, Frank's form | – |
| AND2, AND3, AND4 | new line | clock | 6 / 2, 12 / 3, 18 / 4 | AND4 built and simulated (4Lw2.cir, UT_W4_AND4); AND2, AND3 counted; all three built and simulated in the uniform form (16, 24, 32) | [AND2](drawings/BO_AND2.png), [AND3](drawings/BO_AND3.png), [AND4](drawings/BO_AND4.png) |
| OR2, OR3, OR4 | new line | clock | 6 / 2, 12 / 3, 18 / 4 | counted; built and simulated in the uniform form (16, 24, 32) | [OR2](drawings/BO_OR2.png), [OR3](drawings/BO_OR3.png), [OR4](drawings/BO_OR4.png) |
| Fredkin | swap *x*, *z* if *c* | steered, in place | 32 / 2 | built and simulated | – |
| carry-chain element (Cuccaro MAJ) | *a* ^= *c*; *b* ^= *c*; then *c* ^= *a*·*b* | steered, two nodes | 64 / 3 | built and simulated (also the clock form, 224 / 3) | – |
| 4-bit adder | MAJ and UMA chain | IP unit | – | planned | – |
| small multiplier / MAC | *y* = *s* + *a*·*w* | IP unit | – | planned | – |

The drawings show each cell's t-gates in its column of the register ([how to read them](../draw/README.md));
[AO22 in place in a 2LAL column](drawings/W4_BOLTON_AO22.png) is the experiment of `gen_wide4l.py` below.

Counts are network t-gates. The register's own buffers (8 t-gates per line per node) come on top. Where a row gives two
forms, the first count is the cheapest construction and the status says which forms are built. Every cell marked *built and
simulated* passes its unit-test bench in ngspice with the power clock at 2, 10 and 40 MHz on every input word, and with reset
at 10 MHz. The refined
clock forms (AND2 in 6 network t-gates, not 16) are counted, not yet built.

The 3-bit incrementer needs no new cell: *x* + 1 = (¬*a*, *a* ⊕ *b*, *c* ⊕ *a*·*b*) is a Peres gate followed by a NOT on
*a*, which is wiring. The decrementer is the same two cells with every pin taken from the negation rails, since
*x* − 1 = ¬((¬*x*) + 1). It is simulated at 2 to 40 MHz, with every word seen.

## Unit-test benches

    python lib/gen4l.py; python lib/gen_bolton.py; python lib/gen_wide4l.py; python lib/gen_and4.py   # regenerate the decks
    python lib/run_ut4l.py [BENCH.cir ...] [--freq 2e6,10e6,40e6] [--rst]    # run them in ngspice (default: every UT_*.cir)
    python draw/draw4l.py --check; python draw/draw_bolton.py; python draw/draw_ip.py      # check and draw the cells

Each bench is a ring of two columns. Column A holds the cells under test on a register of 4LAL lines. Column B holds cells in
Frank's form that scramble the lines, so that over the run every check sees every input word. Each check compares a cell's
outputs with its function once per clock cycle. The bench also checks that every line returns to the register intact.
Frequencies are those of the four-phase power clock, and energies are for the whole bench (both columns) per clock cycle, as
in [the benchmarks](../benchmarks/README.md#energy).

| bench | cells under test | checks per cell | 2 MHz | 10 MHz | 40 MHz |
|---|---|---|---|---|---|
| UT_4L_BUF | null bolt-on (the register alone) | 10 | – | 2.20 fJ | – |
| UT_B4_ANDNOT | NOT, AND2 | 20, 19 | 4.35 fJ | 8.15 fJ | 29.10 fJ |
| UT_B4_ANDOR | AND3, AND4, OR2, OR3, OR4 | 40 | 11.65 fJ | 26.90 fJ | 98.40 fJ |
| UT_B4_CNOT | CNOT, clock form (two XOR bolt-ons) | 19 | 4.50 fJ | 8.90 fJ | 32.40 fJ |
| UT_B4_SCNOT | CNOT, steered | 19 | 3.65 fJ | 7.60 fJ | 27.55 fJ |
| UT_B4_TOF | Toffoli and its two inverted-control variants, clock form | 19 | 15.00 fJ | 33.95 fJ | 123.8 fJ |
| UT_B4_STOF | the same three, steered | 19 | 11.35 fJ | 27.40 fJ | 100.5 fJ |
| UT_B4_PERES | Peres, clock form | 19 | 9.00 fJ | 20.60 fJ | 75.35 fJ |
| UT_B4_SPERES | Peres, steered | 19 | 6.90 fJ | 16.55 fJ | 60.80 fJ |
| UT_B4_SFRED | Fredkin, steered | 19 | 6.35 fJ | 14.85 fJ | 54.45 fJ |
| UT_B4_MAJ | Cuccaro MAJ, clock form | 19 | 10.60 fJ | 24.05 fJ | 87.80 fJ |
| UT_B4_SMAJ | Cuccaro MAJ, steered | 19 | 7.70 fJ | 19.30 fJ | 70.80 fJ |
| UT_4L_INC3 | 3-bit incrementer and decrementer (Frank's form) | 9 | 6.85 fJ | 14.90 fJ | 53.80 fJ |

In UT_B4_ANDNOT and UT_B4_ANDOR, some outputs float, observed but never read. Others are carried one node and returned to
rest there by a second copy of the same bolt-on (for these, 39 checks in UT_B4_ANDOR). UT_B4_ANDOR runs 40 clock cycles
instead of 20, so that its four-input checks see all 16 words. On the same bench layout, the steered form takes 0.80x to 0.85x
the energy of the clock form at 10 MHz: CNOT 0.85x, Toffoli 0.81x, Peres 0.81x, MAJ 0.80x. Part of each total is column B's and the
register's, the same in both forms.

## Which construction is best

*The margin list.* Network t-gates / longest series path from a clock, for each gate in each construction. Built and simulated:
the uniform column for AND2-4, OR2-4, CNOT, Toffoli, Peres and Cuccaro MAJ; the refined AND4 (`lib/gen_and4.py`); the steered
column for CNOT, Toffoli, Peres, Fredkin and Cuccaro MAJ. The rest is counted.

| gate | clock, uniform | clock, refined | steered | Frank's form |
|---|---|---|---|---|
| AND2 / OR2 (new line) | 16 / 2 | **6 / 2** | – | 6 |
| AND3 / OR3 | 24 / 3 | **12 / 3** | – | OR3: 12 |
| AND4 / OR4 | 32 / 4 | **18 / 4** | – | – |
| XOR2 (new line) | 32 / 2 | 28 / 2 | **8 / 2** | – |
| multiplexer | 32 / 2 | 28 / 2 | **8 / 2** | – |
| MAJ3 / AO22 (new line) | 48 / 2, 32 / 2 | **44 / 3** or 48 / 2, **28 / 2** | – | – |
| CNOT (in place) | 64 / 2 | – | **16 / 2** | 16 |
| Toffoli | 96 / 3 | – | **32 / 3** | – |
| Peres | 160 / 3 | – | **48 / 3** | 64 |
| Fredkin | 128 / 2 | – | **32 / 2** | 88 |
| Cuccaro MAJ (two nodes) | 224 / 3 | – | **64 / 3** | – |

"Refined" is the clock form with two savings: the first literal of a product comes from a carried line, and the output's
own switches need no twins when the output's reader returns it to rest.

The ¬*y* network is the series-parallel dual of the *y* network unless an OR of short products has fewer t-gates in series
(`Bolt(..., neg='shallow')` in `lib/gen_bolton.py`). For MAJ3 the dual, (¬*a*+¬*b*)·(¬*b*+¬*c*)·(¬*a*+¬*c*), has 3 in
series; ¬*a*·¬*b* + ¬*b*·¬*c* + ¬*a*·¬*c* has 2, at no cost in the uniform form and 4 t-gates more in the refined one.

## Programs

Run from the repository's root folder. Each generator writes its decks into `lib/`; change the generator, never
the deck. `tools/selftest.py` runs every one of them and checks that the decks kept here are
what they make.

- **`lib/gen4l.py`** writes `4L.cir`, the cells in Frank's form (one phase each), and their benches `UT_4L_*.cir`.
- **`lib/gen_bolton.py`** writes `4Lb.cir`, the bolt-ons and the units built from them, and their benches `UT_B4_*.cir`.
  Start here to add a bolt-on (AGENTS.md walks through one). `gen_bolton.py run` runs its benches in ngspice.
- **`lib/gen_wide4l.py`** writes `4Lw.cir`, the one-phase AND-OR cell (AO22) with and without its twins, and its benches
  `UT_W4_AO22*.cir`: the experiment that shows the twins are needed.
- **`lib/gen_and4.py`** writes `4Lw2.cir`, a 4-input AND in one phase in the refined form, and its benches `UT_W4_AND4*.cir`.
- **`lib/compare_gates.py`** prices the basic gates every way we have (clock bolt-on, refined, steered, Frank's form); its
  output, kept as `compare_gates.txt`, is the source of [Which construction is best](#which-construction-is-best).
- **`lib/run_ut4l.py [BENCH ...] [--freq 2e6,10e6,40e6] [--rst] [-j N]`** runs benches in ngspice (all of them by default),
  each in its own folder under `out/run/`, and reports each bench's own checks, its energy per clock cycle and whether the
  simulation reached its end. It ends `N of N runs ok`. A small bench takes under a minute.
