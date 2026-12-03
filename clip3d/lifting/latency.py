"""From a committed layout to the cache latencies of the second gem5 pass."""
from __future__ import annotations
import math
from pathlib import Path
from typing import Dict

from ..floorplan.analytical import WIRE_PS_PER_MM
from .area_model import N_CORES
from .cacti_lut import gem5_cycles

TSV_CYCLES = 1
F_NOM_GHZ = 2.0


def wire_cycles_repeated(dist_mm: float, f_clk_ghz: float = F_NOM_GHZ) -> int:
    return math.ceil(dist_mm * WIRE_PS_PER_MM * 1e-3 * f_clk_ghz)


def read_flp(p: Path):
    out = []
    for ln in Path(p).read_text().splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        n, w, h, x, y = ln.split()
        out.append((n, float(w), float(h), float(x), float(y)))
    return out


def core_bank_distances(case_dir: Path):
    """(avg_mm, max_mm) of the Manhattan distances between each core centroid and the L2 centroid."""
    blocks = []
    for fn in ("top_die.flp", "bot_die.flp"):
        blocks += read_flp(Path(case_dir) / "floorplans" / fn)

    def cent(pred):
        sel = [b for b in blocks if pred(b[0])]
        a = sum(b[1] * b[2] for b in sel)
        return (sum(b[1] * b[2] * (b[3] + b[1] / 2) for b in sel) / a,
                sum(b[1] * b[2] * (b[4] + b[2] / 2) for b in sel) / a)

    bx, by = cent(lambda n: n.startswith("L2_B"))
    dists = []
    for ci in range(N_CORES):
        cx, cy = cent(lambda n, ci=ci: n.startswith(f"C{ci}_"))
        dists.append((abs(cx - bx) + abs(cy - by)) * 1e3)
    return sum(dists) / len(dists), max(dists)


def cache_latency_roundtrip(l1d: str, l2: str, interconnect_ow_cycles: int) -> Dict:
    """gem5 cache latency parameters for a one-way interconnect delay in cycles."""
    l1_base = gem5_cycles("L1D", l1d)
    l2_base = gem5_cycles("L2", l2)
    l2_tag = l2_base + 2 * interconnect_ow_cycles
    return {"l1d_tag": l1_base, "l1d_data": l1_base, "l1d_response": l1_base,
            "l2_tag": l2_tag, "l2_data": l2_base, "l2_response": l2_base,
            "_meta": {"l1d_size": l1d, "l2_size": l2,
                      "l1d_cacti_base_cycles": l1_base, "l2_cacti_base_cycles": l2_base,
                      "interconnect_ow_cycles": interconnect_ow_cycles,
                      "l2_total_cycles": l2_tag}}
