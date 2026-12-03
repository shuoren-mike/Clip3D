#!/usr/bin/env python3
"""Tabulate the rows of a sweep: per cell and per workload.

    python3 scripts/summarize.py work/runs/summary.json
"""
import argparse
import json
import math
from collections import defaultdict

import _common  # noqa: F401


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("summary")
    ap.add_argument("--csv", default=None, help="also write a CSV of the per-cell rows")
    a = ap.parse_args()
    rows = [r for r in json.load(open(a.summary)) if r.get("status") != "failed"]
    cols = ["workload", "arch", "tier_assignment", "t_max_c", "f_sus_ghz", "l2_total_cycles",
            "sum_ipc_r1", "ipc1_x_fsus", "sum_ipc_r2", "bips2", "wall_s"]
    print("\t".join(cols))
    for r in sorted(rows, key=lambda r: (r["workload"], r["arch"])):
        print("\t".join(str(r.get(c, "")) for c in cols))
    if a.csv:
        with open(a.csv, "w") as f:
            f.write(",".join(cols) + "\n")
            for r in sorted(rows, key=lambda r: (r["workload"], r["arch"])):
                f.write(",".join(str(r.get(c, "")) for c in cols) + "\n")
    by = defaultdict(list)
    for r in rows:
        by[r["workload"]].append(r)
    print("\nper workload: cells, throttled cells (f_sus < 2 GHz), geomean delivered BIPS (second pass)")
    for wl, rs in sorted(by.items()):
        thr = sum(1 for r in rs if r["f_sus_ghz"] < 1.9999)
        b = [r["bips2"] for r in rs if "bips2" in r]
        gm = math.exp(sum(math.log(x) for x in b) / len(b)) if b else float("nan")
        print(f"  {wl:9} {len(rs):3d} {thr:3d} {gm:8.3f}")


if __name__ == "__main__":
    main()
