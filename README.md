# CLIP-3D

Closed-loop architecture-to-physical lifting and analytical thermal-aware
floorplanning for early-stage 3D-IC design space exploration.

An architectural simulator reports instructions per cycle under idealised
timing.  It does not know the per-block power map, the cache geometry, the
tier assignment, or the wire delay that decide what a 3D-stacked design
actually delivers once the heat-sink limit throttles its clock.  CLIP-3D
closes that loop for every candidate of an architectural sweep, with one
HotSpot solve and two gem5 passes per candidate:

1. **Lifting.** The first gem5 pass at nominal timing gives activity counts;
   McPAT turns them into per-unit power and area; CACTI gives every cache its
   geometry and access time.  The core is split into functional blocks with a
   calibrated area model, the L2 into banks.
2. **Analytical floorplanning.** On a two-tier half-area die the tier
   assignment of the four cores and four L2 bank groups is searched with a
   Fiduccia-Mattheyses pass, then the positions of all blocks are solved by
   L-BFGS-B from a single computed start.  The objective is the delivered
   throughput itself: the closed-form sustainable clock, evaluated on a smooth
   thermal proxy, times the first-pass IPC, minus the round-trip wire penalty
   of the worst core.  The maxima, the clock clip, and the overlap penalty use
   smooth surrogates inside the solve; the committed layout is evaluated with
   the exact operators.  Legalisation,
   an exact zero-overlap repair, and equal-power whitespace redistribution
   produce the committed layout.
3. **Validation and feedback.** One HotSpot solve of the committed layout gives
   the peak temperature; the closed-form clock turns it into the sustainable
   frequency; the layout's wire and TSV delay become cache latencies; a second
   gem5 pass at that clock with those latencies gives the delivered throughput.

The repository is built on [Cool-3D](https://github.com/iCAS-SJTU/Cool-3D),
which wires gem5, McPAT, CACTI, and HotSpot together; see
[`third_party/README.md`](third_party/README.md) for every component, its
pinned revision, and our patches, and [`PROVENANCE.md`](PROVENANCE.md) for
what is ours.

| directory | content | start here |
|---|---|---|
| `clip3d/` | the Python package: `lifting/`, `floorplan/`, `thermal/`, `sim/`, `flow/` | `docs/flow.md` |
| `scripts/` | entry points: one cell, the grid, first-pass regeneration, the CACTI table, a summary, an environment check | this file |
| `configs/` | two-tier stack and materials, two cooling envelopes, the architecture grid, the workloads | `docs/parameters.md` |
| `data/` | the CACTI geometry table and the first-pass gem5 and McPAT results of the 120 evaluated cells (8 MB) | `clip3d/lifting/first_pass.py` |
| `workloads/custom/` | the MATMUL, STENCIL, and STREAM programs | `make -C workloads/custom` |
| `third_party/` | gem5, CACTI, HotSpot, SPLASH-2 as pinned submodules; McPAT and the Cool-3D plumbing vendored; our patches | `third_party/README.md` |
| `docker/` | one image with the four simulators built from the pinned sources | `docker/README.md` |
| `docs/` | the stage sequence, the main modelling parameters, the closed-form derivation | |
| `tests/` | simulator-free checks of the analytical stage on shipped data | `python3 -m pytest tests` |

## Setup

Linux x86-64.  Either build the tools on the host or use the container.

```bash
git clone --recurse-submodules https://github.com/shuoren-mike/Clip3D.git clip3d && cd clip3d
bash setup.sh            # submodules, patches, McPAT + CACTI + HotSpot + gem5 (about an hour), workloads
source setenv.sh         # tool roots; repeat in every new shell
python3 scripts/check_setup.py
```

`bash setup.sh --no-gem5` skips the gem5 build; the shipped first-pass data
and `--no-second-pass` runs do not need it.  The container does the same
inside an image:

```bash
docker compose -f docker/docker-compose.yml build      # about an hour, compiles gem5
docker compose -f docker/docker-compose.yml run --rm clip3d python3 scripts/check_setup.py
```

## Running CLIP-3D

The repository contains the CLIP-3D flow and its inputs.  The baseline flows
and the comparison and sensitivity scripts of the paper are not part of it.

Every cell is one workload and one cache configuration; the grid has six
workloads and twenty configurations (`configs/architectures.yaml`).  The
shipped first-pass data lets a run start at the lifting stage.

```bash
# one cell: tier assignment, floorplan, HotSpot, closed-form clock, second gem5 pass (about 10 min)
python3 scripts/run_cell.py fft arch_001_L2128kB_L1D16kB

# the whole grid, 16 cells in parallel (about 2 hours on 16 cores); resumable
python3 scripts/run_sweep.py --jobs 16
python3 scripts/summarize.py work/runs/summary.json

# layouts, temperatures and clocks only, no gem5 (about 8 min per cell)
python3 scripts/run_sweep.py --jobs 16 --no-second-pass

# regenerate the first-pass data itself (gem5 + McPAT + the two-point calibration, 1 to 5 min per cell)
python3 scripts/run_first_pass.py --all --jobs 16 --out data/first_pass_regenerated
```

Each cell writes `work/runs/<workload>/<arch>/row.json` with the tier
assignment, the committed layout's peak temperature and sustainable clock,
the cache latencies, and the first- and second-pass IPC and throughput, next
to the floorplan files, the power trace, and the HotSpot steady-state output
(`layout/`) and the second gem5 pass (`second_pass/`).  A cell with an
existing `row.json` is not recomputed; use a new `--out` directory to rerun it
with other options.  `--first-pass <dir>` selects regenerated first-pass data.

The flow uses no random numbers, so a run is repeatable on one machine.  The
continuous solve is a gradient descent with finite-difference gradients, and
its result depends on the floating-point backend (BLAS, numpy, compiler): on
a different backend some cells settle in a neighbouring local minimum, with a
different layout, peak temperature, and sustainable clock.  The Docker recipe
pins the tool sources and the Python stack.  gem5's SE mode copies the
launching process's environment and working directory into the simulated
program, so the second-pass IPC also varies slightly between installations.
Individual cells can therefore differ from the published numbers; compare
layouts within one installation, as the paper does, and compare conclusions
per workload.

## Conventions

- Lengths inside the floorplanner are millimetres; floorplan files are metres
  on a 1 um grid.  Tier 0 is the interposer-side die, tier 1 the heat-sink side.
- A tier assignment is eight bits, cores 0 to 3 then L2 bank groups 0 to 3.
- The delivered throughput is the sum of the four cores' IPC from the second
  pass times the sustainable clock in GHz.
- The stressed cooling envelope (package resistance 5.0 K/W) is the default;
  `--cooling realistic` selects 3.5 K/W.

## Requirements

Python 3.10+ with numpy, scipy, PyYAML (`pip install -e .`); gcc and the
gem5 build dependencies listed in `docker/Dockerfile`; about 12 GB of disk
for the gem5 build.  HotSpot is the only simulator the analytical stage
needs at run time.

## Licence

Code and data in this repository: MIT (`LICENSE`).  Third-party components
keep their own licences (`PROVENANCE.md`).

## Citation

```bibtex
@article{ren2026clip3d,
  author  = {Ren, Shuo and Chen, Shixi and Shen, Libo and Han, Yaohui and Jin, Leilei and
             Wang, Chenghan and Zhuang, Zhen and Fu, Rongliang and Yu, Bei and Ho, Tsung-Yi},
  title   = {{CLIP-3D}: Closed-Loop Evaluation of Performance and Physical Constraints for {3D} {ICs}},
  journal = {IEEE Transactions on Computer-Aided Design of Integrated Circuits and Systems},
  year    = {2026},
  note    = {to appear}
}
```
