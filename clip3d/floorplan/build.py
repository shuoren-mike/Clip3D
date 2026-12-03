"""Assemble the block set of one cell and construct the floorplanner."""
from __future__ import annotations
import math
from typing import Dict, List

from ..lifting import area_model as AM
from ..lifting.cacti_lut import cache_shape_m
from ..lifting.first_pass import FirstPass
from .analytical import R_CONV_STRESSED, Block
from .computed_start import ComputedStartFloorplanner
from .geometry import snap
from .tier_assignment import N_L2_MACROS, MacroCase, macro_case

WIRE_SENSITIVITY_SCALE = 0.3
DIE_GRID_M = 4e-6


def die_side_m() -> float:
    die = AM.half_die_m()
    return round(die / DIE_GRID_M) * DIE_GRID_M


def block_set(fp: FirstPass, z8: List[int], die_m: float):
    """(blocks, tiles_mm, members, n_banks, slot_bounds) for one tier assignment."""
    core_tier = {ci: z8[ci] for ci in range(AM.N_CORES)}
    bank_group_tier = {k: z8[AM.N_CORES + k] for k in range(N_L2_MACROS)}
    names, areas, unit2blk = AM.unit_blocks(fp.raw_area_mm2, fp.l1d)
    p_unit = fp.p_unit
    members: Dict[str, List[str]] = {}
    for u, b in unit2blk.items():
        members.setdefault(b, []).append(u)
    slot_bounds, slot_center = AM.core_slots(core_tier, die_m)
    fixed = {"IC": cache_shape_m("32kB"), "DC": cache_shape_m(fp.l1d)}
    blocks, tiles_mm = [], []
    for ci in range(AM.N_CORES):
        tiles_mm.append(slot_center[ci])
        powers = {}
        for u, b in unit2blk.items():
            powers[b] = powers.get(b, 0.0) + p_unit.get(f"C{ci}_{u}", 0.0)
        for nm, a in zip(names, areas):
            if nm in fixed:
                w_m, h_m = fixed[nm]
            else:
                w_m = h_m = snap(math.sqrt(a))
            blocks.append(Block(name=f"C{ci}_{nm}", w_mm=w_m * 1e3, h_mm=h_m * 1e3,
                                tier=core_tier[ci], power_w=powers.get(nm, 0.0),
                                bounds_mm=slot_bounds[ci]))
    nr, nc, bw, bh = AM.bank_geometry(fp.l2)
    n_banks = nr * nc
    p_bank = p_unit["L2_shared"] / n_banks if "L2_shared" in p_unit else 0.0
    for k in range(n_banks):
        g = k * N_L2_MACROS // n_banks
        blocks.append(Block(name=f"L2_B{k}", w_mm=bw * 1e3, h_mm=bh * 1e3,
                            tier=bank_group_tier[g], power_w=p_bank,
                            bounds_mm=(0.0, 0.0, die_m * 1e3, die_m * 1e3)))
    return blocks, tiles_mm, members, n_banks, slot_bounds


def tier_utilization(blocks: List[Block], die_m: float) -> Dict[int, float]:
    util = {}
    for t in (0, 1):
        util[t] = sum(b.w_mm * b.h_mm for b in blocks if b.tier == t) / (die_m * 1e3) ** 2
    if max(util.values()) > 0.98:
        raise ValueError(f"tier utilisation {util} infeasible")
    return util


def wire_sensitivity(fp: FirstPass) -> float:
    return WIRE_SENSITIVITY_SCALE * fp.l2_density


def build_placer(fp: FirstPass, z8: List[int], cls=ComputedStartFloorplanner,
                 r_conv: float = R_CONV_STRESSED):
    """Construct the floorplanner of a cell; returns (placer, context)."""
    die = die_side_m()
    blocks, tiles_mm, members, n_banks, slot_bounds = block_set(fp, z8, die)
    util = tier_utilization(blocks, die)
    ipc1 = round(fp.sum_ipc, 4)
    s_wire = wire_sensitivity(fp)
    placer = cls(blocks, die * 1e3, tiles_mm, fp.gamma_leakage,
                 ipc_proxy=ipc1, lambda_wire=s_wire, r_conv=r_conv)
    ctx = {"die_m": die, "members": members, "n_banks": n_banks,
           "slot_bounds": slot_bounds, "util": util, "sum_ipc_r1": ipc1,
           "s_wire": s_wire, "gamma_leakage": fp.gamma_leakage, "gamma": fp.gamma}
    return placer, ctx


def build_macro_case(fp: FirstPass, r_conv: float = R_CONV_STRESSED) -> MacroCase:
    """The eight-macro case of a cell for the tier-assignment search."""
    names, areas, _ = AM.unit_blocks(fp.raw_area_mm2, fp.l1d)
    core_area_mm2 = sum(areas) * 1e6
    p_unit = fp.p_unit
    core_p = [sum(v for k, v in p_unit.items() if k.startswith(f"C{ci}_"))
              for ci in range(AM.N_CORES)]
    return macro_case(core_area_mm2, core_p, AM.l2_macro_mm2(fp.l2),
                      p_unit.get("L2_shared", 0.0), AM.half_die_m() * 1e3,
                      fp.gamma_leakage, round(fp.sum_ipc, 4), r_conv)
