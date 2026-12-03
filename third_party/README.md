# third_party: the simulators CLIP-3D builds on

CLIP-3D is built on [Cool-3D](https://github.com/iCAS-SJTU/Cool-3D) (iCAS Lab, SJTU, MIT
license), which wires gem5, McPAT, CACTI, and HotSpot into one early-stage 3D-IC evaluation
toolchain. This directory holds those components at the exact revisions our results were
produced with. Nothing of ours is inside the submodules; every change we make to a
third-party component is a patch under `patches/` and is applied by `../setup.sh`.

| directory | upstream | pinned commit | role | licence |
|---|---|---|---|---|
| `gem5/` | https://github.com/gem5/gem5 | `461af5157552d916baec732dfc7d8e97a2e781d8` (v23.0.1.0 + 11) | cycle-level CPU simulation: the first pass (nominal cache timing, per-unit activity counts) and the second pass (layout-conditional cache latency) | BSD-3 (gem5) |
| `cacti/` | https://github.com/HewlettPackard/cacti | `1ffd8dfb10303d306ecd8d215320aea07651e878` (CACTI 7.0) | SRAM macro geometry, bank organisation, and access cycles for every L1D/L2 size on the architecture grid | HP (see its `LICENSE`) |
| `HotSpot/` | https://github.com/uvahotspot/HotSpot | `f18831e48cef5d62580585cca0d7fab6c71bc3cc` (v7.0 + 2) | steady-state temperature of the committed two-tier layout (grid model, one solve per candidate) | HotSpot licence (see its `LICENSE`) |
| `splash2_benchmark/` | https://github.com/liuyix/splash2_benchmark | `8c61fb7b8963` | SPLASH-2 kernels (FFT, LU, CHOLESKY) with pthread patches | SPLASH-2 (Stanford) |
| `mcpat/` | the copy shipped in Cool-3D `07d8ab339231` (McPAT 1.3 lineage, HP Labs) | vendored, not a submodule | per-unit dynamic and leakage power from gem5 statistics; the leakage share sets the power-frequency split used by the closed-form clock | HP (see `mcpat/README.md`) |
| `cool3d/` | https://github.com/iCAS-SJTU/Cool-3D `07d8ab339231` | vendored, not a submodule | the Python plumbing that drives the simulators: input parsing, gem5 and McPAT launchers, power-trace and layer-file generation | MIT (notice retained in `cool3d/LICENSE`) |

McPAT and the Cool-3D plumbing are vendored because Cool-3D ships them inside its own
repository rather than as submodules; both keep their original licence files.

## Building

`bash setup.sh` fetches the four submodules at these commits, applies the patches and builds the four tools (gem5 X86 takes about
an hour on 16 cores; McPAT, CACTI, and HotSpot take a minute each). The Docker recipe in
`../docker/` does the same inside an image.

## Patches (`patches/`)

| patch | touches | what it adds |
|---|---|---|
| `gem5/dram-timing.patch` | `configs/common/MemConfig.py` | the DRAM timing used in the evaluation |
| `cool3d/se-cache-latency-arguments.patch` | `examples/example_0/se.py` | command-line arguments that set the L1D and L2 tag, data, and response latencies after the caches are built, so a floorplan's wire and TSV delay reaches the second gem5 pass |
| `cool3d/run-helper-hooks.patch` | `utils/parse_input.py`, `utils/run_helper.py` | L1 size arguments, a parallel-safe run helper (per-run output directories), and the export of the McPAT leakage summary |
| `mcpat/leakage-breakdown.patch` | `main.cc`, `processor.cc`, `processor.h` | chip, core and L2 leakage and dynamic power in the output, used for the leakage share of the closed-form sustainable clock |
| `splash2/clip3d.patch` | `codes/Makefile.config`, `fft.C`, `lu.C`, `cholesky/solve.C` | compiler settings for the gem5 SE-mode build, and optional region-of-interest markers (compiled only with `-DM5_ROI`, which the evaluated build does not set) |

Each patch is a plain `diff -u`; `patch -p1` and `git apply` both accept it.

## What uses them

- `clip3d/sim/` is our thin adapter over `cool3d/utils`: it launches gem5 and McPAT and
  reads their outputs; `GEM5_ROOT`, `MCPAT_ROOT`, `CACTI_ROOT`, and `HOTSPOT_ROOT` default
  to the directories here and are set by `../setup.sh` (`source setenv.sh`).
- `clip3d/lifting/cacti_lut.py` regenerates `data/cacti_lut.json` by calling CACTI once per
  cache size; the shipped table makes this step optional.
- `clip3d/thermal/hotspot.py` runs HotSpot once per committed layout.
- `data/first_pass/` holds the first-pass gem5 and McPAT results for the 120 evaluated
  cells, so the analytical stage and the HotSpot validation can be reproduced without
  rebuilding gem5; `scripts/run_first_pass.py` regenerates them.
