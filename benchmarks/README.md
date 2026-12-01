# 4LAL: Zulehner's benchmarks and our circuits

Part of [aasrc/4LAL](../README.md). Terms and references are in [REFERENCES.md](../REFERENCES.md); bolt-ons are explained in [4LAL.md](../4LAL.md).

All counts are physical t-gates, in both the forward and the reverse cascade. The bolt-on advantage is the count in [Zulehner-19] divided
by ours: "2.3x" means that our circuit has 2.3 times fewer t-gates. Benchmarks are listed in the order of Table 1 in
[Zulehner-19], and our own circuits after them.

**Counted** (the method applied to every benchmark; no netlist). `synth/count_merge4l.py` starts from [Zulehner-19]'s own
circuit for each benchmark, its and-inverter graph as OR gates with free inversions. It merges each node that has a single
reader into that reader's bolt-on, as long as the bolt-on stays within *s* t-gates in series, and schedules the result as
[Zulehner-19]'s advanced schedule does (the best *k* from 2 to 10). With no merging it reproduces [Zulehner-19]'s counts to
within 3% (geometric mean 1.01x). At *s* = 2, the series depth of [Zulehner-19]'s own AND, the bolt-on advantage is 1.45x;
it grows with *s*, at some cost in speed: more t-gates in series means a slower clock ramp for the same energy.

<table>
<tr><th align="left" rowspan="2">circuit</th><th align="left"><a href="https://arxiv.org/abs/1809.02421">[Zulehner-19]</a> (count only)</th><th align="left" colspan="5">bolt-ons merged into [Zulehner-19]'s circuit (counted): t-gates and bolt-on advantage, at most <i>s</i> t-gates in series</th></tr>
<tr><th align="left">t-gates, fully pipelined, advanced schedule</th><th align="left"><i>s</i> = 2 (as [Zulehner-19])</th><th align="left"><i>s</i> = 3</th><th align="left"><i>s</i> = 4</th><th align="left"><i>s</i> = 5</th><th align="left"><i>s</i> = 8</th></tr>
<tr><td>apex5</td><td>112,208</td><td>88,968 (1.26x)</td><td>70,596 (1.59x)</td><td>67,264 (1.67x)</td><td>65,324 (1.72x)</td><td>62,700 (1.79x)</td></tr>
<tr><td>ex4p</td><td>136,080</td><td>111,180 (1.22x)</td><td>77,920 (1.75x)</td><td>73,144 (1.86x)</td><td>66,728 (2.04x)</td><td>61,928 (2.20x)</td></tr>
<tr><td>o64</td><td>23,936</td><td>20,644 (1.16x)</td><td>19,412 (1.23x)</td><td>13,624 (1.76x)</td><td>13,520 (1.77x)</td><td>12,992 (1.84x)</td></tr>
<tr><td>i3</td><td>18,528</td><td>15,804 (1.17x)</td><td>11,840 (1.56x)</td><td>11,484 (1.61x)</td><td>8,832 (2.10x)</td><td>6,440 (2.88x)</td></tr>
<tr><td>i5</td><td>50,384</td><td>25,088 (2.01x)</td><td>25,088 (2.01x)</td><td>25,088 (2.01x)</td><td>25,088 (2.01x)</td><td>25,088 (2.01x)</td></tr>
<tr><td>i8</td><td>117,504</td><td>66,524 (1.77x)</td><td>55,208 (2.13x)</td><td>46,748 (2.51x)</td><td>39,588 (2.97x)</td><td>39,656 (2.96x)</td></tr>
<tr><td>apex6</td><td>87,216</td><td>57,224 (1.52x)</td><td>43,248 (2.02x)</td><td>42,744 (2.04x)</td><td>41,380 (2.11x)</td><td>40,964 (2.13x)</td></tr>
<tr><td>x3</td><td>88,112</td><td>60,400 (1.46x)</td><td>42,372 (2.08x)</td><td>45,848 (1.92x)</td><td>40,764 (2.16x)</td><td>39,012 (2.26x)</td></tr>
<tr><td>rot</td><td>161,504</td><td>102,092 (1.58x)</td><td>82,492 (1.96x)</td><td>75,968 (2.13x)</td><td>70,176 (2.30x)</td><td>65,140 (2.48x)</td></tr>
<tr><td>i6</td><td>29,984</td><td>22,844 (1.31x)</td><td>17,224 (1.74x)</td><td>13,492 (2.22x)</td><td>13,492 (2.22x)</td><td>13,492 (2.22x)</td></tr>
<tr><td>frg2</td><td>92,288</td><td>62,488 (1.48x)</td><td>51,520 (1.79x)</td><td>42,836 (2.15x)</td><td>42,904 (2.15x)</td><td>37,424 (2.47x)</td></tr>
<tr><td>pair</td><td>245,584</td><td>178,020 (1.38x)</td><td>149,072 (1.65x)</td><td>140,948 (1.74x)</td><td>128,772 (1.91x)</td><td>119,240 (2.06x)</td></tr>
<tr><td>c5315</td><td>293,152</td><td>182,876 (1.60x)</td><td>133,916 (2.19x)</td><td>103,024 (2.85x)</td><td>102,616 (2.86x)</td><td>102,536 (2.86x)</td></tr>
<tr><td>i4</td><td>59,776</td><td>32,808 (1.82x)</td><td>20,488 (2.92x)</td><td>16,504 (3.62x)</td><td>15,864 (3.77x)</td><td>12,504 (4.78x)</td></tr>
<tr><td>i7</td><td>42,384</td><td>33,224 (1.28x)</td><td>23,408 (1.81x)</td><td>23,080 (1.84x)</td><td>18,752 (2.26x)</td><td>18,752 (2.26x)</td></tr>
<tr><td>i2</td><td>58,864</td><td>50,652 (1.16x)</td><td>34,560 (1.70x)</td><td>29,668 (1.98x)</td><td>32,356 (1.82x)</td><td>20,412 (2.88x)</td></tr>
<tr><td>c7552</td><td>474,912</td><td>287,820 (1.65x)</td><td>257,928 (1.84x)</td><td>246,324 (1.93x)</td><td>245,764 (1.93x)</td><td>241,632 (1.97x)</td></tr>
<tr><td>c2670</td><td>152,032</td><td>104,356 (1.46x)</td><td>73,072 (2.08x)</td><td>55,104 (2.76x)</td><td>49,384 (3.08x)</td><td>49,244 (3.09x)</td></tr>
<tr><td>des</td><td>499,184</td><td>326,572 (1.53x)</td><td>268,512 (1.86x)</td><td>242,108 (2.06x)</td><td>220,636 (2.26x)</td><td>212,156 (2.35x)</td></tr>
<tr><td>i10</td><td>503,184</td><td>345,984 (1.45x)</td><td>274,476 (1.83x)</td><td>251,080 (2.00x)</td><td>238,592 (2.11x)</td><td>233,088 (2.16x)</td></tr>
<tr><td>geometric mean</td><td></td><td>1.45x</td><td>1.86x</td><td>2.09x</td><td>2.23x</td><td>2.42x</td></tr>
</table>

The merge is greedy: it takes each merge that fits, in order, and never undoes one. So a larger *s* is not always better
(x3 at *s* = 4, i2 at *s* = 5, frg2 at *s* = 5, i8 at *s* = 8); the best over all limits up to *s* is never worse than the
column for *s*. The schedule also follows `synth/count2lal.py`'s convention, the one that reproduces Table 1, under which an
output that another node reads may be decomputed before the last stage. With every output kept to the last stage, as the
text of [Zulehner-19] says (`count_merge4l.py --keep-outputs`), the means are 1.46x, 1.87x, 2.10x, 2.24x and 2.43x.

The same merge with the straightforward schedule on both sides (counted, at most 4 t-gates in series; our merged circuits
scheduled without early decomputation, against [Zulehner-19]'s fully pipelined, straightforward column) gives **2.80x**,
the geometric mean over Table 1 and our three circuits (23 benchmarks; 2.79x over Table 1 alone). The built rings below do better than the counted merge at the same depth (2.69x at up to 5
in series, against 2.23x counted at *s* = 5): they are mapped from the benchmarks themselves, by ABC, into functions of up to
5 inputs, where [Zulehner-19] used ABC's and-inverter graphs (dc2). Part of the built advantage therefore comes from that
mapping, which a flow in [Zulehner-19]'s style could also use. [Zulehner-19]'s advanced schedule is their 2018 heuristic;
[Ushioda-26] reports better decompute schedules for 2LAL, and better scheduling and bolt-on merging are independent, so the
two could be combined.

**Built**: every Table 1 benchmark. Each is mapped to functions of at most 5 inputs, with one clock bolt-on per function, so
at most 5 t-gates in series: their advantage is not at [Zulehner-19]'s depth of 2 (for that, see Counted above).

<table>
<tr><th align="left" rowspan="2">circuit</th><th align="left" colspan="3">bolt-on ring (this work)</th><th align="left"><a href="https://arxiv.org/abs/1809.02421">[Zulehner-19]</a> (count only)</th><th align="left" rowspan="2">bolt-on advantage</th><th align="left" rowspan="2">status</th></tr>
<tr><th align="left">bolt-ons</th><th align="left">depth (nodes)</th><th align="left">t-gates</th><th align="left">t-gates, fully pipelined, advanced schedule</th></tr>
<tr><td>apex5</td><td>349</td><td>4</td><td><a href="W4_APEX5_K5/W4_APEX5_K5_schem.png">45,832</a></td><td>112,208</td><td>2.4x</td><td>built and simulated</td></tr>
<tr><td>ex4p</td><td>404</td><td>5</td><td><a href="W4_EX4P_K5/W4_EX4P_K5_schem.png">66,556</a></td><td>136,080</td><td>2.0x</td><td>built and simulated</td></tr>
<tr><td>o64</td><td>41</td><td>4</td><td><a href="W4_O64_K5/W4_O64_K5_schem.png">13,908</a></td><td>23,936</td><td>1.7x</td><td>built and simulated</td></tr>
<tr><td>i3</td><td>39</td><td>3</td><td><a href="W4_I3_K5/W4_I3_K5_schem.png">10,944</a></td><td>18,528</td><td>1.7x</td><td>built and simulated</td></tr>
<tr><td>i5</td><td>66</td><td>5</td><td><a href="W4_I5_K5/W4_I5_K5_schem.png">16,088</a></td><td>50,384</td><td>3.1x</td><td>built and simulated</td></tr>
<tr><td>i8</td><td>339</td><td>5</td><td><a href="W4_I8_K5/W4_I8_K5_schem.png">46,612</a></td><td>117,504</td><td>2.5x</td><td>built and simulated</td></tr>
<tr><td>apex6</td><td>186</td><td>5</td><td><a href="W4_APEX6_K5/W4_APEX6_K5_schem.png">38,308</a></td><td>87,216</td><td>2.3x</td><td>built and simulated</td></tr>
<tr><td>x3</td><td>175</td><td>4</td><td><a href="W4_X3_K5/W4_X3_K5_schem.png">32,416</a></td><td>88,112</td><td>2.7x</td><td>built and simulated</td></tr>
<tr><td>rot</td><td>237</td><td>8</td><td><a href="W4_ROT_K5/W4_ROT_K5_schem.png">53,992</a></td><td>161,504</td><td>3.0x</td><td>built and simulated</td></tr>
<tr><td>i6</td><td>67</td><td>1</td><td><a href="W4_I6_K5/W4_I6_K5_schem.png">6,832</a></td><td>29,984</td><td>4.4x</td><td>built and simulated</td></tr>
<tr><td>frg2</td><td>277</td><td>4</td><td><a href="W4_FRG2_K5/W4_FRG2_K5_schem.png">34,580</a></td><td>92,288</td><td>2.7x</td><td>built and simulated</td></tr>
<tr><td>pair</td><td>394</td><td>6</td><td><a href="W4_PAIR_K5/W4_PAIR_K5_schem.png">70,988</a></td><td>245,584</td><td>3.5x</td><td>built and simulated</td></tr>
<tr><td>c5315</td><td>370</td><td>7</td><td><a href="W4_C5315_K5/W4_C5315_K5_schem.png">81,384</a></td><td>293,152</td><td>3.6x</td><td>built and simulated</td></tr>
<tr><td>i4</td><td>66</td><td>4</td><td><a href="W4_I4_K5/W4_I4_K5_schem.png">20,352</a></td><td>59,776</td><td>2.9x</td><td>built and simulated</td></tr>
<tr><td>i7</td><td>103</td><td>2</td><td><a href="W4_I7_K5/W4_I7_K5_schem.png">19,584</a></td><td>42,384</td><td>2.2x</td><td>built and simulated</td></tr>
<tr><td>i2</td><td>67</td><td>5</td><td><a href="W4_I2_K5/W4_I2_K5_schem.png">25,616</a></td><td>58,864</td><td>2.3x</td><td>built and simulated</td></tr>
<tr><td>c7552</td><td>425</td><td>10</td><td><a href="W4_C7552_K5/W4_C7552_K5_schem.png">124,176</a></td><td>474,912</td><td>3.8x</td><td>built and simulated</td></tr>
<tr><td>c2670</td><td>238</td><td>7</td><td><a href="W4_C2670_K5/W4_C2670_K5_schem.png">59,888</a></td><td>152,032</td><td>2.5x</td><td>built and simulated</td></tr>
<tr><td>des</td><td>1,118</td><td>6</td><td><a href="W4_DES_K5/W4_DES_K5_schem.png">180,840</a></td><td>499,184</td><td>2.8x</td><td>built</td></tr>
<tr><td>i10</td><td>634</td><td>10</td><td><a href="W4_I10_K5/W4_I10_K5_schem.png">150,952</a></td><td>503,184</td><td>3.3x</td><td>built</td></tr>
<tr><td><b>Table 1, total</b></td><td></td><td></td><td><b>1,099,848</b></td><td><b>3,246,816</b></td><td><b>3.0x</b> (geometric mean 2.7x)</td><td></td></tr>
<tr><td>ti74181</td><td>22</td><td>4</td><td><a href="W4_TI74181_K5/W4_TI74181_K5_schem.png">3,388</a></td><td>7,760</td><td>2.3x</td><td>built and simulated</td></tr>
<tr><td>ti74181, at most 4 in series</td><td>23</td><td>5</td><td><a href="W4_TI74181_K4/W4_TI74181_K4_schem.png">3,956</a></td><td>7,760</td><td>2.0x</td><td>built and simulated</td></tr>
<tr><td>c880</td><td>92</td><td>7</td><td><a href="W4_C880_K5/W4_C880_K5_schem.png">21,380</a></td><td>76,944</td><td>3.6x</td><td>built and simulated</td></tr>
<tr><td>mac8 (<i>y</i> = <i>s</i> + <i>a</i>·<i>w</i>, 8 bits)</td><td>192</td><td>10</td><td><a href="W4_MAC8_K5/W4_MAC8_K5_schem.png">51,688</a></td><td>177,552</td><td>3.4x</td><td>built and simulated</td></tr>
</table>

The 74181, c880 and mac8 are not in Table 1. For them, the [Zulehner-19] column is computed by `synth/count2lal.py`, which
reproduces all 40 t-gate counts of Table 1's two fully pipelined columns (20 benchmarks, straightforward and advanced). It
departs from the paper's text in two places, found by matching the table: outputs are not treated as marked nodes, and the
retractile circuits' Rule 2 lift is applied differently (`count2lal.py --as-written` follows the text instead). *Depth (nodes)*: the number of nodes, one tick each, that the forward cascade spans; every bolt-on sits at one node, and data moves one node per tick. The reverse cascade mirrors it. *Fully pipelined, advanced schedule*: [Zulehner-19] Table 1 counts each benchmark four ways, retractile or fully pipelined, each with a straightforward or an advanced schedule. The fully pipelined circuits are quad-rail 2LAL, the kind of circuit built here, and the advanced schedule is the smaller of their two counts. The retractile circuits are smaller but are a different kind of circuit (not pipelined), so they are not compared. The t-gate counts link to each ring's schematic. Some outputs are constant 0
(3 in apex5, 14 in ex4p, 1 in c2670). Such an output is not a line of the ring (in 4LAL a line with both rail pairs at rest
is the spacer, not a 0): it has no bolt-on and is not counted, a consumer takes the constant from the benchmark, and only
the static check compares it with the benchmark; ngspice does not see it. Two rings, des and i10, are built but not simulated: their ngspice runs were stopped after
about a day, with days still to go.

**Simulated** (10 MHz power clock, every check passing, `SIM COMPLETE`; run 2026-11-29 to 12-01 on these decks, except pair).
These runs are smoke tests: ngspice sees only the few input words in flight during 4 to 20 clock cycles (o64's output, for one,
is 1 on all of them). The evidence that each ring computes its benchmark is the static check (below). The rings ran with
ngspice's KLU solver (`--klu`), which has given wrong answers on other circuits; as a cross-check, i6 and i3 also ran with the
default solver, and so did o64 at six t-gates in series ([the tutorial](../TUTORIAL.md#7-simulate-them)): all three energies
agree with KLU's to all six digits ngspice prints. ti74181 also ran with the default solver, for 20 clock cycles, at three
clock frequencies (below).

| circuit | t-gates | clock cycles | checks | failures | energy per clock cycle | ngspice run time |
|---|---|---|---|---|---|---|
| ti74181 | 3,388 | 8 | 5 | 0 | 182 fJ | 0.1 h |
| ti74181 (default solver) | 3,388 | 20 | 17 | 0 | 177 fJ | 4.6 h |
| ti74181 at K = 4 | 3,956 | 8 | 5 | 0 | 188 fJ | 0.1 h |
| i6 | 6,832 | 6 | 5 | 0 | 1.08 pJ | 0.2 h |
| i6 (default solver) | 6,832 | 6 | 5 | 0 | 1.08 pJ | 4.1 h |
| i3 | 10,944 | 6 | 4 | 0 | 0.73 pJ | 0.6 h |
| i3 (default solver) | 10,944 | 6 | 4 | 0 | 0.73 pJ | 18.9 h |
| o64 | 13,908 | 8 | 5 | 0 | 0.90 pJ | 0.9 h |
| i5 | 16,088 | 8 | 5 | 0 | 0.88 pJ | 1.0 h |
| i7 | 19,584 | 6 | 4 | 0 | 2.71 pJ | 1.2 h |
| c880 | 21,380 | 8 | 4 | 0 | 1.04 pJ | 1.4 h |
| i4 | 20,352 | 8 | 5 | 0 | 1.33 pJ | 2.3 h |
| i2 | 25,616 | 8 | 5 | 0 | 1.39 pJ | 3.2 h |
| mac8 | 51,688 | 10 | 4 | 0 | 2.81 pJ | 4.4 h |
| c2670 | 59,888 | 8 | 4 | 0 | 2.97 pJ | 5.8 h |
| ex4p | 66,556 | 8 | 5 | 0 | 3.40 pJ | 5.8 h |
| frg2 | 34,580 | 8 | 5 | 0 | 2.10 pJ | 7.3 h |
| apex6 | 38,308 | 8 | 5 | 0 | 2.19 pJ | 8.1 h |
| x3 | 32,416 | 8 | 5 | 0 | 1.86 pJ | 8.6 h |
| c5315 | 81,384 | 8 | 4 | 0 | 4.21 pJ | 15.1 h |
| rot | 53,992 | 10 | 5 | 0 | 2.49 pJ | 15.5 h |
| c7552 | 124,176 | 10 | 4 | 0 | 6.83 pJ | 19.2 h |
| i8 | 46,612 | 8 | 5 | 0 | 2.89 pJ | 19.5 h |
| apex5 | 45,832 | 8 | 5 | 0 | 2.52 pJ | 28.5 h |
| pair (before the release) | 70,988 | 8 | 4 | 0 | 3.62 pJ | 50.9 h |

The runs shared the machine, up to nine at a time, so their run times are only a rough guide. pair was not rerun: its row
is from a run of 2026-11-26 to 11-28 on a deck that differs from the one here only in comments and plot commands. Seventeen
other rings were run both then and now, and gave the same checks and energies to all six digits.

**Energy.** ngspice gives useful but uncalibrated energy measurements. The decks use the Sky130 open-source PDK's transistor
models, every transistor the same size (W 500 nm, L 150 nm), a fixed load of about 4 fF per wire to stand in for wiring, and
a 1.9 V supply. This is a netlist, not a layout, with ideal clock sources: the power-clock generator and its distribution
are not modeled. Frequencies are those of the four-phase power clock, and energies are per clock cycle, for the whole bench
ring: both cascades and the pad that scrambles the inputs (the t-gate counts leave the pad out). The decks' own frequency
parameter (`Hz`) and the `UTENERGY` line ngspice prints count a *period* of eight ticks, two clock cycles, a convention of
the deck framework, which also serves logic families whose stage spans eight ticks; the runners give the deck half the clock
frequency and report half its energy. Per clock cycle, the whole ti74181 bench ring takes:

| power clock | 2 MHz | 10 MHz | 40 MHz |
|---|---|---|---|
| energy per clock cycle | 82.6 fJ | 177 fJ | 642 fJ |

The energy per clock cycle falls as the clock slows, as adiabatic logic should. Three points determine the three terms of
E = *L*/*f* + *E*₀ + *b*·*f*, so they describe the data without testing the model: *L* = 77.7 fJ·MHz (77.7 nW, a constant
power such as leakage), *E*₀ = 12.3 fJ (a flat term per clock cycle, also found in plain 2LAL buffer rings and not yet
attributed; a flat term is the usual sign of non-adiabatic loss), and *b* = 15.7 fJ/MHz (the adiabatic loss, proportional to
the clock frequency). The library's unit-test benches ([lib](../lib/README.md#unit-test-benches)) give the same form. Their
ratio *E*₀/*b* is 0.62 to 0.86 MHz, close to a plain buffer ring's 0.76: the flat loss scales with the adiabatic loss in
both, which is consistent with, but does not show, the bolt-ons adding no flat loss of their own. More frequencies would test
the model.

**Where fewer t-gates are possible.** Bolt-ons gain most on wide functions: products of three or more literals, sums of
products, majority, and general lookup tables. There, one bolt-on replaces several AND stages and the buffers between them.
Routing functions (inversion, CNOT, swaps, Fredkin, multiplexers) are cheapest steered ([Sources and effects](../4LAL.md#sources-and-effects)).

o64 and i3 gain least (1.7x). Their 130 and 132 inputs are carried through every node, so buffers are 9,968 of o64's 13,908
t-gates and 7,216 of i3's 10,944. For such a circuit each layer saved matters most: o64 is also built with up to 2, 3, 4
and 6 t-gates in series (`W4_O64_K2` ... `W4_O64_K6`, built and simulated), and at 6 its layers fall from 4 to 3 and its
advantage rises to 2.14x ([the user tutorial](../TUTORIAL.md)).

## How the circuits are checked

- **In ngspice.** The synthesizer embeds a self-test in each ngspice deck. After the simulation, the deck's control script
  checks the waveforms on every clock cycle at three sets of taps: the inputs where they enter, the outputs, and the inputs
  returned by the reverse cascade. At each tap it reads the line from both of its rail pairs, which must disagree (exactly one
  pulses); the outputs must be the function of the inputs, and the returned inputs equal to those that entered. Nodes inside
  the ring are not checked in ngspice. It prints the number of checks and failures, then
  `SIM COMPLETE` if the run reached the end of the simulation. ngspice sees only the few input words in flight during the run.
- **Statically.** On every input word up to 16 inputs; beyond that, on 65,536 random words and a few directed ones. The
  random words are of mixed bias (each bit 1 with probability 1/2, 1/16, 15/16, 1/4 or 3/4 in turn), since at even odds
  some outputs never change: o64's, an OR of 65 products, is 1 on every one of 65,536 such words, so a ring stuck at 1
  would pass. A few outputs change rarely even then: c2670's G311 and G150 and i10's pv775 never in 65,536 such words, and
  two more seldom. For these five, `tools/find_words.py` had Yosys find a word that changes each, kept in
  `benchmarks/words/`. The check stops if any output that is not constant is seen at only one
  value. It checks the mapped logic against the benchmark's published BLIF, every bolt-on's subcircuit, as written in the
  deck, at switch level, on every word of its own inputs, and the ring, cell by cell, as built. Beyond 16 inputs this is
  strong evidence, not a proof that the ring is right on every word.
- **ngspice version and how to run.** ngspice 47 on Windows, console build. `python tools/run_rings.py ti74181` runs a
  ring in a folder of its own under `out/run/`, with the framework and libraries copied beside it (by hand:
  `ngspice_con.exe -b W4_TI74181_K5.cir` in a directory that holds the deck and its included files, at the deck's own
  setting, a 10 MHz power clock). It prints `UNITTEST W4_TI74181_K5 17 checks 0 failures` after about 4 hours with the
  default solver. Run time grows faster than the
  circuit: with the default solver, i6 (6,832 t-gates) took 1.9 hours and i3 (10,944) 8.4 hours; with `--klu`, 0.3 and 0.7
  hours. The GUI build shows the transient's progress
  in its window title and writes the output to a log: `ngspice.exe -b -o log.txt W4_I6_K5.cir`. We have run
  everything on Windows only.
