"""Exact zero-overlap repair of a legalised layout."""
from __future__ import annotations
from typing import List

from .analytical import Block
from .geometry import PlacedBlock, overlap_area, snap

N_CORES = 4


def repair_overlaps(blocks: List[Block], eps: float = 1e-9) -> int:
    """Re-place each overlapping block at the legal position nearest its target; returns the number of re-placed blocks."""
    for b in blocks:
        b.x_mm = round(b.x_mm * 1e3) / 1e3
        b.y_mm = round(b.y_mm * 1e3) / 1e3
    rects = {i: (b.x_mm, b.y_mm, b.w_mm, b.h_mm) for i, b in enumerate(blocks)}
    bad = set()
    idx = list(rects)
    for a in range(len(idx)):
        for b in range(a + 1, len(idx)):
            if blocks[idx[a]].tier != blocks[idx[b]].tier:
                continue
            if overlap_area(rects[idx[a]], rects[idx[b]]) > eps:
                bad.add(idx[a])
                bad.add(idx[b])
    if not bad:
        return 0
    placed = {i: r for i, r in rects.items() if i not in bad}
    for i in sorted(bad, key=lambda k: -blocks[k].w_mm * blocks[k].h_mm):
        blk = blocks[i]
        w, h = blk.w_mm, blk.h_mm
        x0, y0, x1, y1 = blk.bounds_mm
        tx, ty = rects[i][0], rects[i][1]
        same = [r for j, r in placed.items() if blocks[j].tier == blk.tier]

        def legal(x, y):
            if x < x0 - 1e-7 or y < y0 - 1e-7 or x + w > x1 + 1e-7 or y + h > y1 + 1e-7:
                return False
            return all(overlap_area((x, y, w, h), r) <= eps for r in same)

        cand = [(tx, ty)]
        for r in same:
            for cx in (r[0] - w, r[0] + r[2]):
                for cy in (r[1] - h, r[1], r[1] + r[3] - h, r[1] + r[3]):
                    cand.append((cx, cy))
            for cy in (r[1] - h, r[1] + r[3]):
                for cx in (r[0] - w, r[0], r[0] + r[2] - w):
                    cand.append((cx, cy))
        cand += [(x0, y0), (x1 - w, y0), (x0, y1 - h), (x1 - w, y1 - h)]
        best = None
        for cx, cy in cand:
            cx = round(min(max(cx, x0), x1 - w) * 1e3) / 1e3
            cy = round(min(max(cy, y0), y1 - h) * 1e3) / 1e3
            if legal(cx, cy):
                d = abs(cx - tx) + abs(cy - ty)
                if best is None or d < best[0]:
                    best = (d, cx, cy)
        if best is None:
            step = 0.2
            gx = x0
            while gx <= x1 - w + 1e-9 and best is None:
                gy = y0
                while gy <= y1 - h + 1e-9:
                    if legal(gx, gy):
                        d = abs(gx - tx) + abs(gy - ty)
                        if best is None or d < best[0]:
                            best = (d, gx, gy)
                    gy += step
                gx += step
        if best is None:
            raise ValueError(f"repair failed for {blk.name}")
        _, cx, cy = best
        blk.x_mm, blk.y_mm = cx, cy
        placed[i] = (cx, cy, w, h)
    return len(bad)


def shelf_pack(names, dims_m, tile_w, tile_h) -> List[PlacedBlock]:
    """Shelf packing in height-descending rows; returns PlacedBlocks in tile coordinates."""
    order = sorted(names, key=lambda n: (-dims_m[n][1], -dims_m[n][0], n))
    placed = []
    cx, cy, row_h = 0.0, 0.0, 0.0
    for n in order:
        w, h = dims_m[n]
        if cx + w > tile_w + 1e-9:
            cx, cy = 0.0, cy + row_h
            row_h = 0.0
        if cy + h > tile_h + 1e-9:
            raise RuntimeError(f"shelf overflow at {n}")
        placed.append(PlacedBlock(n, snap(w), snap(h), snap(cx), snap(cy)))
        cx += w
        row_h = max(row_h, h)
    return placed


def shelf_repack_core(blocks: List[Block], ci: int, slot_bounds_mm) -> None:
    """Shelf-pack the blocks of core ci inside its slot."""
    cb = [b for b in blocks if b.name.startswith(f"C{ci}_")]
    if not cb:
        return
    names = [b.name.split("_", 1)[1] for b in cb]
    dims = {n: (b.w_mm * 1e-3, b.h_mm * 1e-3) for b, n in zip(cb, names)}
    x0, y0, x1, y1 = slot_bounds_mm
    placed = shelf_pack(names, dims, (x1 - x0) * 1e-3, (y1 - y0) * 1e-3)
    pos = {p.name: (p.x, p.y) for p in placed}
    for b, n in zip(cb, names):
        px, py = pos[n]
        b.x_mm = round((x0 + px * 1e3) * 1e3) / 1e3
        b.y_mm = round((y0 + py * 1e3) * 1e3) / 1e3


def bank_rows_fallback(blocks: List[Block], die_m: float) -> None:
    """Place the L2 banks of each tier in centered rows above its cores."""
    die_mm_ = die_m * 1e3
    for t in (0, 1):
        banks_t = [b for b in blocks if b.tier == t and b.name.startswith("L2_B")]
        if not banks_t:
            continue
        core_top = max((b.y_mm + b.h_mm for b in blocks
                        if b.tier == t and not b.name.startswith("L2_B")), default=0.0)
        bw_, bh_ = banks_t[0].w_mm, banks_t[0].h_mm
        per_row = max(1, int(die_mm_ * 0.96 // bw_))
        for k, b in enumerate(banks_t):
            row_, col_ = k // per_row, k % per_row
            n_row = min(per_row, len(banks_t) - row_ * per_row)
            x0_ = (die_mm_ - n_row * bw_) / 2
            b.x_mm = round((x0_ + col_ * bw_) * 1e3) / 1e3
            b.y_mm = round((core_top + 0.2 + row_ * bh_) * 1e3) / 1e3
            if b.y_mm + b.h_mm > die_mm_:
                raise ValueError("fallback bank rows overflow die")


def make_legal(placer, slot_bounds, die_m: float) -> dict:
    """Make placer.blocks strictly legal and return the repair record."""
    repack = False
    try:
        n_rep = repair_overlaps(placer.blocks)
    except ValueError:
        for ci in range(N_CORES):
            shelf_repack_core(placer.blocks, ci, slot_bounds[ci])
        try:
            n_rep = repair_overlaps(placer.blocks)
        except ValueError:
            bank_rows_fallback(placer.blocks, die_m)
            n_rep = repair_overlaps(placer.blocks)
        repack = True
    bl = placer.blocks
    resid = 0.0
    for i in range(len(bl)):
        for j in range(i + 1, len(bl)):
            if bl[i].tier == bl[j].tier:
                resid += overlap_area((bl[i].x_mm, bl[i].y_mm, bl[i].w_mm, bl[i].h_mm),
                                      (bl[j].x_mm, bl[j].y_mm, bl[j].w_mm, bl[j].h_mm))
    if resid > 1e-9:
        raise ValueError(f"nonzero overlap after repair: {resid}")
    return {"repaired_blocks": n_rep, "shelf_repack_fallback": repack,
            "residual_overlap_mm2": 0.0}
