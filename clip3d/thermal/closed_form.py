"""The closed-form sustainable clock."""
from __future__ import annotations
import numpy as np

F_NOM_GHZ = 2.0
F_MIN_GHZ = 0.4
T_SAFE_C = 95.0
T_AMB_C = 25.0
EPS = 1e-9
CLIP_BETA = 20.0


def softplus(x, beta=CLIP_BETA):
    return np.log1p(np.exp(-np.abs(beta * x))) / beta + np.maximum(x, 0.0)


def smooth_clip(x, lo, hi, beta=CLIP_BETA):
    return hi - softplus(hi - lo - softplus(x - lo, beta), beta)


def _f_raw(t_max_c: float, gamma: float) -> float:
    return (F_NOM_GHZ / max(1.0 - gamma, EPS)) * \
        ((T_SAFE_C - T_AMB_C) / max(t_max_c - T_AMB_C, EPS) - gamma)


def sustainable_clock(t_max_c: float, gamma: float) -> float:
    """Exact closed form, clipped to [F_MIN_GHZ, F_NOM_GHZ] (GHz)."""
    if not 0.0 <= gamma < 1.0:
        raise ValueError(f"gamma out of range [0, 1): {gamma}")
    if t_max_c <= T_SAFE_C:
        return F_NOM_GHZ
    return min(F_NOM_GHZ, max(F_MIN_GHZ, _f_raw(t_max_c, gamma)))


def sustainable_clock_smooth(t_max_c: float, gamma: float) -> float:
    """Softplus-clipped closed form used inside the floorplanner objective."""
    return float(smooth_clip(_f_raw(t_max_c, gamma), F_MIN_GHZ, F_NOM_GHZ))


def f_sus_exact(t_max_c: float, gamma: float) -> float:
    return min(F_NOM_GHZ, max(F_MIN_GHZ, _f_raw(t_max_c, gamma)))
