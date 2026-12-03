#!/usr/bin/env python3
"""Environment doctor: tool binaries, vendored plumbing, data, Python deps."""
import importlib
import sys
from pathlib import Path

import _common  # noqa: F401
from clip3d import paths as P


def main():
    ok = True

    def report(label, good, hint=""):
        nonlocal ok
        ok &= bool(good)
        print(f"  [{'ok' if good else 'MISSING'}] {label}" + (f"  ({hint})" if not good and hint else ""))

    print("Python packages")
    for m in ("numpy", "scipy", "yaml"):
        try:
            importlib.import_module(m)
            report(m, True)
        except ImportError:
            report(m, False, "pip install -e .")
    print("Tool binaries (built by setup.sh or the Docker image)")
    report(f"HotSpot  {P.HOTSPOT_BIN}", P.HOTSPOT_BIN.exists(), "needed for every cell")
    report(f"McPAT    {P.MCPAT_BIN}", P.MCPAT_BIN.exists(), "needed for run_first_pass.py only")
    report(f"CACTI    {P.CACTI_BIN}", P.CACTI_BIN.exists(), "needed for build_cacti_lut.py only")
    report(f"gem5     {P.GEM5_BIN}", P.GEM5_BIN.exists(), "needed for the second pass and run_first_pass.py")
    print("Vendored Cool-3D plumbing")
    report(f"{P.COOL3D_ROOT / 'utils' / 'run_helper.py'}", (P.COOL3D_ROOT / "utils" / "run_helper.py").exists())
    report(f"{P.COOL3D_ROOT / 'examples' / 'example_0' / 'se.py'}",
           (P.COOL3D_ROOT / "examples" / "example_0" / "se.py").exists())
    print("Data")
    report(f"{P.CACTI_LUT}", P.CACTI_LUT.exists())
    n = sum(1 for wl in P.FIRST_PASS.iterdir() if wl.is_dir() for a in wl.iterdir()) if P.FIRST_PASS.exists() else 0
    report(f"first-pass cells under {P.FIRST_PASS}: {n}", n > 0)
    print("Workload binaries (setup.sh builds SPLASH-2; `make -C workloads/custom` builds the rest)")
    import yaml
    from clip3d.sim.gem5 import workload_binary
    for name in yaml.safe_load((P.CONFIGS / "workloads.yaml").read_text()):
        b = workload_binary(name)[0]
        report(f"{name:9} {b}", Path(b).exists(), "needed for the second pass")
    print("ALL OK" if ok else "some items missing; see hints above")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
