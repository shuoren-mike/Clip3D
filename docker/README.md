# Docker: the whole toolchain in one image

`Dockerfile` builds gem5 (X86, v23.0.1 + 11), CACTI (7.0), HotSpot
(v7.0 + 2), McPAT (the Cool-3D copy), the SPLASH-2 kernels and the three
custom programs, all from the pinned sources in `../versions.lock`, applies
the patches in `../third_party/patches`, and installs the `clip3d` package.
It clones the pinned upstreams itself, so it works from a plain checkout even
when the submodule directories are empty.

```bash
cd docker
docker compose build                              # about an hour on 16 cores; JOBS=32 docker compose build to use more
docker compose run --rm clip3d                    # environment doctor
docker compose run --rm clip3d python3 scripts/run_cell.py fft arch_001_L2128kB_L1D16kB
docker compose run --rm clip3d python3 scripts/run_sweep.py --jobs 16
docker compose run --rm clip3d python3 scripts/summarize.py work/runs/summary.json
```

Runs land in `../work/` on the host (bind-mounted).  The `dev` service mounts
the package, scripts, configs and tests from the host for editing without a
rebuild: `docker compose run --rm dev`.

Plain Docker, from the repository root:

```bash
docker build -f docker/Dockerfile -t clip3d .
docker run --rm -it -v "$PWD/work:/clip3d/work" clip3d python3 scripts/run_cell.py fft arch_001_L2128kB_L1D16kB
```

Resource notes: the gem5 build needs about 12 GB of disk and 2 GB of RAM per
compile job; a cell of the flow needs one core and under 2 GB (HotSpot, the
L-BFGS-B solve, gem5 SE mode).  `--jobs` of `run_sweep.py` is the number of
cells in flight.
