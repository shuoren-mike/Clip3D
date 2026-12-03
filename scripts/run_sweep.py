#!/usr/bin/env python3
"""Run CLIP-3D over the architecture grid.

    python3 scripts/run_sweep.py --jobs 16                 # all 120 cells with shipped first-pass data
    python3 scripts/run_sweep.py --workloads fft,matmul --jobs 8
    python3 scripts/run_sweep.py --no-second-pass          # layouts, temperatures and clocks only

Cells with an existing row.json are skipped, so an interrupted sweep resumes.
"""
import argparse
from pathlib import Path

import _common  # noqa: F401
from clip3d.flow.sweep import run_sweep, select_cells
from clip3d.paths import WORK


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workloads", default="", help="comma list (default: all with first-pass data)")
    ap.add_argument("--archs", default="", help="comma list of architecture ids")
    ap.add_argument("--jobs", type=int, default=16)
    ap.add_argument("--out", default=str(WORK / "runs"))
    ap.add_argument("--no-second-pass", action="store_true")
    ap.add_argument("--cooling", default="stressed")
    ap.add_argument("--first-pass", default=None, help="first-pass data root (default data/first_pass)")
    a = ap.parse_args()
    cells = select_cells(a.workloads.split(",") if a.workloads else None,
                         a.archs.split(",") if a.archs else None,
                         Path(a.first_pass) if a.first_pass else None)
    run_sweep(cells, Path(a.out), jobs=a.jobs, second_pass=not a.no_second_pass, cooling=a.cooling,
              first_pass_root=Path(a.first_pass) if a.first_pass else None)


if __name__ == "__main__":
    main()
