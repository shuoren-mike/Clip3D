"""Placed-rectangle geometry: grid snap, whitespace rectangulation, coverage and overlap checks."""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional

GRID = 1e-6


def snap(v: float) -> float:
    return round(v / GRID) * GRID


@dataclass
class PlacedBlock:
    """A placed rectangle in metres (lower-left corner x, y)."""
    name: str
    w: float
    h: float
    x: float
    y: float


def rectangulate_whitespace(blocks: List[PlacedBlock], tile: float, prefix: str,
                            tile_h: Optional[float] = None) -> List[PlacedBlock]:
    """Decompose the free space of a tile into filler rectangles."""
    th = tile_h if tile_h is not None else tile
    ys = sorted({0.0, th} | {b.y for b in blocks} | {snap(b.y + b.h) for b in blocks})
    ys = [y for y in ys if -GRID / 2 < y < th + GRID / 2]
    bands = []
    for y0, y1 in zip(ys[:-1], ys[1:]):
        if y1 - y0 < GRID / 2:
            continue
        mid = (y0 + y1) / 2
        occ = sorted((b.x, snap(b.x + b.w)) for b in blocks
                     if b.y - GRID / 2 < mid < b.y + b.h + GRID / 2)
        free = []
        cur = 0.0
        for x0, x1 in occ:
            if x0 - cur > GRID / 2:
                free.append((snap(cur), snap(x0)))
            cur = max(cur, x1)
        if tile - cur > GRID / 2:
            free.append((snap(cur), snap(tile)))
        if bands and bands[-1][2] == free and abs(bands[-1][1] - y0) < GRID / 2:
            bands[-1] = (bands[-1][0], y1, free)
        else:
            bands.append((y0, y1, free))
    fillers = []
    k = 0
    for y0, y1, free in bands:
        for x0, x1 in free:
            fillers.append(PlacedBlock(f"{prefix}_si_{k}", snap(x1 - x0),
                                       snap(y1 - y0), x0, y0))
            k += 1
    return fillers


def verify_tile(blocks: List[PlacedBlock], tile: float) -> None:
    """Raise unless the blocks cover the tile exactly once (1 um tolerance)."""
    area = sum(b.w * b.h for b in blocks)
    if abs(area - tile * tile) > tile * tile * 1e-4:
        raise AssertionError(f"coverage {area:.3e} vs tile^2 {tile * tile:.3e}")
    for i, a in enumerate(blocks):
        if a.x < -GRID or a.y < -GRID or a.x + a.w > tile + 2 * GRID \
                or a.y + a.h > tile + 2 * GRID:
            raise AssertionError(f"{a.name} out of tile")
        for b in blocks[i + 1:]:
            if (a.x + a.w > b.x + GRID and b.x + b.w > a.x + GRID and
                    a.y + a.h > b.y + GRID and b.y + b.h > a.y + GRID):
                raise AssertionError(f"overlap {a.name} / {b.name}")


def overlap_area(a, b) -> float:
    """Overlap of two (x, y, w, h) rectangles."""
    ox = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    oy = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(0.0, ox) * max(0.0, oy)
