"""Repository and tool locations, resolved from environment variables with defaults relative to this checkout."""
from __future__ import annotations
import os
from pathlib import Path

ROOT = Path(os.environ.get("CLIP3D_ROOT", Path(__file__).resolve().parents[1]))
WORK = Path(os.environ.get("CLIP3D_WORK", ROOT / "work"))
CONFIGS = ROOT / "configs"
DATA = ROOT / "data"
FIRST_PASS = DATA / "first_pass"
CACTI_LUT = DATA / "cacti_lut.json"
THIRD_PARTY = ROOT / "third_party"


def _tool(var: str, default: Path) -> Path:
    return Path(os.environ.get(var, default))


COOL3D_ROOT = _tool("COOL3D_ROOT", THIRD_PARTY / "cool3d")
GEM5_ROOT = _tool("GEM5_ROOT", THIRD_PARTY / "gem5")
MCPAT_ROOT = _tool("MCPAT_ROOT", THIRD_PARTY / "mcpat")
CACTI_ROOT = _tool("CACTI_ROOT", THIRD_PARTY / "cacti")
HOTSPOT_ROOT = _tool("HOTSPOT_ROOT", THIRD_PARTY / "HotSpot")
SPLASH2_ROOT = _tool("SPLASH2_ROOT", THIRD_PARTY / "splash2_benchmark")
CUSTOM_WORKLOADS = ROOT / "workloads" / "custom"

HOTSPOT_BIN = HOTSPOT_ROOT / "hotspot"
MCPAT_BIN = MCPAT_ROOT / "mcpat"
CACTI_BIN = CACTI_ROOT / "cacti"
GEM5_BIN = GEM5_ROOT / "build" / "X86" / "gem5.opt"


def export_tool_env() -> None:
    """Export the tool roots to the environment for the vendored Cool-3D scripts."""
    for var, p in (("COOL3D_ROOT", COOL3D_ROOT), ("GEM5_ROOT", GEM5_ROOT),
                   ("MCPAT_ROOT", MCPAT_ROOT), ("CACTI_ROOT", CACTI_ROOT),
                   ("HOTSPOT_ROOT", HOTSPOT_ROOT), ("SPLASH2_ROOT", SPLASH2_ROOT)):
        os.environ.setdefault(var, str(p))
