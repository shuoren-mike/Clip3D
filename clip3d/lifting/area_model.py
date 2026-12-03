"""Block area model: from an architectural configuration to physical blocks and the die outline."""
from __future__ import annotations
from pathlib import Path
from typing import Dict, List, Tuple

from .cacti_lut import cache_mm2, lut_row
from ..floorplan.geometry import snap

N_CORES = 4
UTILIZATION = 0.70
CORE_ANCHOR_MM2 = 27.75
A_MIN_MM2 = 0.2
CORE_UNITS = ["IC", "BTB", "BP", "IB", "ID", "REN", "DC", "LQ", "SQ", "MMU", "IRF",
              "FPRF", "IW", "FPIW", "ROB", "IALU", "FPU", "CALU", "RBB", "Other"]

CLUSTERS: Dict[str, Tuple[List[str], float]] = {
    "FRONTEND": (["BTB", "BP", "IB", "ID"], 0.3302),
    "OOO": (["REN", "ROB", "IW", "FPIW", "RBB", "Other"], 0.1608),
    "EXU": (["IALU", "CALU", "FPU", "IRF", "FPRF"], 0.2193),
    "LSU": (["LQ", "SQ"], 0.1939),
    "MMU": (["MMU"], 0.0957),
}


def logic_budget_mm2() -> float:
    return CORE_ANCHOR_MM2 - 2 * cache_mm2("32kB")


def half_die_m() -> float:
    """Die side of the half-area two-tier stack, metres."""
    core = logic_budget_mm2() + cache_mm2("32kB") + cache_mm2("128kB")
    total = N_CORES * core + cache_mm2("2MB", assoc8=True)
    return snap(((total / 2 / UTILIZATION) * 1e-6) ** 0.5)


def read_mcpat_areas(area_path: Path) -> Dict[str, float]:
    """McPAT area file -> {unit: mm2} for core 0."""
    lines = [l for l in Path(area_path).read_text().splitlines() if l.strip()]
    names, vals = lines[0].split(), [float(x) for x in lines[1].split()]
    return {n[3:]: round(v / 1e6, 6) for n, v in zip(names, vals) if n.startswith("C0_")}


def window_split(cluster: str, members: List[str], budget_mm2: float,
                 raw: Dict[str, float]) -> Dict[str, Tuple[List[str], float]]:
    """Split a cluster budget over its members and merge groups below the minimum block area."""
    w = {m: max(raw.get(m, 0.0), 1e-6) for m in members}
    tot = sum(w.values())
    groups = [([m], budget_mm2 * w[m] / tot) for m in members]
    groups.sort(key=lambda g: g[1])
    while len(groups) > 1 and groups[0][1] < A_MIN_MM2:
        (m0, a0), (m1, a1) = groups[0], groups[1]
        groups = groups[2:] + [(m0 + m1, a0 + a1)]
        groups.sort(key=lambda g: g[1])
    out = {}
    for ms, a in groups:
        big = max(ms, key=lambda m: w[m])
        name = big if len(ms) == 1 else big + "x"
        out[f"{cluster}_{name}"] = (ms, a)
    return out


def unit_blocks(raw_mm2: Dict[str, float], l1d: str):
    """Per-core block list: (names, areas_m2, unit -> block map)."""
    logic = logic_budget_mm2()
    names, areas = ["IC", "DC"], [cache_mm2("32kB") * 1e-6, cache_mm2(l1d) * 1e-6]
    unit2blk = {"IC": "IC", "DC": "DC"}
    for cname, (members, share) in CLUSTERS.items():
        for gname, (ms, a_mm2) in window_split(cname, members, logic * share, raw_mm2).items():
            names.append(gname)
            areas.append(a_mm2 * 1e-6)
            for m in ms:
                unit2blk[m] = gname
    return names, areas, unit2blk


def core_slots(core_tier: Dict[int, int], die_m: float):
    """Per-core slot bounds (mm) inside its tier."""
    slot_bounds, slot_center = {}, {}
    for t in (0, 1):
        cores_t = [ci for ci in range(N_CORES) if core_tier[ci] == t]
        if len(cores_t) > 2:
            raise ValueError(f"tier {t} holds {len(cores_t)} cores; infeasible on the half-area die")
        for q, ci in enumerate(cores_t):
            if len(cores_t) == 1:
                b = (0.0, 0.0, die_m * 1e3, die_m * 1e3)
            else:
                hw = die_m / 2
                b = (q * hw * 1e3, 0.0, (q + 1) * hw * 1e3, die_m * 1e3)
            slot_bounds[ci] = b
            slot_center[ci] = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    return slot_bounds, slot_center


def bank_geometry(l2: str):
    """L2 bank grid: (n_rows, n_cols, bank_w_m, bank_h_m)."""
    r8 = lut_row(l2, assoc8=True)
    nr, nc = r8["ndbl"], r8["ndwl"]
    return nr, nc, snap(r8["width_mm"] * 1e-3 / nc), snap(r8["height_mm"] * 1e-3 / nr)


def l2_macro_mm2(l2: str) -> float:
    r8 = lut_row(l2, assoc8=True)
    return r8["width_mm"] * r8["height_mm"]
