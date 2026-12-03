"""Fiduccia-Mattheyses tier assignment of the four cores and four L2 bank groups."""
from __future__ import annotations
import math
from typing import Dict, List, Tuple

import numpy as np
from scipy.optimize import minimize

from .analytical import (AnalyticalFloorplanner, Block, R_CONV_STRESSED,
                         TSV_MM, fd_grad)

N_CORES = 4
N_L2_MACROS = 4
M = N_CORES + N_L2_MACROS
Z_SEED = [1, 1, 0, 0, 0, 0, 0, 0]
AREA_CAP = 0.92
QUICK_RAMP = (0.5, 8.0, 32.0)
QUICK_OPTIONS = {"maxiter": 80, "ftol": 1e-8}

R_PER_MM = 50.0
C_PER_MM = 200e-15
F_NOM_GHZ = 2.0


def bakoglu_cycles(length_mm: float) -> float:
    tau = 0.69 * (R_PER_MM * length_mm) * (C_PER_MM * length_mm)
    return tau * 1e9 * F_NOM_GHZ


class MacroFloorplanner(AnalyticalFloorplanner):
    """Macro-level placer used to score a tier assignment."""

    def __init__(self, blocks, die_mm, gamma, ipc_proxy, r_conv=R_CONV_STRESSED):
        dummy_tiles = [(die_mm / 2, die_mm / 2)] * N_CORES
        super().__init__(blocks, die_mm, dummy_tiles, gamma, ipc_proxy, r_conv=r_conv)
        self.is_core = np.array([b.name.startswith("C") for b in blocks])
        bank_tier = self.tier[self.is_bank]
        bw = self.bank_area / self.bank_area.sum()
        core_tier = self.tier[self.is_core]
        self.cross_frac = np.array([float(bw[bank_tier != t].sum()) for t in core_tier])

    def wire_cycles(self, theta: np.ndarray) -> float:
        cx, cy = self._centers(theta)
        bw = self.bank_area / self.bank_area.sum()
        bx = float(cx[self.is_bank] @ bw)
        by = float(cy[self.is_bank] @ bw)
        eps2 = 1e-6
        d = np.sqrt((cx[self.is_core] - bx) ** 2 + eps2) + \
            np.sqrt((cy[self.is_core] - by) ** 2 + eps2) + TSV_MM * self.cross_frac
        return bakoglu_cycles(float(d.mean()))


class MacroCase:
    """The eight macros of one cell with die, gamma and first-pass IPC."""

    def __init__(self, macros: List[Tuple[str, float, float, float]], die_mm: float,
                 gamma: float, ipc: float, r_conv: float = R_CONV_STRESSED):
        self.macros = macros
        self.r_conv = r_conv
        self.die_mm = die_mm
        self.gamma = gamma
        self.ipc = ipc

    def placer(self, z) -> MacroFloorplanner:
        blocks = [Block(name=nm, w_mm=w, h_mm=h, tier=int(zi), power_w=p,
                        bounds_mm=(0.0, 0.0, self.die_mm, self.die_mm))
                  for (nm, w, h, p), zi in zip(self.macros, z)]
        return MacroFloorplanner(blocks, self.die_mm, self.gamma, self.ipc, self.r_conv)

    def feasible(self, z) -> bool:
        for t in (0, 1):
            a = sum(w * h for (nm, w, h, p), zi in zip(self.macros, z) if zi == t)
            if a > AREA_CAP * self.die_mm ** 2:
                return False
        return True

    def quick_loss(self, z) -> float:
        """Objective of a tier assignment after a short solve."""
        pl = self.placer(z)
        theta = np.clip(pl._start_spread(), pl.lb, pl.ub)
        bounds = list(zip(pl.lb - 1e-6, pl.ub + 1e-6))
        for lam_ov in QUICK_RAMP:
            theta = np.clip(theta, pl.lb, pl.ub)
            theta = minimize(
                pl.loss, theta, args=(lam_ov,),
                jac=lambda th, lam: fd_grad(lambda t: pl.loss(t, lam), th),
                method="L-BFGS-B", bounds=bounds, options=QUICK_OPTIONS).x
        theta, _ = pl.legalize(theta)
        return float(pl.loss(theta, 0.0))


def macro_case(core_area_mm2: float, core_powers_w: List[float],
               l2_area_mm2: float, l2_power_w: float,
               die_mm: float, gamma: float, ipc: float,
               r_conv: float = R_CONV_STRESSED) -> MacroCase:
    """Build the eight-macro case: four core tiles and four L2 bank groups."""
    s = math.sqrt(core_area_mm2)
    macros = [(f"C{ci}", s, s, core_powers_w[ci]) for ci in range(N_CORES)]
    sb = math.sqrt(l2_area_mm2 / N_L2_MACROS)
    macros += [(f"L2_B{k}", sb, sb, l2_power_w / N_L2_MACROS) for k in range(N_L2_MACROS)]
    return MacroCase(macros, die_mm, gamma, ipc, r_conv)


def run_fm(case: MacroCase, z0=None) -> Tuple[List[int], Dict]:
    """FM passes over the tier assignment; returns (assignment, record)."""
    z0 = list(Z_SEED if z0 is None else z0)
    assert case.feasible(z0), "seed assignment infeasible on this die"
    cache: Dict[tuple, float] = {}
    n_quick = [0]

    def q(z):
        key = tuple(z)
        if key not in cache:
            cache[key] = case.quick_loss(list(key))
            n_quick[0] += 1
        return cache[key]

    z = list(z0)
    trajectory = []
    n_pass = 0
    while True:
        n_pass += 1
        locked = [False] * M
        seq = [(list(z), q(z))]
        for _ in range(M):
            best = None
            for m in range(M):
                if locked[m]:
                    continue
                zt = list(seq[-1][0])
                zt[m] = 1 - zt[m]
                if not case.feasible(zt):
                    continue
                v = q(zt)
                if best is None or v < best[1]:
                    best = (m, v, zt)
            if best is None:
                break
            locked[best[0]] = True
            seq.append((best[2], best[1]))
        k_best = min(range(len(seq)), key=lambda k: seq[k][1])
        z_next, v_next = seq[k_best]
        trajectory.append({"pass": n_pass, "moves_kept": k_best, "quick_loss": round(v_next, 5)})
        if k_best == 0:
            break
        z = z_next
    return z, {"passes": n_pass, "quick_evals": n_quick[0], "trajectory": trajectory}
