# aasrc/4LAL

This repository has two objectives. (1) Open technology has a storied past, as illustrated by the Mead and Conway design rules, ngspice, and RISC-V. This open-source repository hopes to become a starting point for using reversible computing principles, notably adapted to the emergent AI assistants. (2) It discloses *bolt-ons*, a circuit construction for 2LAL and for quad-rail 2LAL, which we call *4LAL*, presented through a hands-on user tutorial that illustrates their benefits.

If a reader clones this repository and opens it with an AI coding assistant on a paid plan, such as Claude Code or Codex, the AI will have access to a circuit synthesizer and to drawing programs that read the circuits'
netlists, both written by AI and extendable by AI. To establish a productive feedback path, the reader, or the AI with the
reader's permission, installs the open-source circuit simulator ngspice. The reader then interacts directly with the AI.

This repository builds on 2019 work in which Zulehner, Frank and Wille [Zulehner-19] estimated the t-gate counts (a t-gate
is two transistors) of quad-rail 2LAL circuits for twenty publicly accessible logic benchmarks. The repository provides the
ngspice simulation decks of the benchmark circuits and the Python programs that created the results, the latter written by
an AI (Claude, Anthropic).

2LAL is Michael Frank's: his group at the University of Florida developed it in 2000, giving gates to the earlier transmission-gate adiabatic logic of Athas and colleagues [Koller-92], and published it in [Anantharam-04]; [Zulehner-19] builds quad-rail 2LAL circuits with it. This repository takes 2LAL and quad-rail 2LAL as they are. The twin network was known at the time [Younis-94], but the 2LAL circuits in the literature did not use it. We backfill 2LAL with it, as bolt-ons, and extend the result consistently into a development environment: a synthesizer, a library, drawing programs and simulation benches.

Extending [Zulehner-19], this repository discloses *bolt-ons*, a more efficient and expressive gate circuit for *4LAL*. The 2LAL circuits in the literature, such as [Zulehner-19], build only two-input AND and OR gates, so a wider function is a tree of them. In cases where an input must be carried anyway, there is no improvement over Frank's AND [Anantharam-04], whose intermediate electrical node is a copy of its first input. However, many interior values of a tree are carried in registers until they are decomputed, although they could be discarded because they would be regenerated during the natural reverse computation. A bolt-on discards them, and its advantage becomes visible in the overall gate count.

Bolt-ons use a circuit with a "twin" network [Younis-94] that decomputes intermediate results within the gate, lowering the apparent cost of intermediate nodes and encouraging greater use.

While the phrase "quad-rail 2LAL" is widely used, 4LAL is 4-rail 2LAL; we give it a name of its own because bolt-ons give it properties that make it more than an extension of 2LAL.

Circuits using bolt-ons have 2.7x fewer t-gates than [Zulehner-19]'s fully pipelined circuits (their advanced schedule),
as the geometric mean over its twenty benchmarks, and 3.0x fewer in total (built, with up to five t-gates in series;
1.7x to 4.4x by benchmark, [per benchmark](benchmarks/README.md)); at [Zulehner-19]'s depth of two t-gates in series,
1.45x fewer (counted). Both comparisons count in full the register cells that carry [Zulehner-19]'s intermediate values.
Built at that depth, o64 loses (0.70x), for two reasons in the synthesizer, not in bolt-ons: it builds each two-input AND
as a uniform bolt-on of about 20 t-gates, where Frank's form takes 6 (and so does the refined bolt-on), and it uses only
the straightforward schedule, which carries more buffers than [Zulehner-19]'s advanced one ([the tutorial](TUTORIAL.md#4-build-the-rings)). On o64, with up to six t-gates in series, 2.14x fewer t-gates and 1.50x less energy than
[Zulehner-19]'s own construction (their advanced schedule), each simulated as a whole bench, with the same Sky130 transistor
models and deck framework, at 10 MHz (built and simulated; [the tutorial](TUTORIAL.md#7-simulate-them)).
To support readers interested in new work with reversible logic
concepts, this repository includes a library of 4LAL gates, small circuits, and bolt-ons.

To understand the consequence of bolt-ons, the four bolt-ons below are from the schematic
of o64, one of the benchmarks in [Zulehner-19] synthesized using 4LAL. Each sand-colored patch is a bolt-on, extending the
two-gate repertoire (2-input AND and OR) of quad-rail 2LAL. Click the picture for
[o64's whole schematic at each limit from two to six t-gates in series, side by side](benchmarks/depth/o64_K2-6.png) (view it at high magnification). The reader will see that as the maximum number of series t-gates grows from two to six, the schematic fits in fewer layers while acquiring a more diverse set of basic functions.

[![Four of o64's bolt-ons, one from each node of its schematic](benchmarks/drawings/o64/W4_O64_K5_four.png)](benchmarks/depth/o64_K2-6.png)

There can be hundreds of thousands of distinct bolt-ons for four to five t-gates in series, so they are synthesized using t-gate logic algorithms, as shown below, although there is a small library as well. Essentially, each bolt-on comprises two crosslinked (twin) t-gate networks driven by a clock on one end and producing a data line on the other. The illustrated chain is conductive only for inputs where the logic function is a 1.

A first result to check for yourself: without its twins, a bolt-on AND-OR cell fails 17 of its 20 checks in ngspice; with
them it passes all 20 (`python lib/run_ut4l.py UT_W4_AO22.cir UT_W4_AO22S.cir`, a 10 MHz power clock; [why](4LAL.md#bolt-ons-and-their-model)).
The runner prints `ok` for AO22 and `ok: fails, as expected (negative control)` for AO22S, the cell without its twins, and
ends `2 of 2 runs ok`. It accepts any number of failures from the negative control; the 17 is what our runs showed.

o64's 41 bolt-ons are built from 10 distinct t-gate networks, all ten in [the o64 gallery](benchmarks/drawings/o64/README.md);
the [user tutorial](TUTORIAL.md#6-why-the-layers-fall-in-steps) counts the gate types that each number of t-gates in
series allows.

[![The y network of the bolt-on at node 1](benchmarks/drawings/o64/y_net_01_n136.png)](benchmarks/drawings/o64/bolt-on_01_n136.png)

*y = ¬(a·b + c·d), the bolt-on at node 1 above (26 of o64's 41 bolt-ons)*

The reader is referred to the [user tutorial](TUTORIAL.md) for a more detailed exposition of bolt-ons and a tutorial about how to use the software in this repo to understand or improve upon the technology.

> **Status:** release of 2026-12-01. It does not yet include fresh ngspice runs of three rings: des and i10 (stopped
> before the end) and pair (its result here is from a run before the release). Work continues; later results will be added
> in dated commits. Each number in these pages is marked *built and simulated* (netlist written, checked
> statically and run in ngspice), *built* (netlist written and checked statically, not yet simulated) or *counted* (t-gates
> counted by the method, no netlist). The ngspice runs behind the tables, with their logs and the fingerprints of their
> inputs, are in a dated archive: [4LAL-results-2026-12-01.zip](https://github.com/aasrc/4LAL/releases/download/results-2026-12-01/4LAL-results-2026-12-01.zip)
> (1.1 MB; its RESULTS.md has one row per run).

## Getting started

1. Python 3 and Pillow (`pip install pillow`). Then `python tools/selftest.py`: it regenerates the library and its
   drawings, checks them, and rebuilds the ti74181 ring, in about a minute (until step 3 has fetched the BLIFs, it checks
   the ring against its kept mapping rather than the benchmark, and says so). The drawings are compared byte for byte only on
   Windows with Pillow 12.1, as they were made; elsewhere the fonts or the resampling differ, and the self-test checks them
   against their netlists only.
2. ngspice, to simulate (the results here are from version 47). Then `python lib/run_ut4l.py UT_4L_NOT.cir --freq 10e6`
   runs the smallest bench in under a minute; it should end `1 of 1 runs ok`.
3. To rebuild the benchmark rings: `python tools/fetch_bench.py` downloads the benchmarks' BLIF files, which are not
   redistributed here; it needs py7zr (`pip install py7zr`) to unpack them. Two are made rather than fetched:
   `python tools/make_ti74181.py` and `python tools/make_mac.py 8`, which need Yosys/ABC (YoWASP: `pip install
   yowasp-yosys`). Otherwise Yosys is needed only to map a benchmark anew.
4. With an AI coding assistant: open the repository in it, and start with something like *"Read AGENTS.md and README.md,
   run the self-test, and tell me what this repository does."* [AGENTS.md](AGENTS.md) tells the assistant how to check
   its work here, and walks through adding a cell. Claude Code (through CLAUDE.md) and Codex read it on their own; the
   first message makes sure any assistant does.
5. To run the user tutorial on the limits of bolt-ons, see [TUTORIAL.md](TUTORIAL.md).
6. To regenerate and re-run everything: `python tools/reproduce.py`. Be prepared for days of run time on a modern
   10-core processor. [REPRODUCE.md](REPRODUCE.md) says what it does, stage by stage, and what it needs.

Scripts write what is not kept under `out/`.

## Contents

1. [4LAL and bolt-ons](4LAL.md). The 2LAL gate model in [Zulehner-19] provides only 2-input AND and OR gates, so a wider
   function is a tree of them, and the outputs of its inner gates are intermediate signals carried on lines through many
   nodes until they are decomputed. We provide a backwards-compatible extension to 2LAL, the *bolt-on*, which computes the
   whole function in one stage: its internal nodes are returned to rest two ticks after they are charged, and no
   intermediate signal is carried. A bolt-on holds synthesized t-gate logic for any function, up to a user-specified number
   of t-gates in series (typically 4 or 5).
2. [Benchmarks](benchmarks/README.md). ngspice simulation decks for the twenty benchmarks of [Zulehner-19] (all built, all but
   two simulated), with their device counts and process-independent performance metrics; the programs
   that draw them at two levels of abstraction are in draw/, and [the o64 gallery](benchmarks/drawings/o64/README.md) shows
   one ring's bolt-ons.
3. [Drawings and how to read them](draw/README.md). The Python programs that draw the circuits, and how to interpret
   their contents.
4. [Synthesizer](synth/README.md). The Python code that synthesized the simulation decks from the benchmarks' public
   descriptions (BLIF).
5. [The library](lib/README.md). A library of 4LAL circuits: gate cells, bolt-ons, units built from several bolt-ons
   (CNOT, Toffoli, Peres, Fredkin, Cuccaro's MAJ), and small circuits such as a 3-bit incrementer, each with a unit-test
   bench.
6. [User tutorial](TUTORIAL.md). o64 built with 2 to 6 t-gates in series: its layers, t-gates and energy, and the
   electrical background for choosing the limit.
7. [How this was made](#how-this-was-made)
8. [Terms and references](REFERENCES.md)
9. [License](#license)

## Repository layout

One repository, with a README in each folder.

```
README.md        this file: objectives, getting started, contents
4LAL.md          4LAL and bolt-ons: the problem, the bolt-on, sources and effects, building with bolt-ons
TUTORIAL.md      user tutorial: how many t-gates in series (o64 at 2 to 6)
REFERENCES.md    terms and references
REPRODUCE.md     regenerating and re-running everything (tools/reproduce.py)
AGENTS.md        for AI coding assistants: the loop, a worked example, how to check a change, the conventions
LICENSE, NOTICE  Apache License 2.0; the files with their own terms
lib/             4L.cir (cells in Frank's form), the bolt-on library, unit-test benches, their generators and drawings
benchmarks/      the rings: the twenty of [Zulehner-19] Table 1, the 74181, c880, mac8; their LUT mappings and AIGs;
                 drawings/o64/, one ring's schematic and its distinct bolt-ons; depth/, o64 at 2 to 6 in series
synth/           the synthesizer, and the counted method
draw/            the drawing programs
common/          the deck framework every bench includes (aa.cir, aaend.cir, ar.cir, 2L.cir) and the model cards
tools/           fetching the benchmarks' BLIFs (by URL and checksum: not redistributed), running ngspice, the self-test,
                 reproducing everything
```

## How this was made

Erik DeBenedictis (Zettaflops LLC) directed the work. The Python that writes, checks and draws the circuits was written and
debugged by Claude, Anthropic's AI model, working in a loop: generate a netlist, check it statically, simulate it in ngspice,
fix the generator. Every bench prints its own verdict, so a program, not a person reading waveforms, judges each turn of
the loop. [AGENTS.md](AGENTS.md) is there so that your own assistant (Claude Code, Codex or similar) can work the same way:
it describes the loop and walks through adding a cell. OpenAI's Codex, at Erik's request, reviewed the documents before
release, tried them by hand (the worked example, the twin experiment, the gate counts), and drafted a user tutorial, from
which this one took its benchmark, o64.

## License

Apache License 2.0: see [LICENSE](LICENSE). [NOTICE](NOTICE) lists the files with their own terms.
