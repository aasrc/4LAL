# AGENTS.md

Guidance for AI coding assistants (Claude Code, Codex, Cursor and the like) and the people who work with them. README.md is
for people; this file is the short list of what an assistant needs so that its changes are correct and its claims checked.

## What this repository is

4LAL circuits (quad-rail 2LAL) built from *bolt-ons*, as ngspice netlists, with the Python that writes, checks and draws
them. REFERENCES.md defines the terms, and 4LAL.md explains the circuits; read them before writing about the circuits.
TUTORIAL.md walks a user through one benchmark at several series limits; its commands are a good first exercise. The numbers in the READMEs
are physical t-gates (a t-gate is two transistors), in both the forward and the reverse cascade.

## Check before you claim

* `python tools/selftest.py` must pass before and after any change (Python 3 and Pillow; about a minute). `--all` rebuilds
  every ring (needs the BLIFs, see below); `--ngspice` also runs two benches.
* Beyond 16 inputs a ring's static check is not exhaustive: it uses random words of mixed bias and the directed words kept
  in `benchmarks/words/`, and it stops if an output that is not constant is seen at only one value, since a ring stuck at
  that value would pass. For a new benchmark that stops there, `python tools/find_words.py NAME` (needs Yosys). Say
  "checked on N words", not "on every word", for such a ring.
* A circuit is "built" when its deck is written and its static checks pass; "simulated" when ngspice ran it to the end
  (`SIM COMPLETE`) with 0 failures. Keep the two apart. A bench's "0 failures" means nothing without `SIM COMPLETE`.
* Energies from ngspice are those of a netlist with the Sky130 models as modeled, not of a layout; say so when quoting them.
* Every drawing program checks its picture against the netlist before drawing it; never draw from a description alone.

## The loop

Work goes in a loop, and each step ends in a verdict a program prints, so that no step needs a person to read a waveform:

1. **Generate.** Change a generator (never a deck) and run it: `python lib/gen_bolton.py`, for example. It prints each
   cell's t-gate count and series depth.
2. **Check statically.** `python tools/selftest.py` (about a minute) regenerates everything and compares it with what is
   kept, checks every drawing against its netlist, and checks the counts. A ring's generator checks the ring before it writes the deck:
   on every input word up to 16 inputs, beyond that on the sampled and directed words described above.
3. **Simulate.** `python lib/run_ut4l.py UT_X.cir --freq 10e6` runs one bench in ngspice (a small cell takes under a
   minute). It prints three lines to read: `UNITTEST <cell> N checks 0 failures`, `UTCOVER` (which input words the checks
   saw) and `SIM COMPLETE`. The runner says `ok` only when ngspice reached `SIM COMPLETE`, made at least one check and
   nothing failed; it does not judge `UTCOVER`, so read that line yourself to see whether every input word was seen.
4. **Fix the generator** and go round again. When a bench fails, its run folder under `out/run/` holds the full ngspice log.

## A worked example: adding a bolt-on

A majority gate, y = a.b + b.c + a.c, as a bolt-on with its own unit-test bench (checked on 2026-11-27: 48 t-gates, series
depth 2; 20 checks, 0 failures, every input word seen, under a minute in ngspice with a 10 MHz power clock).

1. In `lib/gen_bolton.py`, after `SBOLTS += [MUXS]`, define the cell from its formula (`L` a literal, `A` series, `O`
   parallel; the generator makes the negation network and the twins itself):

       MAJ3 = Bolt('MAJ3', [('y', O(A(L('a'), L('b')), A(L('b'), L('c')), A(L('a'), L('c'))))], 'majority of three',
                   neg='shallow')
       BOLTS += [MAJ3]

   `neg='shallow'` builds the -y network as an OR of short products when that has fewer t-gates in series than the dual of
   y's network: 2 for MAJ3, where the dual, (-a + -b).(-b + -c).(-a + -c), has 3. Without it the cell is the same size but
   3 in series. Either way the generator checks the -y network against -y on every input word.

2. At the end of `generate2`, add a bench: a three-line register with MAJ3 at node 2, and one check of y against the
   inputs at node 1. The bench code (1695) must be unused by the other benches; its last digit selects the transistor
   model (5 is Sky130).

       col = BCol(A_, ['a', 'b', 'c'], {'y': (2, 2, None)}, [(2, MAJ3, {x: x for x in 'abc'}, {'y': 'y'})])
       make('UT_B4_MAJ3', 1695, 'bolt-on MAJ3', 'The bolt-on MAJ3 on a three-line register: y = a.b + b.c + a.c floats at node 2.',
            col, [dict(label='MAJ3', ins=abc, outs=[(A_, 'y', 2)], want=['(i0 & i1) | (i1 & i2) | (i0 & i2)'])], abc + [(A_, 'y', 2)])

   Add `'UT_B4_MAJ3.cir'` to `BENCHES` so that `gen_bolton.py run` includes it.
3. `python lib/gen_bolton.py` prints `BO_MAJ3  48 t-gates, series depth 2; y = a.b + b.c + a.c` and writes 4Lb.cir and
   `UT_B4_MAJ3.cir`. Then `python tools/selftest.py`.
4. `python lib/run_ut4l.py UT_B4_MAJ3.cir --freq 10e6` prints `UNITTEST MAJ3  20 checks  0 failures`, a `UTCOVER` line
   listing all eight words, the energy per clock cycle, and `1 of 1 runs ok`.
5. To draw it, add `(gb.MAJ3, 'MAJ3', ['a', 'b', 'c'])` to the list in `draw/draw_bolton.py`'s `main` and run it. It
   checks the drawing against 4Lb.cir before writing `lib/drawings/BO_MAJ3.png`. The drawing is in a generic column, its
   output carried from node 1, not where the bench of step 2 puts it (node 2, output floating).

## Files

* Decks (`*.cir`) are CRLF. Read and write them with `newline=''`.
* Generated decks say so in their header ("Written by a tool" / "Generated by ..."). Change the generator and regenerate;
  never edit the deck. Generators: `lib/gen4l.py` (4L.cir, UT_4L_*), `lib/gen_bolton.py` (4Lb.cir, UT_B4_*),
  `lib/gen_wide4l.py` and `lib/gen_and4.py` (4Lw*.cir, UT_W4_*), `synth/synth_wide4l.py` (benchmarks/W4_*),
  `draw/gallery_wide4l.py` (benchmarks/drawings/<name>/, a ring's schematic and distinct bolt-ons, README.md included),
  `draw/depth_wide4l.py` (benchmarks/depth/, one benchmark's rings at several series limits side by side).
* `common/` is the deck framework every bench includes (aa.cir, aaend.cir, 2L.cir, model cards). Treat it as fixed.
* The READMEs of lib/, synth/, draw/ and tools/ each have a Programs section: what each program is for, what it reads and writes, what it checks.
  `python <program> --help` gives its options.
* Scripts find the repository's folders through `tools/tree4l.py`; use its paths rather than building your own.
* Everything a script writes that is not kept goes under `out/` (not part of the repository).
* The benchmarks' BLIF files are not redistributed: `python tools/fetch_bench.py` downloads them into `benchmarks/blif/`
  and checks their SHA-256 sums; `tools/make_ti74181.py` and `tools/make_mac.py` make the other two. Mapping a new
  benchmark needs YoWASP Yosys (`pip install yowasp-yosys`); the kept mappings in `benchmarks/mapped/` do not.

## Running ngspice

* Install ngspice (the results here are from version 47). The runners look for `$NGSPICE`, then `ngspice_con` or `ngspice`
  on the PATH, then `~/spice64/bin/ngspice_con.exe` (the Windows release unpacked in the home folder). On Windows use the
  console build, `ngspice_con.exe`, for batch runs. A first run to try: `python lib/run_ut4l.py UT_4L_NOT.cir --freq 10e6`.
* Frequencies are the four-phase power clock's. A deck's own frequency parameter (`Hz`) is half of it, because the deck
  framework's *period* is eight ticks, two clock cycles; ngspice's `UTENERGY` line is per period. The runners give the deck
  half of `--freq` and report the energy per clock cycle; anything you write about energy should use the clock cycle.
* `python lib/run_ut4l.py [BENCH ...] [--freq 10e6]` runs library benches; `python tools/run_rings.py NAME ...` runs rings.
  Each run gets its own folder under `out/run/` with the framework copied beside the bench.
* `common/th.cir` holds per-machine settings; copy `common/th_template.cir` to it and edit (the runners use the template
  when it is missing).
* Large rings take hours with ngspice's default solver. `--klu` (KLU) gave the same results 19x faster on one ring, but KLU
  has given wrong answers on other circuits: cross-check one bench against the default solver before relying on it.
* A run keeps about 1.3 cores busy whatever `num_threads` says; run about one bench per physical core. Large runs can
  exhaust memory: `tools/run_rings.py --limit-gb` and `tools/capped.py` cap each process.
