"""CACTI geometry and access-time table for every cache size on the grid."""
from __future__ import annotations
import json
import math
import re
import subprocess
from pathlib import Path

from ..paths import CACTI_LUT, CACTI_ROOT, WORK
from ..floorplan.geometry import snap

SIZES = {"8kB": 8192, "16kB": 16384, "32kB": 32768, "64kB": 65536,
         "128kB": 131072, "256kB": 262144, "512kB": 524288,
         "1MB": 1048576, "2MB": 2097152, "4MB": 4194304}
L1D_SIZES = ["16kB", "32kB", "64kB", "128kB"]
L2_SIZES = ["128kB", "256kB", "512kB", "1MB", "2MB"]
CLOCK_GHZ = 2.0

_PATTERNS = {
    "access_time_ns": r"Access time \(ns\):\s*([\d.]+)",
    "cycle_time_ns": r"Cycle time \(ns\):\s*([\d.]+)",
    "dynamic_read_energy_nJ": r"Total dynamic read energy per access \(nJ\):\s*([\d.]+)",
    "leakage_mW": r"Total leakage power of a bank \(mW\):\s*([\d.]+)",
    "height_mm": r"Cache height x width \(mm\):\s*([\d.]+) x [\d.]+",
    "width_mm": r"Cache height x width \(mm\):\s*[\d.]+ x ([\d.]+)",
    "ndwl": r"Best Ndwl :\s*(\d+)",
    "ndbl": r"Best Ndbl :\s*(\d+)",
    "nspd": r"Best Nspd :\s*([\d.]+)",
    "ndcm": r"Best Ndcm :\s*(\d+)",
    "data_area_mm2": r"Data array: Area \(mm2\):\s*([\d.]+)",
}

_LUT = None


def load(path: Path = CACTI_LUT) -> dict:
    global _LUT
    if _LUT is None:
        _LUT = json.loads(Path(path).read_text())
    return _LUT


def lut_row(size: str, assoc8: bool) -> dict:
    lut = load()
    return lut[f"a8_{size}"] if assoc8 else lut[size]


def cache_mm2(size: str, assoc8: bool = False) -> float:
    return lut_row(size, assoc8)["area_mm2"]


def cache_shape_m(size: str, assoc8: bool = False):
    """(width, height) in metres, snapped to the 1 um grid."""
    r = lut_row(size, assoc8)
    return snap(r["width_mm"] * 1e-3), snap(r["height_mm"] * 1e-3)


def gem5_cycles(level: str, size: str) -> int:
    return load()[f"{level}_{size}"]["gem5_cycles"]


def _run_one(scratch: Path, tag: str, size_bytes: int, assoc: int | None) -> dict:
    cfg = scratch / f"{tag}.cfg"
    txt = (CACTI_ROOT / "cache.cfg").read_text()
    txt = re.sub(r"^-technology.*$", "-technology (u) 0.045", txt, flags=re.M)
    txt = re.sub(r"^-size \(bytes\) \d+$", f"-size (bytes) {size_bytes}", txt, flags=re.M)
    if assoc is not None:
        txt = re.sub(r"^-associativity \d+$", f"-associativity {assoc}", txt, flags=re.M)
    cfg.write_text(txt)
    r = subprocess.run(["./cacti", "-infile", str(cfg)], cwd=CACTI_ROOT,
                       capture_output=True, text=True, timeout=300)
    (scratch / f"{tag}.out").write_text(r.stdout + "\n--- stderr ---\n" + r.stderr)
    if r.returncode != 0:
        raise RuntimeError(f"cacti failed for {tag} (rc={r.returncode})")
    rec = {"size_bytes": size_bytes, "tech_nm": 45, "clock_ghz": CLOCK_GHZ}
    for field, pat in _PATTERNS.items():
        m = re.search(pat, r.stdout)
        if m is None:
            rec[field] = None
        elif field in ("ndwl", "ndbl", "ndcm"):
            rec[field] = int(m.group(1))
        else:
            rec[field] = float(m.group(1))
    rec["area_mm2"] = rec["height_mm"] * rec["width_mm"]
    rec["gem5_cycles"] = max(1, math.ceil(rec["access_time_ns"] * CLOCK_GHZ))
    return rec


def generate(out: Path = CACTI_LUT) -> dict:
    """Run CACTI for every cache size and write the table."""
    scratch = WORK / "cacti_runs"
    scratch.mkdir(parents=True, exist_ok=True)
    lut = {"_meta": {"recipe": "cache.cfg of the pinned CACTI checkout; only -technology=0.045um, "
                               "-size and (for a8_*) -associativity=8 overridden",
                     "gem5_cycles": f"ceil(access_ns * {CLOCK_GHZ} GHz), min 1"}}
    for tag, nbytes in SIZES.items():
        lut[tag] = _run_one(scratch, tag, nbytes, None)
        print(f"[cacti] {tag:>6}: {lut[tag]['area_mm2']:.4f} mm2, {lut[tag]['gem5_cycles']} cycles")
    for s in L2_SIZES:
        rec = _run_one(scratch, f"a8_{s}", SIZES[s], 8)
        rec["associativity"] = 8
        lut[f"a8_{s}"] = rec
        print(f"[cacti] a8_{s:>5}: {rec['area_mm2']:.4f} mm2, {rec['gem5_cycles']} cycles")
    for s in L1D_SIZES:
        lut[f"L1D_{s}"] = lut[s]
    for s in L2_SIZES:
        lut[f"L2_{s}"] = lut[f"a8_{s}"]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(lut, indent=1))
    return lut
