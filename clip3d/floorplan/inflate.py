"""Whitespace redistribution: bounded equal-power inflation of logic blocks after the floorplan is committed."""
from __future__ import annotations

from .geometry import PlacedBlock, overlap_area, snap

CAP = 1.5
EPS = 1e-9


def _is_sram(name: str) -> bool:
    return name.startswith("L2_B") or name.endswith("_IC") or name.endswith("_DC")


def _slacks(b, others, die):
    x0, y0, x1, y1 = b.x, b.y, b.x + b.w, b.y + b.h
    L, R, D, U = x0, die - x1, y0, die - y1
    for o in others:
        ox0, oy0, ox1, oy1 = o.x, o.y, o.x + o.w, o.y + o.h
        if oy1 > y0 + EPS and oy0 < y1 - EPS:
            if ox1 <= x0 + EPS:
                L = min(L, x0 - ox1)
            if ox0 >= x1 - EPS:
                R = min(R, ox0 - x1)
        if ox1 > x0 + EPS and ox0 < x1 - EPS:
            if oy1 <= y0 + EPS:
                D = min(D, y0 - oy1)
            if oy0 >= y1 - EPS:
                U = min(U, oy0 - y1)
    return max(L, 0.0), max(R, 0.0), max(D, 0.0), max(U, 0.0)


def _grow_one(b, others, die):
    a0 = b.w * b.h
    L, R, D, U = _slacks(b, others, die)
    x0, y0, w, h = b.x, b.y, b.w, b.h
    step = 10e-6
    slack = {"L": L, "R": R, "D": D, "U": U}
    growing = True
    while growing:
        growing = False
        for sd in ("L", "R", "D", "U"):
            if slack[sd] < step:
                continue
            nw, nh = (w + step, h) if sd in ("L", "R") else (w, h + step)
            if nw * nh > CAP * a0 + EPS:
                continue
            if max(nw / nh, nh / nw) > 3.0:
                continue
            w, h = nw, nh
            if sd == "L":
                x0 -= step
            elif sd == "D":
                y0 -= step
            slack[sd] -= step
            growing = True
    return PlacedBlock(b.name, snap(w), snap(h), snap(max(0.0, x0)), snap(max(0.0, y0)))


def _ov(a: PlacedBlock, b: PlacedBlock) -> float:
    return overlap_area((a.x, a.y, a.w, a.h), (b.x, b.y, b.w, b.h))


def inflate(blocks, die_m: float, power_w: dict):
    """Grow the logic blocks of one die into adjacent whitespace; returns (new_blocks, stats)."""
    order = sorted(range(len(blocks)),
                   key=lambda i: -(power_w.get(blocks[i].name, 0.0)
                                   / max(blocks[i].w * blocks[i].h, EPS)))
    out = list(blocks)
    a_before = sum(b.w * b.h for b in blocks)
    for i in order:
        b = out[i]
        if _is_sram(b.name):
            continue
        others = [out[j] for j in range(len(out)) if j != i]
        nb = _grow_one(b, others, die_m)
        if all(_ov(nb, o) < 1e-12 for o in others):
            out[i] = nb
    a_after = sum(b.w * b.h for b in out)
    for i in range(len(out)):
        for j in range(i + 1, len(out)):
            assert _ov(out[i], out[j]) < 1e-12, f"inflate overlap {out[i].name}/{out[j].name}"
    return out, {"area_before_mm2": round(a_before * 1e6, 3),
                 "area_after_mm2": round(a_after * 1e6, 3),
                 "grown_x": round(a_after / a_before, 4)}
