#!/usr/bin/env python3
"""Run CLIP-3D on one cell (workload x architecture).

    python3 scripts/run_cell.py fft arch_001_L2128kB_L1D16kB
    python3 scripts/run_cell.py fft arch_001_L2128kB_L1D16kB --no-second-pass
    python3 scripts/run_cell.py fft arch_001_L2128kB_L1D16kB --tier 11001011

Writes <out>/<workload>/<arch>/row.json plus the layout and HotSpot files.
"""
import argparse
from pathlib import Path

import _common  # noqa: F401
from clip3d.flow.cell import run_cell
from clip3d.paths import WORK


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("workload")
    ap.add_argument("arch")
    ap.add_argument("--out", default=str(WORK / "runs"), help="output root (default $CLIP3D_WORK/runs)")
    ap.add_argument("--tier", default=None, help="skip the tier search and use this 8-bit assignment")
    ap.add_argument("--no-second-pass", action="store_true", help="stop after the closed-form clock")
    ap.add_argument("--cooling", default="stressed", help="configs/cooling/<name>.config")
    ap.add_argument("--first-pass", default=None, help="first-pass data root (default data/first_pass)")
    a = ap.parse_args()
    row = run_cell(a.workload, a.arch, Path(a.out) / a.workload / a.arch,
                   tier_assignment=[int(c) for c in a.tier] if a.tier else None,
                   second_pass=not a.no_second_pass, cooling=a.cooling,
                   first_pass_root=Path(a.first_pass) if a.first_pass else None)
    print({k: row[k] for k in ("tier_assignment", "t_max_c", "f_sus_ghz", "l2_total_cycles",
                                 "ipc1_x_fsus", "bips2", "wall_s") if k in row})


if __name__ == "__main__":
    main()
