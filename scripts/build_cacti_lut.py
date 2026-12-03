#!/usr/bin/env python3
"""Regenerate data/cacti_lut.json by running the pinned CACTI on every cache
size of the grid (optional: the table is shipped)."""
import _common  # noqa: F401
from clip3d.lifting.cacti_lut import generate

if __name__ == "__main__":
    generate()
