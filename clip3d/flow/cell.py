"""Per-cell driver: one architecture under one workload through the CLIP-3D stage sequence."""
from __future__ import annotations
import json
import time
from pathlib import Path
from typing import List, Optional

from ..floorplan import inflate as INF
from ..floorplan.build import build_macro_case, build_placer
from ..floorplan.computed_start import ComputedStartFloorplanner
from ..floorplan.geometry import PlacedBlock, snap
from ..floorplan.legalize import make_legal
from ..floorplan.tier_assignment import run_fm
from ..lifting import first_pass as FP
from ..lifting.first_pass import sum_ipc
from ..lifting.latency import (cache_latency_roundtrip, core_bank_distances,
                               wire_cycles_repeated)
from ..thermal.closed_form import sustainable_clock
from ..thermal.hotspot import COOLING_DEFAULT, cooling_r_conv, run_hotspot, write_case

PROTOCOL = "fm_tier_split + single_computed_start + one_hotspot + closed_form_clock + one_second_pass"


def run_cell(workload: str, arch: str, out_dir: Path, *,
             tier_assignment: Optional[List[int]] = None,
             second_pass: bool = True, cooling: str = COOLING_DEFAULT,
             first_pass_root: Optional[Path] = None, verbose: bool = True) -> dict:
    """Run one cell; writes <out_dir>/row.json and returns it (an existing row.json is returned as is)."""
    out_dir = Path(out_dir).resolve()
    row_p = out_dir / "row.json"
    if row_p.exists():
        return json.loads(row_p.read_text())
    t_start = time.time()
    fp = FP.load(workload, arch, first_pass_root) if first_pass_root else FP.load(workload, arch)
    r_conv = cooling_r_conv(cooling)

    if tier_assignment is None:
        t0 = time.time()
        z, fm_info = run_fm(build_macro_case(fp, r_conv))
        fm_info["wall_s"] = round(time.time() - t0, 1)
    else:
        z, fm_info = list(tier_assignment), {"given": True}
    ztag = "".join(map(str, z))

    t0 = time.time()
    placer, ctx = build_placer(fp, z, cls=ComputedStartFloorplanner, r_conv=r_conv)
    theta, opt_info = placer.solve()
    theta, leg_info = placer.legalize(theta)
    placer.apply(theta)
    leg_info = {**leg_info, **make_legal(placer, ctx["slot_bounds"], ctx["die_m"])}
    opt_info["wall_s"] = round(time.time() - t0, 1)

    die = ctx["die_m"]
    bot, top = [], []
    for b in placer.blocks:
        pb = PlacedBlock(b.name, snap(b.w_mm * 1e-3), snap(b.h_mm * 1e-3),
                         snap(b.x_mm * 1e-3), snap(b.y_mm * 1e-3))
        (bot if b.tier == 0 else top).append(pb)
    pw = {b.name: b.power_w for b in placer.blocks}
    bot, inf_b = INF.inflate(bot, die, pw)
    top, inf_t = INF.inflate(top, die, pw)
    case = out_dir / "layout"
    write_case(case, die, bot, top, fp.ptrace_header, fp.ptrace_rows, ctx["members"],
               ctx["n_banks"], cooling=cooling)

    tmax, _grid, hotspot_s = run_hotspot(case, f"{workload}_{arch}", cooling=cooling)
    f_sus = sustainable_clock(tmax, fp.gamma)

    avg_mm, max_mm = core_bank_distances(case)
    wire_cycles = wire_cycles_repeated(max_mm)
    d_ow = 1 + wire_cycles
    lat = cache_latency_roundtrip(fp.l1d, fp.l2, d_ow)
    ipc1 = ctx["sum_ipc_r1"]

    row = {
        "workload": workload, "arch": arch, "l2": fp.l2, "l1d": fp.l1d,
        "protocol": PROTOCOL, "cooling": cooling,
        "die_mm": round(die * 1e3, 3), "tier_assignment": ztag, "fm": fm_info,
        "tier_util": {str(t): round(u, 3) for t, u in ctx["util"].items()},
        "start": opt_info, "legalize": leg_info,
        "inflate": {"bot": inf_b, "top": inf_t},
        "gamma_leakage": fp.gamma_leakage, "gamma": fp.gamma,
        "s_wire": round(ctx["s_wire"], 5),
        "t_max_c": round(tmax, 2), "hotspot_s": hotspot_s,
        "f_sus_ghz": round(f_sus, 4),
        "wire": {"avg_dist_mm": round(avg_mm, 3), "max_dist_mm": round(max_mm, 3),
                 "wire_cycles": wire_cycles, "interconnect_ow_cycles": d_ow,
                 "model": "repeated_200ps_per_mm_worst_core_round_trip"},
        "l2_total_cycles": lat["_meta"]["l2_total_cycles"],
        "sum_ipc_r1": round(ipc1, 4), "ipc1_x_fsus": round(ipc1 * f_sus, 4),
    }

    if second_pass:
        from ..sim.gem5 import run_gem5
        perf, clk = run_gem5(workload, fp.l2, fp.l1d, f_sus, out_dir / "second_pass",
                             cache_latency={k: v for k, v in lat.items() if not k.startswith("_")})
        ipc2 = sum_ipc((perf / "stats.txt").read_text())
        row.update({"second_pass_clock_ghz": round(clk, 6),
                    "sum_ipc_r2": round(ipc2, 4), "bips2": round(ipc2 * f_sus, 4)})
    row["wall_s"] = round(time.time() - t_start, 1)
    out_dir.mkdir(parents=True, exist_ok=True)
    row_p.write_text(json.dumps(row, indent=1))
    if verbose:
        msg = (f"[cell] {workload:9}{arch:>28} z={ztag} T={row['t_max_c']}C "
               f"f={row['f_sus_ghz']} GHz wire={wire_cycles}cyc")
        if second_pass:
            msg += f" BIPS={row['bips2']}"
        print(msg + f" ({row['wall_s']}s)", flush=True)
    return row
