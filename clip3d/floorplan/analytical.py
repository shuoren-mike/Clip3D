"""Analytical thermal-aware floorplanner: an L-BFGS-B solve over block coordinates with the closed-form sustainable clock in the objective."""
from __future__ import annotations
import math
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp

from ..thermal.closed_form import (F_NOM_GHZ, T_AMB_C, f_sus_exact,
                                   softplus, sustainable_clock_smooth)

L_C_MM = 7.0
W_CROSS = 1.0
ALPHA_K_PER_W = 1.5
BETA_K_PER_W = 0.4
BETA_MAX = 4.0
R_CONV_STRESSED = 5.0

WIRE_PS_PER_MM = 200.0
WIRE_CYC_PER_MM = WIRE_PS_PER_MM * 1e-3 * F_NOM_GHZ
BETA_WIRE = 4.0
OVERLAP_BETA = 100.0
TSV_MM = 0.05

RAMP = (0.5, 2.0, 8.0, 32.0)
LBFGS_OPTIONS = {"maxiter": 250, "ftol": 1e-9}
FD_STEP_MM = 1e-6


def fd_grad(f, x, h=FD_STEP_MM):
    """Forward-difference gradient."""
    f0 = f(x)
    g = np.empty_like(x)
    for i in range(x.size):
        xp = x.copy()
        xp[i] += h
        g[i] = (f(xp) - f0) / h
    return g


@dataclass
class Block:
    name: str
    w_mm: float
    h_mm: float
    tier: int
    power_w: float
    bounds_mm: Tuple[float, float, float, float]
    x_mm: float = 0.0
    y_mm: float = 0.0


class AnalyticalFloorplanner:
    """L-BFGS-B floorplanner over all movable block coordinates."""

    def __init__(self, blocks: List[Block], die_mm: float,
                 core_tile_centers_mm: Sequence[Tuple[float, float]],
                 gamma: float, ipc_proxy: float,
                 lambda_wire: float = 0.026,
                 r_conv: float = R_CONV_STRESSED,
                 t_amb: float = T_AMB_C):
        self.blocks = blocks
        self.n = len(blocks)
        self.die = die_mm
        self.tiles = np.array(core_tile_centers_mm)
        self.gamma = gamma
        self.ipc = ipc_proxy
        self.lam_wire = lambda_wire
        self.r_conv = r_conv
        self.t_amb = t_amb
        self.W = np.array([b.w_mm for b in blocks])
        self.H = np.array([b.h_mm for b in blocks])
        self.P = np.array([b.power_w for b in blocks])
        self.tier = np.array([b.tier for b in blocks])
        self.is_bank = np.array([b.name.startswith("L2_B") for b in blocks])
        self.bank_area = (self.W * self.H)[self.is_bank]
        same = self.tier[:, None] == self.tier[None, :]
        self.Wz = np.where(same, 1.0, W_CROSS)
        self.p_bot = float(self.P[self.tier == 0].sum())
        self.t_base = self.t_amb + self.r_conv * float(self.P.sum()) \
            + BETA_K_PER_W * self.p_bot
        iu, ju = np.triu_indices(self.n, k=1)
        keep = self.tier[iu] == self.tier[ju]
        self.ov_i, self.ov_j = iu[keep], ju[keep]
        self.lb = np.empty(2 * self.n)
        self.ub = np.empty(2 * self.n)
        for k, b in enumerate(blocks):
            x0, y0, x1, y1 = b.bounds_mm
            self.lb[2 * k], self.ub[2 * k] = x0, x1 - b.w_mm
            self.lb[2 * k + 1], self.ub[2 * k + 1] = y0, y1 - b.h_mm

    def _centers(self, theta: np.ndarray):
        return theta[0::2] + self.W / 2, theta[1::2] + self.H / 2

    def t_proxy(self, theta: np.ndarray) -> float:
        cx, cy = self._centers(theta)
        d2 = (cx[:, None] - cx[None, :]) ** 2 + (cy[:, None] - cy[None, :]) ** 2
        K = 1.0 / np.sqrt(1.0 + d2 / (L_C_MM ** 2))
        local = (K * self.Wz) @ self.P
        hot = float(logsumexp(BETA_MAX * local) / BETA_MAX)
        return self.t_base + ALPHA_K_PER_W * hot

    def wire_cycles(self, theta: np.ndarray) -> float:
        """Smooth round-trip interconnect cycles to the worst core."""
        cx, cy = self._centers(theta)
        bw = self.bank_area / self.bank_area.sum()
        bx = float(cx[self.is_bank] @ bw)
        by = float(cy[self.is_bank] @ bw)
        eps2 = 1e-6
        d = np.sqrt((self.tiles[:, 0] - bx) ** 2 + eps2) + \
            np.sqrt((self.tiles[:, 1] - by) ** 2 + eps2)
        d_worst = float(logsumexp(BETA_WIRE * d) / BETA_WIRE)
        return 2.0 * (1.0 + WIRE_CYC_PER_MM * d_worst)

    def overlap(self, theta: np.ndarray) -> float:
        x = theta[0::2]
        y = theta[1::2]
        i, j = self.ov_i, self.ov_j
        ox = np.minimum(x[i] + self.W[i], x[j] + self.W[j]) - np.maximum(x[i], x[j])
        oy = np.minimum(y[i] + self.H[i], y[j] + self.H[j]) - np.maximum(y[i], y[j])
        return float(np.sum(softplus(ox, OVERLAP_BETA) * softplus(oy, OVERLAP_BETA)))

    def loss(self, theta: np.ndarray, lam_ov: float) -> float:
        """Negative predicted throughput plus the wire and overlap penalties."""
        t = self.t_proxy(theta)
        score = self.ipc * sustainable_clock_smooth(t, self.gamma)
        wire_pen = self.lam_wire * self.ipc * F_NOM_GHZ * self.wire_cycles(theta)
        return -score + wire_pen + lam_ov * self.overlap(theta)

    def _start_shelf(self) -> np.ndarray:
        """Rows in name order inside each slot."""
        theta = np.zeros(2 * self.n)
        groups: Dict[Tuple, List[int]] = {}
        for k, b in enumerate(self.blocks):
            groups.setdefault(b.bounds_mm, []).append(k)
        for (x0, y0, x1, y1), idx in groups.items():
            idx = sorted(idx, key=lambda k: self.blocks[k].name)
            cx, cy, row_h = x0, y0, 0.0
            for k in idx:
                if cx + self.W[k] > x1 + 1e-9:
                    cx, cy = x0, cy + row_h
                    row_h = 0.0
                theta[2 * k] = cx
                theta[2 * k + 1] = min(cy, y1 - self.H[k])
                cx += self.W[k]
                row_h = max(row_h, self.H[k])
        return theta

    def _start_spread(self) -> np.ndarray:
        """Power-descending blocks spread over each slot."""
        theta = np.zeros(2 * self.n)
        groups: Dict[Tuple, List[int]] = {}
        for k, b in enumerate(self.blocks):
            groups.setdefault(b.bounds_mm, []).append(k)
        for (x0, y0, x1, y1), idx in groups.items():
            m = len(idx)
            g = max(1, math.ceil(math.sqrt(m)))
            xs = np.linspace(x0, x1, g + 1)[:-1]
            ys = np.linspace(y0, y1, g + 1)[:-1]
            cells = [(xi, yi) for yi in ys for xi in xs]
            ctr = ((x0 + x1) / 2, (y0 + y1) / 2)
            cells.sort(key=lambda c: -abs(c[0] - ctr[0]) - abs(c[1] - ctr[1]))
            idx = sorted(idx, key=lambda k: -self.P[k])
            for k, (xi, yi) in zip(idx, cells):
                theta[2 * k] = min(xi, x1 - self.W[k])
                theta[2 * k + 1] = min(yi, y1 - self.H[k])
        return theta

    def solve_from(self, theta: np.ndarray) -> np.ndarray:
        """Four L-BFGS-B rounds with the overlap weight ramped."""
        bounds = list(zip(self.lb - 1e-6, self.ub + 1e-6))
        for lam_ov in RAMP:
            theta = np.clip(theta, self.lb, self.ub)
            theta = minimize(
                self.loss, theta, args=(lam_ov,),
                jac=lambda th, lam: fd_grad(lambda t: self.loss(t, lam), th),
                method="L-BFGS-B", bounds=bounds, options=LBFGS_OPTIONS).x
        return theta

    def describe(self, theta: np.ndarray) -> Dict:
        return {"t_proxy_c": round(self.t_proxy(theta), 2),
                "f_sus_proxy": round(f_sus_exact(self.t_proxy(theta), self.gamma), 4),
                "wire_cycles_cont": round(self.wire_cycles(theta), 3),
                "overlap_mm2": round(self.overlap(theta), 5),
                "phys": round(float(self.loss(theta, 0.0)), 5)}

    def legalize(self, theta: np.ndarray, max_pass: int = 4000) -> Tuple[np.ndarray, Dict]:
        """Pairwise push-apart inside each block's bounds, then a 1 um snap."""
        x = theta[0::2].copy()
        y = theta[1::2].copy()
        W, H = self.W, self.H
        pairs = list(zip(self.ov_i, self.ov_j))
        n_pass = 0
        for n_pass in range(max_pass):
            moved = False
            for i, j in pairs:
                ox = min(x[i] + W[i], x[j] + W[j]) - max(x[i], x[j])
                oy = min(y[i] + H[i], y[j] + H[j]) - max(y[i], y[j])
                if ox <= 1e-7 or oy <= 1e-7:
                    continue
                moved = True
                if ox <= oy:
                    s = ox / 2 + 5e-7
                    if x[i] + W[i] / 2 <= x[j] + W[j] / 2:
                        x[i] -= s
                        x[j] += s
                    else:
                        x[i] += s
                        x[j] -= s
                else:
                    s = oy / 2 + 5e-7
                    if y[i] + H[i] / 2 <= y[j] + H[j] / 2:
                        y[i] -= s
                        y[j] += s
                    else:
                        y[i] += s
                        y[j] -= s
                for k in (i, j):
                    x[k] = min(max(x[k], self.lb[2 * k]), self.ub[2 * k])
                    y[k] = min(max(y[k], self.lb[2 * k + 1]), self.ub[2 * k + 1])
            if not moved:
                break
        out = np.empty_like(theta)
        out[0::2] = x
        out[1::2] = y
        out = np.round(out, 3)
        out = np.clip(out, self.lb, self.ub)
        resid = 0.0
        for i, j in pairs:
            ox = min(out[2 * i] + W[i], out[2 * j] + W[j]) - max(out[2 * i], out[2 * j])
            oy = min(out[2 * i + 1] + H[i], out[2 * j + 1] + H[j]) - \
                max(out[2 * i + 1], out[2 * j + 1])
            if ox > 1e-6 and oy > 1e-6:
                resid += ox * oy
        return out, {"passes": n_pass + 1, "residual_overlap_mm2": round(float(resid), 6)}

    def apply(self, theta: np.ndarray) -> None:
        for k, b in enumerate(self.blocks):
            b.x_mm = float(theta[2 * k])
            b.y_mm = float(theta[2 * k + 1])
