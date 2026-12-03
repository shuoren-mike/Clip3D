"""Simulator-free checks of the geometry, the closed form, and the analytical stage on one shipped cell."""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from clip3d.floorplan.build import build_macro_case, build_placer  # noqa: E402
from clip3d.floorplan.computed_start import ComputedStartFloorplanner  # noqa: E402
from clip3d.floorplan.geometry import PlacedBlock, rectangulate_whitespace, verify_tile  # noqa: E402
from clip3d.lifting import first_pass as FP  # noqa: E402
from clip3d.thermal.closed_form import F_MIN_GHZ, F_NOM_GHZ, sustainable_clock  # noqa: E402

CELL = ("fft", "arch_001_L2128kB_L1D16kB")


def test_rectangulation_covers_tile():
    tile = 2e-3
    blocks = [PlacedBlock("a", 1e-3, 1e-3, 0.0, 0.0), PlacedBlock("b", 0.5e-3, 2e-3, 1.5e-3, 0.0)]
    fill = rectangulate_whitespace(blocks, tile, "t")
    verify_tile(blocks + fill, tile)


def test_closed_form_limits():
    assert sustainable_clock(80.0, 0.5) == F_NOM_GHZ
    assert sustainable_clock(500.0, 0.5) == F_MIN_GHZ
    f = sustainable_clock(120.0, 0.5)
    assert F_MIN_GHZ < f < F_NOM_GHZ
    t = 25.0 + (0.5 + 0.5 * f / F_NOM_GHZ) * (120.0 - 25.0)
    assert math.isclose(t, 95.0, abs_tol=1e-9)


def test_block_set_and_objective():
    fp = FP.load(*CELL)
    z = [1, 1, 0, 0, 1, 0, 1, 1]
    pl, ctx = build_placer(fp, z, cls=ComputedStartFloorplanner)
    assert 70 <= pl.n <= 90
    assert all(0 < u < 0.98 for u in ctx["util"].values())
    theta = pl._start_shelf()
    assert np.isfinite(pl.loss(theta, 0.5))
    assert pl.loss(theta, 0.0) < 0.0
    th, info = pl.legalize(pl._seed(pl.die / 2))
    assert info["residual_overlap_mm2"] < 20.0
    y_c, diag = pl.compute_y()
    assert 0.0 < y_c < pl.die
    case = build_macro_case(fp)
    assert case.feasible([1, 1, 0, 0, 0, 0, 0, 0])
    assert not case.feasible([1, 1, 1, 0, 0, 0, 0, 0])
