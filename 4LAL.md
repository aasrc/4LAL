# 4LAL and bolt-ons

Part of [aasrc/4LAL](README.md). Terms and references are in [REFERENCES.md](REFERENCES.md).

2LAL is Michael Frank's: his group at the University of Florida developed it in 2000, giving gates to the earlier transmission-gate adiabatic logic of Athas and colleagues [Koller-92], and published it in [Anantharam-04]; [Zulehner-19] builds quad-rail 2LAL circuits with it. This repository takes 2LAL and quad-rail 2LAL as they are. The twin network was known at the time [Younis-94], but the 2LAL circuits in the literature did not use it. We backfill 2LAL with it, as bolt-ons, and extend the result consistently into a development environment: a synthesizer, a library, drawing programs and simulation benches.

## Bolt-ons and their model

### The problem: series transistors strand charge

An AND gate in 2LAL is two t-gates in series [Anantharam-04, Fig. 2(e)]. Suppose the first conducts and the second does not:
the node between them charges with the clock. If the first t-gate then turns off before the clock falls, the node is cut off
while still holding its charge. That charge is lost the next time the node is connected, or it is shared into a node that
nothing drives, which then reads as a wrong value. Like every 2LAL network, an AND exists on both rails of the dual-rail pair
(T and C), with the same topology. In 4LAL, every network that drives a line's value is also paired with a *negation
network* that drives the line's negation. Its topology is usually the series-parallel dual of the first (series and
parallel exchanged, literals complemented), though any network that conducts exactly when the first does not will do. The
negation network of a *k*-input OR is a chain of *k* t-gates in series in every form, so in 4LAL the same problem, and the same limit on the number of inputs, applies to OR gates as well.

[Anantharam-04] states the remedy: the internal node "must be explicitly recognized as an extra output to maintain
reversibility." In *Frank's form* (the gates of [Anantharam-04], Fig. 2(e) and (h), as built in this repository's 4L.cir),
that extra output is the first input's own buffered copy: the AND's series chain takes its charge from that copy, on the
same clock, so the internal node is a line the register carries anyway. A 2-input AND in Frank's form strands nothing, and
[Zulehner-19]'s counts include no line for its internal node. A wider function, though, is a tree of 2-input gates, and the
outputs of its inner gates are *intermediate signals*: each is carried, buffered node by node, until the reverse circuit
decomputes it, after the function's result. Carrying intermediate signals, and the inputs they depend on, until they can be
decomputed is the main cost of [Zulehner-19]'s fully pipelined circuits (their Section 5.2).

[Rengarajan-21] met a related problem in 2-input 2LAL gates. In their circuits a stage returns its inputs to rest from its
own output, which works for a buffer but not for an AND or OR, whose output does not determine its inputs. They solved it
with latched copies of the inputs and reset signals made by additional PFAL stages, at 41 nFETs and 24 pFETs for a NAND2,
and concluded that, in their setting (random logic in 40 nm CMOS at 100 MHz, against a target of 20x less power than
conventional CMOS), none of the three adiabatic styles they evaluated (PFAL, 2-LAL and CAL) was good enough for
systems-on-chip. In a fully pipelined register ([Anantharam-04], [Zulehner-19]), in 2LAL as in 4LAL, copies of the inputs
are already present, paid for by the register's buffers; a bolt-on's twin network uses them to return every node
adiabatically.

A bolt-on takes advantage of a subtlety in 2LAL: a 2LAL node holds a value in two steps. Its setter charges it in one tick,
and its retractor returns it to rest two ticks later; in between, the value can drive the inputs of logic gates. Until it is
returned to rest, the value has no independent existence: it is still determined by inputs that are present, so returning it
to rest erases nothing in Landauer's sense [Landauer-61]. A bolt-on uses this for the internal nodes of its logic, which
stand where a tree of 2-input gates would have intermediate signals. Instead of carrying them as outputs, it returns them to
rest two ticks after making them, while the inputs that determined them are still on their lines. It does so with a *twin*:
a second copy of much of the t-gate logic that made them. This recycling interleaves with the natural progression of 2LAL,
so it adds no stages. For a 2-input AND, a bolt-on in its refined form costs the same as Frank's form (6 network t-gates;
counted, since the form built here is the uniform one, 16). It costs less for wider functions, because no intermediate
signal is carried. For routing functions, units built by steering (not bolt-ons in the strict sense, see
[Sources and effects](#sources-and-effects)) cost less again: Peres 48 t-gates against 64, Fredkin 32 against 88, both built
and simulated (see [Which construction is best](lib/README.md#which-construction-is-best)).

### The bolt-on

A **bolt-on at node *k*** makes one or more new values at node *k*, starting in tick *k*. It gets its energy from node *k*'s
power clock (phase *k* mod 4), and its control comes from the data lines that pass through the stage. The name is
deliberate: if you bolt *a* onto *b*, *b* has not changed. A bolt-on adds lines, or returns lines to rest, and leaves the
2LAL stage it attaches to as it was. Two descriptive phrases, not names, cover the circuits around it (see
[Sources and effects](#sources-and-effects)): *steering*, where a network takes its energy from an existing line instead of
the clock, and *in-place update*, where a line's value is replaced, which does change the stage.

- **Twin networks.** A bolt-on's logic is a network of t-gates, driven by node *k*'s clock: the network for *f*, driving *y*.
  Every switch in it reads its control line at node *k*−1. Its twin network is a copy with the same switches, controlled by
  the same lines two ticks later, at node *k*+1. The two have the same timing as the two t-gates that charge a 2LAL register
  node and recover its energy (its setter and retractor). The twin is in parallel with the first network: their
  corresponding internal nodes are joined (drawn as *bridges*), so every internal node the network charges is discharged
  through the twin, as well as the output.

  The twin is not new. It is the RESET network of Younis and Knight's charge-recovery logic [Younis-94, Section 3.2.1]: a
  second pass gate in parallel with each pass gate of the network, driven by the inputs of a later stage, so that the
  internal nodes, as well as the output, return to rest through it and their energy is recovered. Duplicate hardware also
  decomputes 2LAL stages and gates in [Zulehner-19] (Fig. 8b) and [Ushioda-26] (Fig. 2.7, Section 2.4.4). The 2LAL
  literature, however, has handled the internal node of a series AND by giving it a line: an extra output [Anantharam-04], a
  forwarded copy of the first input [Zulehner-19, Fig. 2b], and, for wider functions, trees of 2-input gates whose
  intermediate signals are carried until they are decomputed. A bolt-on brings the RESET network into 2LAL and 4LAL. Its
  controls are the copies at node *k*+1 that a 2LAL register already carries, so the twin needs no lines of its own, and the
  bolt-on, network and twin together, is a cell (a unit of IP) that a synthesizer fills with any function within the series
  limit. Each network and its twin exist on both rails, T and C. In 4LAL, a second pair, the negation network and its
  twin, drives ¬*y*. It conducts when *f* is false. Its topology is the series-parallel dual of *f*'s network
  (literals complemented), or an OR of short products when that has fewer t-gates in series (see the series limit, below). Exactly one of the two, *f*'s or ¬*f*'s, conducts. In 2LAL, a bolt-on is *f*'s network and its
  twin alone, so it computes functions that need no negated input, such as AND, OR, majority and AO22. Local optimizations are possible: a node
  that cannot strand charge needs no twin, so some twin t-gates can be deleted (the refined form, [lib](lib/README.md#which-construction-is-best)).
- **Why it works.** The clock of node *k* rises in one tick, stays high in the next, and falls in the one after. The switch
  conducts through the rise, the twin through the fall, and they hand over while the clock is flat. So every node the
  network charges, internal nodes included, falls back with the clock. Nothing is stranded. This rests on three
  conditions: (1) the twin's controls at node *k*+1 carry the same input word as the network's at node *k*−1, which a
  register that carries every input from *k*−1 to *k*+1 guarantees; (2) the controls at node *k*−1 stay on until the clock
  has finished rising, and those at node *k*+1 are on before it starts to fall (timing margins, not yet measured at the
  highest frequencies with 5 t-gates in series); (3) nothing else drives the internal nodes. For condition (1) and the
  topology, the synthesizer checks every bolt-on at switch level, on every input word, that its twins reach exactly the
  nodes its switches charge (`switch_check` in `synth/synth_wide4l.py`). The refined forms, which delete some twins, rely
  on further arguments, one per deletion.

  A bolt-on's networks are switched by the same clock and the same input copies as the single t-gate of a plain 2LAL
  retractor, so their baseline timing holds for the same reasons that 2LAL works at all. Two cases need care. (a) Every
  switch must be a t-gate whose nFET takes the T rail of its control pair and whose pFET the C rail, so that it conducts
  only while the pair pulses and is off at rest; a negated literal uses the signal's other pair, never an inverted
  voltage. Four rails make that choice always possible, and the generators make it. (b) A large bolt-on has more t-gates
  in series and more wire, and their delay eats into the margins of condition (2). That depends on the process and the
  layout, and is outside this repository's process-independent analysis. A user with another process's PDK can simulate
  bolt-ons at their own series limit to see whether the margin holds, a project an AI coding assistant can carry out from
  this repository.
- **The twins are needed.** Without them, a bolt-on AND-OR cell (AO22) fails 17 of 20 checks in ngspice: charge left on its
  internal nodes is shared into the output, which then reads wrong. Some of the failed checks print the right output bit:
  there the output's negation pair pulsed too, and a check requires a line's two pairs to disagree. With them it passes
  every check. In a 4-input AND cell, where
  the stranded charge happened not to reach a floating node, the twins still remove loss: 3.2 fJ per clock cycle with a
  2 MHz power clock, 3.0 fJ at 10 MHz (`lib/UT_W4_AND4.cir` against `UT_W4_AND4S.cir`, ngspice 47).
- **The limits of 2LAL stay.** Bolt-ons inherit 2LAL's limits. One is a lowest clock frequency [Younis-94]: a line whose
  rail pair rests for many cycles in a row (in 4LAL, one of a signal's two pairs during a long run of one value) is held
  only by its capacitance, and leakage moves it. The authors do not take responsibility for the limits of 2LAL. Instead,
  the repository provides the tools with which an interested user, directly or through an AI assistant, can obtain a PDK
  and simulate the low-frequency operating limit.
- **Symmetry.** Exchange *k*−1 and *k*+1 (mirror the bolt-on) and the mirrored bolt-on is its inverse. It returns its output
  to rest or, for an in-place update, it computes the inverse function.
- **Correct by construction.** A standard register plus bolt-ons carries every bolt-on input from node *k*−1 to node *k*+1,
  so every twin has its line. A designer or tool that removes register t-gates gives up that guarantee; no tool
  here warns of it yet.
- **The series limit.** The longest switch chain in a bolt-on's networks is a design parameter: the user's maximum number
  of t-gates in series. Wider functions are split over several nodes. More t-gates in series put more resistance in the path
  that charges a node, so the clock must ramp more slowly for the same energy; in exchange, many more gates fit in one
  bolt-on. A function fits when both it and its negation are ORs of products of at most that many literals (inputs or their
  negations). Counting as one gate type (an NPN class) the functions that differ only by the order or inversion of inputs or
  output (all free in 4LAL):

  | t-gates in series | gate types, up to 3 inputs | up to 4 inputs | up to 5 inputs |
  |---|---|---|---|
  | 1 | 2 | 2 | 2 |
  | 2 | 7 | 9 | 9 |
  | 3 | 14 (all) | 97 | 1,290 |
  | 4 | 14 | 222 (all) | 260,875 |
  | 5 | 14 | 222 | 616,126 (all) |

  At 2 in series, the depth of [Zulehner-19]'s AND, a bolt-on has nine gate types where [Zulehner-19] has three: a constant,
  a wire and AND/OR (the same type, by inversion), and also XOR, *a*·(*b*+*c*), the multiplexer, majority,
  *a*·*b*+*c*·*d* and *a*·*b*+*b*·*c*+*a*·*d*, each in one bolt-on with no intermediate value to carry. Counted over the
  benchmarks, that is worth 1.45x at 2 in series and 2.42x at 8 ([Counted](benchmarks/README.md)). The counts are exact
  (enumeration up to four inputs, Burnside's lemma at five; `python synth/gate_types.py`).

  Synthesizing a function of many inputs into one series-parallel t-gate network per rail, under a bound on the t-gates in
  series, is also how RENESIS [Thornton-26] maps netlists to 2LAL and other energy-recovery families. We found no discussion
  there of the charge an internal node keeps when the switches around it turn off; in a bolt-on, the twins return it to the
  clock. It also observes that the series-parallel dual does not keep a network's depth, the reason the ¬*y* network can be
  built as an OR of short products instead.

### Sources and effects

Two properties of a circuit are independent: where its networks take their energy from (the clock, or an existing line),
and what it does to the stage (lines added or returned to rest, or a line's value replaced).

- **Clock bolt-on** (a clocked bolt-on). The network's source is the node's clock. It makes any function of its inputs
  that fits the series limit.
- **Steering** (a descriptive phrase, not a name). The source is an existing line at node *k*, on the same clock, instead
  of the clock itself. In 4LAL a line has two rail pairs, its value and its negation, and exactly one of them pulses in each
  cycle. A steering network connects the pulsing pair to *y* or to ¬*y*, straight or crossed, as its controls select.
  Crossing under a control computes an XOR with it (CNOT); crossing under a product of controls gives Toffoli; choosing
  between two sources gives a multiplexer, and two crossed multiplexers give Fredkin. It suits routing functions: CNOT,
  Toffoli, Fredkin, multiplexers, and Banyan-style networks of 2×2 elements. The source line's own setter adds one t-gate to
  the series path, more if the steering is multi-level. Crossing needs both rail pairs, so it is 4LAL only.
- **In-place update** (a descriptive phrase, not a name). A line's value is replaced: the old line ends where the new one
  begins, so the stage is changed and the circuit is not a bolt-on. It can be built from two bolt-ons, one making the new
  value and its mirror returning the old one to rest, or from one steering network that routes the old line's pulse into
  the new line, which then also returns the old line to rest. In-place updates are mostly beyond the scope of this document.

| | stage unchanged (a bolt-on) | in-place update |
|---|---|---|
| **from the clock** | clock bolt-on: AND, OR, the benchmark rings' functions | a pair of clock bolt-ons: Peres, Cuccaro MAJ (clock forms) |
| **from a line** | steered XOR2 and multiplexer making a new line (counted, not built) | steered CNOT, Toffoli, Peres, Fredkin, Cuccaro MAJ |

A synthesizer can price each construction for each gate and use the cheapest; see the
[margin list](lib/README.md#which-construction-is-best).

### Building with bolt-ons

Bolt-ons lead to a design process on several levels.

- **Fanout is free.** In 2LAL, with or without bolt-ons, a signal may be routed to any number of destinations, with no
  splitter cell, so fanout costs no t-gates. Each destination still loads the line that drives it.
- **Fanin only of identical values.** In 2LAL, with or without bolt-ons, several signal paths may converge on a single node,
  but the designer must guarantee that they all carry the same value. The natural operation of 2LAL then recovers the energy
  of the duplicate signals. A bolt-on output that recovers the energy of an existing line is such a fanin. Together, the
  first two rules mean that no split or merge circuit is needed.
- **Inversion is wiring** (4LAL only). With or without bolt-ons, a signal is inverted by exchanging its two rail pairs, its
  value and its negation, so no inverter circuit is needed.
- **IP units.** A function too complex for one bolt-on may be built as several adjacent bolt-ons over several adjacent
  nodes. It stays correct by construction if (1) every bolt-on inside has its inputs carried from *k*−1 to *k*+1, (2) every
  internal value ends inside the unit (it floats, or merges into an identical value) or is an output, and (3) the unit's
  datasheet states its ports' setup and hold. Like a standard cell, an IP unit can then be given a height (the most lines it
  holds at any node), a nominal width (the nodes it spans), and for each input and output a setup or hold time relative to
  that width.
- **New lines and in-place updates.** AND, OR and the like add a line and keep their inputs. A bijective unit (CNOT,
  Toffoli, Peres, the incrementer, Cuccaro's MAJ) can consume its old target instead: one bolt-on makes the new value, and
  a second, its mirror, returns the old one to rest, or one steering network does both. These are in-place updates (see
  [Sources and effects](#sources-and-effects)), mostly beyond the scope of this document.
- **Reset** (optional). To simulate from t = 0, the bench generators compute each wire's starting value from the circuit's
  structure, the internal nodes of bolt-ons included, and write it as an `.ic` on those wires, and only those. Each `.ic`
  sits in a `.if (rst == 0)` block. Its `.else` puts one reset transistor on the wire, to the rail the wire starts at (an nFET
  to ground for a wire that starts low, a pFET to Vp for one that starts high), gated by an active-high reset line `rst` or
  its active-low complement `rstn`. Since layout is outside the scope of this document, the default is `rst=0` (the `.ic`
  values), and the connection to real reset circuitry is left to future work. Reset transistors are not t-gates and are not
  counted. They cost energy every cycle (their drain capacitance on every wire): from 0.5% (Fredkin) to 24% (CNOT) in the
  benches of the cells in Frank's form, up to 9% in the bolt-on benches, and 8% to 12% in the benches of the wide cells
  (AO22, AND4: one reset transistor per rail of each internal node). The library's benches support reset; the
  synthesized rings compute their `.ic` values the same way but have no reset yet.
