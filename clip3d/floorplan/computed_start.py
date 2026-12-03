"""The computed start of the analytical floorplanner."""
from __future__ import annotations
import math
from typing import Dict, Tuple

import numpy as np

from .analytical import AnalyticalFloorplanner

N_SCAN = 25
FLAT_EPS = 0.005


class ComputedStartFloorplanner(AnalyticalFloorplanner):
    start_name = "computed"

    def _band_geometry(self):
        die = self.die
        groups = {}
        for k, b in enumerate(self.blocks):
            groups.setdefault(b.bounds_mm, []).append(k)
        for (x0, y0, x1, y1), idx in groups.items():
            if all(self.is_bank[k] for k in idx) and (x1 - x0) > die * 0.9:
                idx = sorted(idx, key=lambda k: self.blocks[k].name)
                bh = float(max(self.H[k] for k in idx))
                bw = float(max(self.W[k] for k in idx))
                per_row = max(1, int(die * 0.9 // bw))
                n_rows = math.ceil(len(idx) / per_row)
                return idx, bh, per_row, n_rows
        raise RuntimeError("no full-die bank group found")

    def _seed(self, y_c: float) -> np.ndarray:
        """Shelf-packed cores and a centered band of L2 banks at height y_c."""
        theta = self._start_shelf()
        idx, bh, per_row, n_rows = self._band_geometry()
        die = self.die
        y_st = min(max(y_c - n_rows * bh / 2, 0.0), die - n_rows * bh)
        k0, row = 0, 0
        while k0 < len(idx):
            sel = idx[k0:k0 + per_row]
            wsum = sum(float(self.W[k]) for k in sel)
            cx = (die - wsum) / 2
            for k in sel:
                theta[2 * k] = cx
                theta[2 * k + 1] = y_st + row * bh
                cx += float(self.W[k])
            k0 += per_row
            row += 1
        return theta

    def _core_centroids(self, theta):
        cx = theta[0::2] + self.W / 2
        cy = theta[1::2] + self.H / 2
        cents = []
        for ci in range(4):
            sel = np.array([b.name.startswith(f"C{ci}_") for b in self.blocks])
            if not sel.any():
                continue
            a = (self.W * self.H)[sel]
            cents.append((float(cx[sel] @ a / a.sum()), float(cy[sel] @ a / a.sum())))
        return cents

    def compute_y(self) -> Tuple[float, Dict]:
        """Scan the band position on the objective; returns (y_c, diagnostics)."""
        _, bh, _, n_rows = self._band_geometry()
        half_band = n_rows * bh / 2
        ys = np.linspace(half_band, self.die - half_band, N_SCAN)
        rows = []
        for y in ys:
            th, _ = self.legalize(self._seed(float(y)))
            L = self.loss(th, 0.0)
            bx = float((th[0::2] + self.W / 2)[self.is_bank].mean())
            by = float((th[1::2] + self.H / 2)[self.is_bank].mean())
            d_near = min(abs(cx - bx) + abs(cy - by)
                         for cx, cy in self._core_centroids(th))
            rows.append({"y": float(y), "loss": float(L), "d_near": float(d_near)})
        losses = np.array([r["loss"] for r in rows])
        span = float(losses.max() - losses.min())
        flat = span < FLAT_EPS * abs(float(losses.min()))
        best = max(rows, key=lambda r: r["d_near"]) if flat \
            else min(rows, key=lambda r: r["loss"])
        return best["y"], {"flat_scan": flat, "loss_span": round(span, 4),
                           "y_c": round(best["y"], 3), "d_near": round(best["d_near"], 3)}

    def solve(self, verbose: bool = False):
        y_c, diag = self.compute_y()
        theta = self.solve_from(self._seed(y_c))
        return theta, {"start": self.start_name, **diag,
                       "phys": round(float(self.loss(theta, 0.0)), 5)}
