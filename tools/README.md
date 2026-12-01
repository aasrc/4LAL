# 4LAL: tools

Part of [aasrc/4LAL](../README.md). Run from the repository's root folder; `python <program> --help` lists the options of
those that have any.

**Checking and reproducing**

- **`tools/selftest.py [--all] [--ngspice]`** checks that the repository is consistent: it regenerates the library, its
  drawings and a ring (every ring with `--all`) in a scratch copy, compares each file with the one kept here byte for byte,
  and runs every static check. About a minute; run it before and after any change. `--ngspice` also runs two benches.
  Without the BLIFs (a fresh checkout) it checks the ring against its kept mapping rather than the benchmark, skips the
  galleries, and says so on its last line.
- **`tools/reproduce.py`** regenerates and re-runs everything, stage by stage; see [REPRODUCE.md](../REPRODUCE.md).

**The benchmarks' sources** (in `benchmarks/blif/`, which is not part of the repository)

- **`tools/fetch_bench.py`** downloads the BLIF files of the twenty [Zulehner-19] benchmarks and c880 from P. Fišer's
  collection and checks them against `tools/SHA256SUMS`. Needs py7zr.
- **`tools/make_ti74181.py`** makes `ti74181.blif`, the TI 74181 ALU, from the ISCAS high-level models of [Hansen-99], and
  checks it against their behavioral model on every input word. Needs YoWASP Yosys.
- **`tools/make_mac.py N`** makes `mac<N>.blif`, the multiply-accumulate *y* = *s* + *a*·*w* with *N*-bit operands, and
  checks it against Python's arithmetic. Needs YoWASP Yosys.
- **`tools/make_aig.py [NAME ...]`** makes the and-inverter graphs in `benchmarks/aig/` with ABC, as [Zulehner-19] made
  theirs. They are kept here, so only a new benchmark needs it. Needs YoWASP Yosys.
- **`tools/find_words.py NAME ...`** finds directed check words for a benchmark's outputs that random words show at only one
  value (Yosys's SAT solver), checks each against the BLIF, and keeps them in `benchmarks/words/<NAME>.txt`, which the static
  checks read. Only a new benchmark needs it. Needs YoWASP Yosys.

**Running ngspice**

- **`tools/run_rings.py NAME ... | all [--klu] [--slots N]`** runs benchmark rings in ngspice, smallest first, several at a
  time, each in its own folder under `out/run/`, with a line per ring in `out/run/rings.log`. Restarting with the same
  command skips the rings that passed from the same inputs (`INPUTS.sha256` in each folder); a ring claimed by another
  run_rings gets no verdict, and the command exits 1. `--status` lists the rings running. NAME may also be a ring deck's path, such as [Zulehner-19]'s construction from
  `synth/synth4l.py` (out/synth4l/). See [REPRODUCE.md](../REPRODUCE.md#klu) on `--klu`.
- **`tools/capped.py GB program.py ...`** runs a program with each process it starts capped at GB of memory (Windows), so a
  large build cannot take the machine down.

Modules the programs import, not run on their own: `tree4l.py` (the repository's folders, the static checks' words, and
preparing an ngspice run folder), `blif4l.py` (reading and simulating BLIF files). `SHA256SUMS`: the benchmarks' checksums.
