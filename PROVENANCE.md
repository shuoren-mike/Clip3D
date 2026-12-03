# Provenance

What in this repository is ours, what is third-party, and where every third-party piece comes from.

## Third-party components (pinned by commit, carried as submodules or vendored copies, changed only through `third_party/patches/`)

| component | source | pinned version | our changes |
|---|---|---|---|
| Cool-3D | https://github.com/iCAS-SJTU/Cool-3D | `07d8ab339231` | the Python plumbing (`utils/`) is vendored under `third_party/cool3d/` with its MIT notice; our hooks are `third_party/patches/cool3d/run-helper-hooks.patch` |
| gem5 | https://github.com/gem5/gem5 | `461af5157552` (v23.0.1.0 + 11; submodule `third_party/gem5`) | `third_party/patches/gem5/dram-timing.patch` |
| McPAT | HP Labs McPAT as shipped inside Cool-3D `07d8ab339231` | vendored under `third_party/mcpat/` | `third_party/patches/mcpat/leakage-breakdown.patch` |
| CACTI | https://github.com/HewlettPackard/cacti | `1ffd8dfb1030` (CACTI 7.0; submodule `third_party/cacti`) | none; driven by `clip3d/lifting/cacti_lut.py` |
| HotSpot | https://github.com/uvahotspot/HotSpot | `f18831e48cef` (v7.0 + 2; submodule `third_party/HotSpot`) | none; driven by `clip3d/thermal/hotspot.py` with the stack and cooling files in `configs/` |
| SPLASH-2 | https://github.com/liuyix/splash2_benchmark | `8c61fb7b8963` (submodule `third_party/splash2_benchmark`) | `third_party/patches/splash2/clip3d.patch` |
| Ubuntu 22.04 userland | `ubuntu:22.04` | as pinned in `docker/Dockerfile` | none |

Not included: result files (ours or of the baseline floorplanners compared in the paper),
pre-built simulator binaries, pre-built image tarballs, raw simulator logs. The repository
runs the CLIP-3D flow from inputs; it does not ship results.

Files under `third_party/` keep the copyright and licence notices of their upstream
sources.  `third_party/cool3d/examples/example_0/se.py` derives from a gem5 configuration
script and carries its notice; `third_party/cool3d/utils/gem52mcpat_parser.py` names the
parsers it was revised from.

## Our code and data (in full)

| directory | content |
|---|---|
| `clip3d/lifting/` | architecture-to-physical lifting: per-unit block mapping from gem5 activity and McPAT power, the block area model, the CACTI geometry table, the cache-latency and wire-delay model |
| `clip3d/floorplan/` | the analytical thermal-aware floorplanner: half-area two-tier outline, Fiduccia-Mattheyses tier assignment, computed start, four-round L-BFGS-B solve with the closed-form clock inside the objective, legalisation, whitespace redistribution |
| `clip3d/thermal/` | the HotSpot driver, the proximity thermal proxy used inside the solver, and the closed-form sustainable clock |
| `clip3d/sim/` | thin adapters that launch gem5 and McPAT through the Cool-3D plumbing and parse their outputs |
| `clip3d/flow/` | the per-cell driver (first pass, lifting, floorplan, HotSpot, clock, wire round trip, second pass) and the sweep over the architecture grid |
| `configs/` | the two-tier stack, material and cooling files, the architecture grid, the workload definitions |
| `data/` | the CACTI geometry table and the first-pass gem5 and McPAT results of the 120 evaluated cells |
| `workloads/custom/` | the MATMUL, STENCIL, and STREAM programs and their build recipe |
| `scripts/`, `docker/`, `docs/`, `tests/` | entry points, container recipe, method notes, simulator-free tests |
