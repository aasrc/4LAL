# 4LAL: the synthesizer

Part of [aasrc/4LAL](../README.md). Terms and references are in [REFERENCES.md](../REFERENCES.md); bolt-ons are explained in [4LAL.md](../4LAL.md).

*Draft.* From a benchmark's BLIF to a self-checking ngspice deck:

1. **Map.** ABC (in Yosys) maps the circuit to *K*-input lookup tables. *K* is the series limit (5 for the table above).
   A lookup table with no inputs is a constant output: it gets no bolt-on.
2. **Networks.** Each lookup table becomes one clock bolt-on: its *f* and ¬*f* networks are binary decision diagrams from the
   clock, every switch twinned. Each is checked against its truth table on every input word.
3. **Schedule.** A lookup table of level *s* is computed at node *s*. Every value still needed is carried by a buffer. The
   reverse cascade is the forward cascade mirrored, and it returns every computed value to rest.
4. **Ring.** For simulation, the circuit is closed into a ring: forward cascade, reverse cascade, and a short pad that
   changes the input word for the next pass, so the simulation sees a new word on each pass.
5. **Deck.** Each bolt-on is written as its own subcircuit. The deck carries its self-test ([How the circuits are checked](../benchmarks/README.md#how-the-circuits-are-checked)).

Building a ring and checking it statically takes from under a minute (i6) to a few minutes (des, 1,118 bolt-ons).

    python tools/fetch_bench.py                      # the benchmarks' BLIFs into benchmarks/blif/ (once)
    python synth/synth_wide4l.py i6 --K 5            # benchmarks/W4_I6_K5/W4_I6_K5.cir, with its static checks
    python synth/synth_wide4l.py i6 --run            # ... and run it in ngspice (out/run/)
    python tools/capped.py 8 synth/synth_wide4l.py des   # a large ring, its memory capped at 8 GB

The LUT mapping is read from `benchmarks/mapped/` when it is there, so a ring is rebuilt without Yosys; `synth/make_lut_blif.py`
makes a new one with ABC. The counted method: `synth/count_wide4l.py` and `synth/count_merge4l.py` (bolt-ons counted, not
built), `synth/count2lal.py` (Zulehner-19's Table 1, reproduced) and `synth/synth4l.py` (Zulehner-19's pipelined circuits
built from 4L.cir cells), all from the AIGs in `benchmarks/aig/` (`tools/make_aig.py`).

## Programs

Run from the repository's root folder. `python <program> --help` lists each one's options.

**`synth/synth_wide4l.py NAME [--K 5]`** builds a benchmark as a 4LAL ring of bolt-ons: the decks in `benchmarks/`. Use it
to rebuild a ring, to build a benchmark not yet built, or to try another series limit *K*. It reads the LUT mapping in
`benchmarks/mapped/` and the benchmark's BLIF in `benchmarks/blif/` (for the check), and writes
`benchmarks/W4_<NAME>_K<K>/W4_<NAME>_K<K>.cir`. Before writing, it checks the LUTs against the BLIF on every input word
(beyond 16 inputs, random words of mixed bias and the directed words in benchmarks/words/; every output must be seen at 0
and at 1), every bolt-on's networks against its truth table, every bolt-on's subcircuit at switch
level, and the ring as built, cell by cell. Under a minute (i6) to a few minutes (des). `--run` then runs the ring in
ngspice; for several rings, `tools/run_rings.py` is better.

**`synth/make_lut_blif.py NAME [--K 5]`** maps a benchmark to *K*-input lookup tables with ABC, into `benchmarks/mapped/`.
Use it for a new benchmark or a new *K*; the mappings of the rings here are kept, so rebuilding them does not need it. Needs
YoWASP Yosys. An existing mapping is kept.

**`synth/count2lal.py [NAME ...]`** counts t-gates the way [Zulehner-19] does and compares with its Table 1. Use it to check
the [Zulehner-19] column of the benchmark table, or to count a benchmark of your own their way (it gives that column for
the 74181, c880 and mac8). It reads the and-inverter graphs in `benchmarks/aig/`. Seconds; it ends `exact in 20 of 20`.

**`synth/synth4l.py fa|NAME`** builds [Zulehner-19]'s own fully pipelined circuit (not bolt-ons) in 4LAL from the 4L.cir
cells, as a ring bench in `out/synth4l/`, checks it statically, and reports its count beside the built t-gates. Use it to
see or simulate their construction; it suits small circuits (`fa`, their full adder; `ti74181`). `--run` runs it in
ngspice.

**`synth/count_wide4l.py NAME [--K 2 3 4 5 6]`** counts, without building, what a benchmark's bolt-on ring would cost for
several *K*. Use it to choose *K* before building.

**`synth/count_merge4l.py [--s 2 3 4 5] [NAME ...]`** and **`synth/sched_cmp.py [S]`** count [Zulehner-19]'s circuits with
their single-reader nodes merged into bolt-ons of at most *s* t-gates in series, with the straightforward and the advanced
schedule. They give the *counted* figures at the top of the [benchmark page](../benchmarks/README.md).

Modules the programs import, not run on their own: `lutmap.py` (the ABC mapping, and reading and evaluating LUTs),
`aiger.py` (reading and-inverter graphs), `table1.py` ([Zulehner-19]'s Table 1 as data).
