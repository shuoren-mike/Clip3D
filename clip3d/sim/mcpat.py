"""McPAT through the vendored Cool-3D scripts: per-unit power and area, and the power-frequency split."""
from __future__ import annotations
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from ..paths import COOL3D_ROOT, MCPAT_BIN, export_tool_env


def _run_helper():
    export_tool_env()
    if str(COOL3D_ROOT) not in sys.path:
        sys.path.insert(0, str(COOL3D_ROOT))
    from utils import run_helper
    return run_helper


def core_power_trace(gem5_perf_dir: Path, out_dir: Path) -> Path:
    """Run the gem5-to-McPAT parser and McPAT into out_dir."""
    _run_helper().gen_core_power_trace(str(gem5_perf_dir), str(out_dir))
    return Path(out_dir)


def total_power_w(ptrace: Path) -> float:
    lines = [l for l in Path(ptrace).read_text().splitlines() if l.strip()]
    return sum(float(v) for v in lines[1].split())


def _rescale_clock(xml_in: Path, xml_out: Path, factor: float) -> int:
    """Scale the core clock rates of a McPAT input (MHz)."""
    n = 0

    def sub(m):
        nonlocal n
        n += 1
        return f'{m.group(1)}{int(round(float(m.group(2)) * factor))}"'

    txt = re.sub(r'(name="(?:clock_rate|target_core_clockrate)"[^/]*?value=")([\d.]+)"',
                 sub, Path(xml_in).read_text())
    Path(xml_out).write_text(txt)
    return n


def calibrate_gamma(power_dir: Path, scratch: Path) -> dict:
    """Two-point power-frequency calibration from an existing McPAT run."""
    power_dir, scratch = Path(power_dir), Path(scratch)
    if scratch.exists():
        shutil.rmtree(scratch)
    scratch.mkdir(parents=True)
    p_f0 = total_power_w(power_dir / "mcpat_out.ptrace")
    leak = json.loads((power_dir / "mcpat_leakage.json").read_text())
    n_fields = _rescale_clock(power_dir / "mcpat_in.xml", scratch / "mcpat_in.xml", 0.5)
    subprocess.run([str(MCPAT_BIN), "-infile", "mcpat_in.xml", "-print_level", "5",
                    "-opt_for_clk", "1"], cwd=scratch, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    p_half = total_power_w(scratch / "out.ptrace")
    a = (p_f0 - p_half) / 0.5
    b = p_f0 - a
    return {"p_f0_w": round(p_f0, 4), "p_fhalf_w": round(p_half, 4),
            "slope_w_per_f0": round(a, 4), "intercept_w": round(b, 4),
            "gamma_eff": round(b / p_f0, 4),
            "gamma_leakage": round(float(leak["chip"]["gamma_runtime"]), 4),
            "clock_fields_rescaled": n_fields}
