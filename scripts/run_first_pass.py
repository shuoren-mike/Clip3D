#!/usr/bin/env python3
"""Regenerate the first-pass data of cells: gem5 at nominal cache timing,
McPAT per-unit power and area, and the two-point power-frequency
calibration.  The shipped data/first_pass/ makes this optional.

    python3 scripts/run_first_pass.py fft arch_001_L2128kB_L1D16kB --out data/first_pass_new
    python3 scripts/run_first_pass.py --all --jobs 16 --out data/first_pass_new
"""
import argparse
import gzip
import json
import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import _common  # noqa: F401
from clip3d.lifting.first_pass import parse_arch
from clip3d.paths import CONFIGS, WORK
from clip3d.sim.gem5 import run_gem5
from clip3d.sim.mcpat import calibrate_gamma, core_power_trace
from clip3d.thermal.closed_form import F_NOM_GHZ


def one(args):
    wl, arch, out_root = args
    l2, l1d = parse_arch(arch)
    scratch = WORK / "first_pass" / wl / arch
    perf, clk = run_gem5(wl, l2, l1d, F_NOM_GHZ, scratch / "gem5")
    power = core_power_trace(perf, scratch / "power")
    gam = calibrate_gamma(power, scratch / "gamma")
    d = Path(out_root) / wl / arch
    d.mkdir(parents=True, exist_ok=True)
    with gzip.open(d / "stats.txt.gz", "wb", compresslevel=9) as g:
        g.write((perf / "stats.txt").read_bytes())
    for f in ("mcpat_out.ptrace", "mcpat_out.area", "mcpat_leakage.json"):
        shutil.copy(power / f, d / f)
    (d / "gamma_calibration.json").write_text(json.dumps(gam, indent=1))
    if clk != F_NOM_GHZ:
        (d / "gem5_clock.json").write_text(json.dumps({"used_ghz": clk}, indent=1))
    print(f"[first-pass] {wl} {arch} done (gamma_eff {gam['gamma_eff']})", flush=True)
    return wl, arch


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("workload", nargs="?")
    ap.add_argument("arch", nargs="?")
    ap.add_argument("--all", action="store_true", help="every cell of configs/architectures.yaml")
    ap.add_argument("--jobs", type=int, default=16)
    ap.add_argument("--out", default=str(WORK / "first_pass_out"))
    a = ap.parse_args()
    import yaml
    if a.all:
        grid = yaml.safe_load((CONFIGS / "architectures.yaml").read_text())
        cells = [(wl, arch) for wl, archs in grid["cells"].items() for arch in archs]
    else:
        cells = [(a.workload, a.arch)]
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        list(ex.map(one, [(wl, arch, a.out) for wl, arch in cells]))


if __name__ == "__main__":
    main()
