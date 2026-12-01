# 4LAL: reading the drawings

Part of [aasrc/4LAL](../README.md). Terms and references are in [REFERENCES.md](../REFERENCES.md); bolt-ons are explained in [4LAL.md](../4LAL.md).

The drawing programs (written by Claude, Anthropic's AI) read a circuit and draw it as a PNG picture. Every picture is
checked against the circuit's netlist before it is drawn.

- **Library cells** (`draw4l`). Reads 4L.cir, flattens each cell to its t-gates, and draws it as reversible gates (NOT,
  CNOT, Toffoli, Peres, Fredkin) with the logic that feeds them as AND and OR gates. Before drawing, it simulates each cell at
  switch level on every input word.
- **Benchmark rings** (`schem_wide4l`, `net_all_wide4l`). Read the synthesizer's mapping and check every bolt-on against its
  subcircuit in the ngspice deck. They draw the gate view and the t-gate views below. The gate view, as routed, is also
  checked against the benchmark's BLIF.

*Planned:* a single program that reads any ngspice deck. It would expand its `.include` files, evaluate its `.param`
arithmetic, take directives embedded in the deck (for example, which nets are the power clocks), recognize the 4LAL
structures in the netlist, and draw the whole circuit with AND/OR/XOR gates or with native reversible gates. The analyzer's
deck reader (not part of this repository) already does the first three steps.

**The gate view** (`*_schem.png`). One column per node, data flowing left to right, like a schematic. Each bolt-on is a
sand-colored box, separated from its neighbors by a white gap, holding its function as AND, OR and XOR gates (XOR is
optional). A bubble is an inversion, free in 4LAL. "*k* in series" under each output is the longest switch chain in that
bolt-on's networks. White space is wiring only. An option marks with a small triangle each node where a line is only
carried, by a buffer.

**The t-gate view** (one page per bolt-on). Every t-gate sits on a grid, so it can be named by row and column: **t-gate
R3C4**. Columns are the levels of the bolt-on's network, col 1 next to the clock. A switch is on one row and its twin on the
row below, labeled `@k-1` and `@k+1` for the node its control line is read at. The *y* network takes the first rows, the
¬*y* network the rows after. Each position is one dual-rail t-gate: the drawing shows its true rail, from clock L1, and "the
complement rail of R3C4" switches the C rails the same way, from L3. A list beside the pictures gives each position's PASS
instances in the deck, so t-gate R3C4 can be found in the netlist (*proposed:* an instance named `XR3C4`).

Examples of both, for the benchmark o64: [its schematic](../benchmarks/W4_O64_K5/W4_O64_K5_schem.png), and
[its distinct bolt-ons on their t-gate grids](../benchmarks/drawings/o64/README.md) (`python draw/gallery_wide4l.py o64`).

## Programs

Run from the repository's root folder. `python <program> --help` lists each one's options. Every program checks what it
draws against the netlist before drawing; a picture that does not match is not written.

The library's cells (pictures kept in `lib/drawings/`):

- **`draw/draw_bolton.py`** draws the bolt-on cells of 4Lb.cir at the t-gate level, each in a generic column of the
  register, its output carried from node 1 (the unit-test benches put most cells at node 2): `lib/drawings/BO_*.png`. Run it after changing `lib/gen_bolton.py`; to draw a new bolt-on, add it to the list in its
  `main` (AGENTS.md has a worked example).
- **`draw/draw_ip.py`** draws the IP units CNOT and Toffoli, each two bolt-ons over several nodes: `lib/drawings/IP_*.png`.
- **`draw/draw_plugin4l.py`** draws the AND-OR bolt-on (AO22) in place in a 2LAL column: `lib/drawings/W4_BOLTON_AO22.png`.
- **`draw/draw4l.py [CELL ...] [--check]`** draws 4L.cir's cells (Frank's form) as reversible gates. `--check` only checks
  every cell at switch level, on every input word, and draws nothing: the self-test runs it. `--bench UT_4L_<X>.cir` draws a
  bench's column of cells composed. Pictures go to `out/draw/`.

The benchmark rings (pictures go to `out/draw/`; the ring's deck must be built, and the schematic needs the benchmark's BLIF):

- **`draw/schem_wide4l.py NAME`** draws a ring's forward cascade as a schematic, the gate view: one column per node, each
  bolt-on a sand box of AND, OR and XOR gates (`--no-xor` for AND and OR only). Seconds for o64; large rings make very large
  pictures (c5315's is 7,861 by 22,303 pixels).
- **`draw/net_all_wide4l.py NAME`** draws every bolt-on of a ring on its t-gate grid, one page each, the t-gate view; also a
  PDF of all the pages, and `positions.txt`, which names the PASS instances in the deck at each grid position.
- **`draw/draw_net_wide4l.py GATE --name NAME`** draws one bolt-on's networks and their twins with a timing strip: the gate's
  clock, and the two copies of a control line that drive a switch and its twin.
- **`draw/draw_wide4l.py NAME`** draws a whole ring, forward and reverse, in one picture, each bolt-on a box: for seeing a
  ring's shape rather than its logic.
- **`draw/gallery_wide4l.py NAME`** makes a ring's gallery for these pages, in `benchmarks/drawings/<NAME>/`: its schematic,
  one bolt-on from each node, and one t-gate page for each distinct bolt-on network. The self-test remakes and compares it.
- **`draw/depth_wide4l.py NAME [--K 2-6]`** puts one benchmark's rings at several series limits side by side, their
  schematics at one scale, in `benchmarks/depth/<NAME>_K2-6.png`: how deeper bolt-ons make a ring with fewer layers. Each ring
  must be built first (`synth/synth_wide4l.py NAME --K K`); each schematic is checked against the benchmark and kept beside its
  deck. A few minutes for o64. `selftest.py --schematics` remakes and compares it.

Modules the programs import, not run on their own: `gates4l.py` (the canvas, gate shapes and formula tools),
`grid_net_wide4l.py` (the t-gate grid, used by net_all_wide4l.py).
