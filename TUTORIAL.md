# Tutorial: how many t-gates in series?

*Draft.* Part of [aasrc/4LAL](README.md). Terms are in [REFERENCES.md](REFERENCES.md); bolt-ons are explained in
[4LAL.md](4LAL.md).

A bolt-on may put several t-gates in series between a clock and the node it drives. More in series means wider gates, and
wider gates mean fewer layers in a pipelined circuit, fewer lines carried through those layers, and fewer t-gates. It also
means more resistance and more capacitance in the path that charges each node, which costs energy and limits the clock rate.
This tutorial builds one benchmark at series limits from 2 to 6, so that you can see both sides and choose for yourself.

The first half is static: it counts and draws, and its results do not depend on a process. The second half runs ngspice
with the Sky130 models, and its results are those of a netlist, not of a layout.

## 1. Setup

You need Python 3 with Pillow and py7zr (`python -m pip install pillow py7zr`; py7zr unpacks the benchmark archives) and the
benchmarks' BLIF files (`python tools/fetch_bench.py`, once). Section 3 optionally uses YoWASP Yosys (`python -m pip install yowasp-yosys`); section 7 needs ngspice
([Running ngspice](AGENTS.md#running-ngspice)). Run everything from the repository's root folder.

## 2. The circuit: o64

o64 is one of the benchmarks of [Zulehner-19]'s Table 1: 130 inputs and one output, which depends on all 130. Its logic is
small, but its inputs must be carried through every layer until the output is computed, so the number of layers decides most
of its size. That makes it a clear example.

## 3. Map it to gates of at most K inputs

The synthesizer starts from a mapping of the benchmark into lookup tables of at most *K* inputs, made by ABC. Each lookup
table becomes one bolt-on, whose networks are built with at most *K* t-gates in series. So *K* is both the widest gate and
the series limit.

**If you do not have Yosys,** use the mappings kept in `benchmarks/mapped/` (`o64_K2.blif` ... `o64_K6.blif`) and go on to
section 4.

**If you have Yosys,** you can make them yourself. `synth/make_lut_blif.py` keeps an existing mapping, so move the kept ones
aside first:

    python synth/make_lut_blif.py o64 --K 3

Another version of ABC may map differently; the rest of the tutorial works on whatever mapping you have.

## 4. Build the rings

    python synth/synth_wide4l.py o64 --K 2
    python synth/synth_wide4l.py o64 --K 3
    python synth/synth_wide4l.py o64 --K 4
    python synth/synth_wide4l.py o64 --K 5
    python synth/synth_wide4l.py o64 --K 6
    python synth/synth4l.py o64 --k paper  # [Zulehner-19]'s own construction, their advanced schedule (out/synth4l/)
    python synth/synth4l.py o64            # ... and their straightforward schedule

Each takes under a minute. Each checks its ring before writing it: the ring against o64's BLIF on 65,536 input words (4,096
for [Zulehner-19]'s), and every bolt-on at switch level on every word of its inputs. What we got:

| construction | most t-gates in series | layers | t-gates built | of which buffers | [Zulehner-19] (advanced) ÷ this |
|---|---|---|---|---|---|
| [Zulehner-19]'s own, advanced schedule | 2 | 8 | 23,676 | | 1 |
| [Zulehner-19]'s own, straightforward schedule | 2 | 8 | 30,412 | | 0.78x |
| bolt-ons, *K* = 2 | 2 | 8 | 34,004 | 28,864 | 0.70x |
| bolt-ons, *K* = 3 | 3 | 6 | 21,848 | 17,504 | 1.08x |
| bolt-ons, *K* = 4 | 4 | 4 | 14,356 | 10,304 | 1.65x |
| bolt-ons, *K* = 5 | 5 | 4 | 13,908 | 9,968 | 1.70x |
| bolt-ons, *K* = 6 | 6 | 3 | 11,060 | 7,200 | 2.14x |

[Zulehner-19]'s advanced schedule (their Table 1, the best of their parameter *k*) decomputes values early where it can; it
is the one the rest of this repository compares with. Its count here, 23,676 built, is within 1.1% of their 23,936 counted.
The bolt-on rings themselves use the straightforward schedule. Against [Zulehner-19]'s straightforward column, their
advantage is larger (30,412 / 11,060 = 2.75x at *K* = 6), so the advanced column is the conservative comparison.

Buffers are most of every ring: they carry the 130 inputs through the layers. Each layer saved removes about 1,300 buffer
t-gates from each cascade.

At *K* = 2 the bolt-ons lose: 0.70x, and 0.89x against the straightforward schedule, which they share. The loss is in the
synthesizer. Every bolt-on is then a single two-input AND, with no interior to discard, and the ring has exactly the
buffers of [Zulehner-19]'s straightforward ring (28,864 t-gates in both). But the synthesizer builds each AND as a uniform
bolt-on of about 20 t-gates (5,140 for 258 of them), where Frank's form takes 6 (1,548); the refined bolt-on also takes 6,
and would make the two rings equal. Their advanced schedule then saves 7,744 buffer t-gates more by decomputing some values
early and computing them again (426 ANDs instead of 258), a schedule the bolt-on rings do not yet use. A 2-input lookup
table can only be AND/OR (inversions are free) or XOR. [Zulehner-19] builds AND/OR as one gate at the same depth, so there a
bolt-on has nothing to add; XOR, which their AND/OR basis builds from three gates, is the one place it could gain, and o64's
mapping into 2-input lookup tables has none (129 lookup tables, all AND/OR). The bolt-ons' advantage comes from gates that a depth of 2 in
series can build but a 2-input lookup table cannot (section 6), and from the wider gates a greater depth allows.

## 5. Look at them

    python draw/depth_wide4l.py o64

draws the five rings' schematics side by side, at one scale ([the picture](benchmarks/depth/o64_K2-6.png); view it at high
magnification). Each sand-colored box is a bolt-on, labeled with its t-gates in series; each column is a layer. The full-size
schematics are beside the decks: [K = 2](benchmarks/W4_O64_K2/W4_O64_K2_schem.png),
[3](benchmarks/W4_O64_K3/W4_O64_K3_schem.png), [4](benchmarks/W4_O64_K4/W4_O64_K4_schem.png),
[5](benchmarks/W4_O64_K5/W4_O64_K5_schem.png), [6](benchmarks/W4_O64_K6/W4_O64_K6_schem.png).

[![o64 at K = 2 to 6, side by side](benchmarks/depth/o64_K2-6.png)](benchmarks/depth/o64_K2-6.png)

Already at *K* = 3 the bolt-ons are gates that a CMOS library would call complex cells, not single gates: an AND-OR-invert,
¬(*a* + *b*·*c*); a NAND-AND, *a*·¬(*b*·*c*); a 3-input AND with one input inverted. With [Zulehner-19]'s AND and OR, each
takes two or three layers, with intermediate signals carried between them. To see every bolt-on of a ring on its t-gate grid:

    python draw/net_all_wide4l.py o64 --K 3      # out/draw/net_W4_O64_K3/, and all of them in one PDF

## 6. Why the layers fall in steps

o64's output depends on all 130 inputs. A tree of gates with at most *K* inputs reaches at most *K*ᴸ inputs in *L* layers, so
o64 needs at least ⌈log_*K* 130⌉ layers:

| *K* | at least | built |
|---|---|---|
| 2 | 8 (2⁷ = 128) | 8 |
| 3 | 5 (3⁴ = 81) | 6 |
| 4 | 4 (4³ = 64) | 4 |
| 5 | 4 (5³ = 125, five short of 130) | 4 |
| 6 | 3 (6³ = 216) | 3 |

So a larger *K* pays in steps. From 4 to 5 o64 gains almost nothing (3% fewer t-gates, the same layers) and pays for a fifth
t-gate in series; from 5 to 6 it loses a layer. The bound is o64's: most circuits have many outputs with different inputs,
and their layers fall less regularly.

**How many gate types each depth allows.** A bolt-on computes a function *f* when both of its networks, clock to *y* and clock
to ¬*y*, can be built with at most *s* t-gates in series: *f* is then an OR of products of at most *s* literals (inputs or
their negations), and so is ¬*f*. Functions that differ only by input order or by inverting inputs or the output count as one
gate type (an NPN class), since those are free in 4LAL; with no limit on the series, the counts are the standard ones (OEIS
A000370: 2, 4, 14, 222, 616,126). The counts are exact, by enumeration up to four inputs and by Burnside's lemma at five:
`python synth/gate_types.py` reproduces the table.

| t-gates in series | up to 2 inputs | up to 3 inputs | up to 4 inputs | up to 5 inputs |
|---|---|---|---|---|
| 1 | 2 | 2 | 2 | 2 (a constant, a wire) |
| 2 ([Zulehner-19]'s depth) | 4 | 7 | 9 | 9 |
| 3 | 4 (all) | 14 (all) | 97 | 1,290 |
| 4 | 4 | 14 | 222 (all) | 260,875 |
| 5 | 4 | 14 | 222 | 616,126 (all) |

The nine types at 2 in series: a constant; a wire; AND2 (the same type as OR2); XOR2; *a*·(*b*+*c*); the multiplexer;
majority of three; *a*·*b* + *c*·*d*; and *a*·*b* + *b*·*c* + *a*·*d*. [Zulehner-19]'s elements at the same depth are three of
the nine: a constant, a wire, and AND/OR. A mapping into 2-input lookup tables, as in section 4, reaches only AND/OR and XOR;
using the other six at 2 in series needs a mapper that picks pieces of up to four inputs whose networks fit in 2 in series,
which this repository does not yet have. Counted instead of built, `synth/count_merge4l.py` merges [Zulehner-19]'s own AND/OR
nodes into bolt-ons of at most *s* in series: the geometric mean of the advantage over Table 1 is 1.45x at 2 in series, 1.86x
at 3, 2.09x at 4, 2.23x at 5 and 2.42x at 8 ([per benchmark](benchmarks/README.md)).

## 7. Simulate them

    python tools/run_rings.py o64_k2 o64_k3 o64_k4 o64 o64_k6 --klu --freq 10e6
    python tools/run_rings.py out/synth4l/S4_O64_K2/S4_O64_K2.cir out/synth4l/S4_O64/S4_O64.cir --klu --freq 10e6

runs each ring in ngspice with a 10 MHz power clock (`o64` is *K* = 5; the second line runs [Zulehner-19]'s two rings, whose
decks `synth4l.py` named after the schedule: `_K2` is their advanced schedule with Table 1's *k* = 2). Each run checks the output against the function of the
inputs and the inputs returned by the reverse cascade, on every clock cycle, and reports the energy per clock cycle. KLU is
much faster than ngspice's default solver, but cross-check one ring without `--klu` before relying on it
([Running ngspice](AGENTS.md#running-ngspice)). A ring takes one to several hours; `--slots N` runs N at a time.

What we got (2026-11-28, ngspice 47, KLU, every run `SIM COMPLETE`; run again on 2026-12-01 with the same checks and energies):

| construction | t-gates | clock cycles | checks | failures | energy per clock cycle | run time |
|---|---|---|---|---|---|---|
| [Zulehner-19]'s own, advanced schedule | 23,676 | 8 | 4 | 0 | 1,141 fJ | 0.6 h |
| [Zulehner-19]'s own, straightforward schedule | 30,412 | 8 | 4 | 0 | 1,376 fJ | 1.2 h |
| *K* = 2 | 34,004 | 10 | 5 | 0 | 1,564 fJ | 1.9 h |
| *K* = 3 | 21,848 | 8 | 4 | 0 | 1,135 fJ | 1.2 h |
| *K* = 4 | 14,356 | 8 | 5 | 0 | 911 fJ | 0.9 h |
| *K* = 5 | 13,908 | 8 | 5 | 0 | 899 fJ | 0.9 h |
| *K* = 6 | 11,060 | 6 | 4 | 0 | 762 fJ | 0.6 h |

As a cross-check of KLU, *K* = 6 was run again with ngspice's default solver: the same 4 checks with 0 failures, and the
same energy to all six digits ngspice prints, in 14.1 h instead of 0.6 h (22.3 h when run again, on a busier machine).

The energy falls with the layers, but less than the t-gate count does. Against [Zulehner-19]'s advanced schedule, *K* = 6 has
2.14x fewer t-gates and takes 1.50x less energy; *K* = 3 has 1.08x fewer t-gates and takes the same energy. The energy per
t-gate is 48 aJ in their advanced ring, 45 aJ in their straightforward ring and 46 aJ at *K* = 2, and rises to 52, 63, 65
and 69 aJ at *K* = 3, 4, 5 and 6. Part of the rise is what section 8 describes: deeper bolt-ons put more charge through
more t-gates in series. Part is the mix: a deeper ring has fewer buffers, each of which is a short, lightly loaded chain.
These runs alone do not separate the two.

**What the energy comparison covers.** Each energy is that of a whole bench, averaged over its run: both cascades, the pad
between laps, and every line's load. The two constructions are two netlists with the same Sky130 transistor models and deck
framework, not one netlist. Their pads differ ([Zulehner-19]'s rings scramble the inputs in one phase, the bolt-on rings in
two, with a second bank of CNOTs), the pads are not in the t-gate counts, and the runs differ in length (6 to 10 clock cycles)
and in the input words they see. So the 1.50x is a measured whole-bench result at 10 MHz. Attributing a share of it to the
logic alone would need the pads metered on their own and both benches given the same input words over the same interval.

## 8. Background: what a chain of t-gates costs

This section is the electrical engineering behind the choice, in the simplest model that shows it. It is a guide for reading
the simulations, not a substitute for them.

**A chain.** Take *k* t-gates in series from the clock to a node: resistances *R*₁ ... *R*ₖ, with capacitance *C*ᵢ at each node
between them (the diffusion of the t-gates there, the twin's included, and any wire), and the node's own load *C*_L at the
end. Let *Q*ⱼ be all the capacitance beyond t-gate *j*, toward the end. When the clock ramps through *V* in a time *t*_r much
longer than the chain's RC delay, every node follows it, the current through t-gate *j* is (*V*/*t*_r)·*Q*ⱼ, and one ramp
dissipates

  *E* = (*V*²/*t*_r) · Σⱼ *R*ⱼ *Q*ⱼ²

For *k* equal t-gates (*R* each, *C*_p at each inner node, α = *C*_p/*C*_L) this is *g* · *R* *C*_L² *V*²/*t*_r, with

  *g*(*k*, α) = *k* + α·*k*(*k*−1) + α²·*k*(*k*−1)(2*k*−1)/6

With no inner capacitance, *g* = *k*: only the series resistance counts. With inner capacitance the cubic term takes over:

| *k* | *g* at α = 0 | at α = 0.25 | at α = 1 |
|---|---|---|---|
| 1 | 1 | 1 | 1 |
| 2 | 2 | 2.6 | 5 |
| 3 | 3 | 4.8 | 14 |
| 4 | 4 | 7.9 | 30 |
| 5 | 5 | 11.9 | 55 |
| 6 | 6 | 16.9 | 91 |

Capacitance near the end costs most, because the charge of every node passes through every t-gate between it and the clock.
In general, adding capacitance δ*C* at a node costs (2*V*²/*t*_r)·*T*·δ*C*, where *T* is the RC delay (Elmore delay) from the
clock to that node: put capacitance where *T* is small.

**Settling.** The chain is also a low-pass filter. Its delay to the end is the Elmore delay *τ*_E = Σⱼ *R*ⱼ*Q*ⱼ, and the node
must settle within its tick, or the logic is wrong. In this model the error left after a ramp and a flat tick of equal length
is below 1% once *t*_r ≥ 4·*τ*_E.

**At a fixed clock rate.** A 4LAL ring delivers one result per clock cycle whatever its series limit, so a throughput target
is a clock target, *f*, with *t*_r = 1/(4*f*). Against CMOS switching the same load (*C*_L*V*² per cycle), a chain that rises
and falls once per cycle gains

  *G* = 1 / (8 · *f* · *g* · *τ*),  *τ* = *R* *C*_L,

and settles if *τ*_E ≤ 1/(16 *f*). The longest usable chain depends only on the product *f*·*G*·*τ*. Near 1 GHz (*t*_r =
250 ps) it asks for *τ*_E ≤ 62.5 ps, at 10 MHz for 6.25 ns. Which chains meet it depends on *R* and the capacitances of a
real layout, which this repository does not model (see the 4 fF below), so the question is left to the reader: at 10 MHz
the limit is far from the chains here, and the energy decides; near 1 GHz it may bind before the energy does.

**What the decks model.** The t-gates are Sky130 transistors (W = 500 nm, L = 150 nm) at 1.9 V, with their own gate and
diffusion capacitance. Each line between cells carries 4 fF of wire (in `common/2L.cir`'s register, and on a ring's outputs),
a value chosen to equal the transistor load of an average line; there is no wire inside a bolt-on. The clocks are ideal
sources, as from a resonant clock with no switches; a clock generator with switches would add its own resistance to the head
of every chain.

## 9. Your choice

- Which *K* would you use for o64 at 10 MHz? At 1 GHz?
- Section 6 says that *K* = 5 buys o64 almost nothing over *K* = 4. Do the energies of section 7 agree?
- A layout can move a bolt-on's t-gates toward its output end, putting the long wire on the clock side, where section 8 says
  capacitance costs least; the price is longer wires to the t-gates' controls, which load the lines that drive them. Using
  your energies, how much extra control-line energy per clock cycle would cancel the gain?
- Try another benchmark (`benchmarks/README.md` lists them). Do its layers fall in steps too?

## Caveats

- The synthesizer builds its networks from BDDs: at most *K* in series, but not always the fewest for the function
  (majority's BDD is 3 deep; its least is 2).
- *K* = 6 is beyond the five in series that the rest of this repository uses; its ring is built and checked statically like
  the others, and passed in ngspice at 10 MHz (one run of 6 clock cycles).
- The ngspice energies are a netlist's with the Sky130 models as modeled, ideal clocks and the wire assumption above.
- Bolt-ons inherit 2LAL's limits, among them a lowest clock frequency set by leakage, and their timing margins at many
  t-gates in series depend on the process ([4LAL.md](4LAL.md#the-bolt-on)). Both can be simulated with another PDK.
