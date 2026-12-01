# Reproducing everything

Part of [aasrc/4LAL](README.md).

Everything here can be made again from its sources and run again: the library and its drawings, the 28 benchmark rings
(o64 at five series limits among them), their galleries and the depth figure, and the ngspice results in the READMEs (the
`checks` stage runs those that are not one bench per ring at 10 MHz). One command does it, stage by stage:

    python tools/reproduce.py

**Be prepared for days of run time,** almost all of it ngspice simulating the largest benchmark rings. On our 10-core
machine (2026-11-29 to 12-01, up to nine ngspice runs at a time), every stage except three rings took about two days. Those
three take longer: pair about two days on its own, and des and i10 have not been simulated to the end (each was stopped
after about a day, with days still to go). The `rings` stage includes them; to leave them out, run `tools/run_rings.py` with
a list of rings instead.

## What you need

- Python 3 with Pillow, py7zr and YoWASP Yosys: `pip install pillow py7zr yowasp-yosys`. py7zr unpacks the benchmark
  archives; Yosys (with ABC inside) makes the 74181 and mac8 benchmarks. Neither is needed for anything else.
- ngspice (our runs used version 47). See [AGENTS.md](AGENTS.md#running-ngspice) for how the scripts find it.
- Memory: each ring run took up to about 2 GB in our runs. Our machine (AMD Ryzen AI 9 365, 10 cores, 32 GB, Windows 11) ran six
  rings at a time. On Windows each run is capped (`--limit-gb`, default 8), so one run that grows cannot take the machine
  down; elsewhere there is no cap, so start with fewer runs at a time.
- Disk: up to about 100 MB per ring run under `out/run/`, a few GB in all.

## The stages

| stage | what it does | time on our machine |
|---|---|---|
| `fetch` | Downloads the benchmarks' BLIF files into `benchmarks/blif/` and checks their SHA-256 sums; makes the 74181 and mac8 | minutes |
| `static` | `tools/selftest.py --all`: regenerates the library, its drawings, every ring, its schematic, the galleries and the depth figure, compares each with the file kept here byte for byte, and runs every static check | about 4 h (with ngspice running beside it) |
| `lib` | Every unit-test bench in [lib/](lib/README.md) (26) in ngspice with the power clock at 2, 10 and 40 MHz, then at 10 MHz with reset | about 1 h (two at a time) |
| `rings` | Every benchmark ring (28) in ngspice with a 10 MHz power clock, with KLU, several at a time | about a day and a half for 17 of them, three at a time; i8 and c7552 about 20 h each, apex5 about 29 h, pair about two days, des and i10 several days each |
| `checks` | The other ngspice results in the READMEs: [Zulehner-19]'s two o64 rings (built by `synth/synth4l.py`, then run with KLU at 10 MHz), the default solver's cross-checks of KLU (i6, i3, o64 at six in series) and the ti74181 ring at 2, 10 and 40 MHz | about a day |

Run one stage, or a few: `python tools/reproduce.py --stages static,lib`. `--dry-run` prints the commands without running
them. `--slots N` sets how many ngspice runs go at once (default: about one per physical core less two, at most six).

## Stopping and starting again

Each stage stops the run if it fails, with the command that failed. Fix the cause and give the same `reproduce.py` command
again. The `rings` and `checks` stages do not run again a ring whose earlier run passed from the same inputs: each run folder
keeps `INPUTS.sha256`, a fingerprint of the deck and every file it includes (`th.cir` among them; a library it does not
include is left out), the clock, the run length, the solver and the contents of the ngspice executable, and a change to
any of them runs the ring again. ngspice cannot resume a run
partway, so a ring that was stopped starts again from the beginning. A run folder claimed by another `run_rings.py` is left
alone and gets no verdict, so the stage fails; after a shutdown, add `--reclaim` to the `run_rings.py` command that
`reproduce.py` prints, to take back the folders the stopped runs had claimed.

`python tools/run_rings.py --status` lists the rings running. On Windows, `--gui` (run_rings.py) uses ngspice's GUI build,
whose window title shows each run's progress in percent.

## Reading the results

- Every bench prints its own verdict: `UNITTEST <name> N checks 0 failures`, then `SIM COMPLETE` once the simulation reached
  its end. A count of failures means nothing without `SIM COMPLETE`.
- `lib/run_ut4l.py` ends with `N of N runs ok`. `tools/run_rings.py` writes a line per ring to `out/run/rings.log` as it
  starts and as it finishes, with the checks, the energy per clock cycle and the run time; each run's full log is
  `out/run/<ring folder>/log.txt`.
- Compare with the tables in [lib/README.md](lib/README.md) and [benchmarks/README.md](benchmarks/README.md). Energies depend on the
  ngspice version and the solver; the checks should not.

## KLU

The `rings` stage uses ngspice's KLU solver (`.options klu`). On a 6,832 t-gate ring KLU gave the same checks and energy as
the default solver, 19 times faster; without it the rings take weeks. But KLU has given silently wrong answers on other
circuits. Before trusting the results, run one small ring with the default solver as well and compare:
`python tools/run_rings.py i6 --freq 10e6` (no `--klu`).
