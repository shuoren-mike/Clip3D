"""Write a committed two-tier layout as a HotSpot case and run one steady-state grid solve."""
from __future__ import annotations
import shutil
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Tuple

from ..floorplan.geometry import PlacedBlock, rectangulate_whitespace
from ..paths import CONFIGS, HOTSPOT_BIN

STACK_FILE = "stack.lcf"
MATERIALS_FILE = "stack.materials"
COOLING_DEFAULT = "stressed"


def cooling_config(name: str = COOLING_DEFAULT) -> Path:
    return CONFIGS / "cooling" / f"{name}.config"


def cooling_r_conv(name: str = COOLING_DEFAULT) -> float:
    """Package convection resistance (K/W) of a cooling envelope."""
    for line in cooling_config(name).read_text().splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "-r_convec":
            return float(parts[1])
    raise ValueError(f"no -r_convec in {cooling_config(name)}")


def write_case(work: Path, die_m: float, bot: List[PlacedBlock], top: List[PlacedBlock],
               ptrace_header: List[str], ptrace_rows: List[List[float]],
               members: Dict[str, List[str]], n_banks: int,
               cooling: str = COOLING_DEFAULT) -> Tuple[List[PlacedBlock], List[PlacedBlock]]:
    """Write floorplan files, the power trace, and the stack files into `work`; returns the filled block lists."""
    bot_all = bot + rectangulate_whitespace(bot, die_m, "bot")
    top_all = top + rectangulate_whitespace(top, die_m, "top")
    if work.exists():
        shutil.rmtree(work)
    (work / "floorplans").mkdir(parents=True)
    for tag, blks in (("bot_die", bot_all), ("top_die", top_all)):
        txt = [f"# {tag}"]
        for b in blks:
            txt.append(f"{b.name}\t{b.w:.6f}\t{b.h:.6f}\t{b.x:.6f}\t{b.y:.6f}")
        (work / "floorplans" / f"{tag}.flp").write_text("\n".join(txt) + "\n")
    (work / "floorplans" / "tim.flp").write_text(
        f"# tim\ntim\t{die_m:.6f}\t{die_m:.6f}\t0.000000\t0.000000\n")
    shutil.copy(CONFIGS / "stack" / STACK_FILE, work / STACK_FILE)
    shutil.copy(CONFIGS / "stack" / MATERIALS_FILE, work / MATERIALS_FILE)
    shutil.copy(cooling_config(cooling), work / cooling_config(cooling).name)

    col_i = {n: i for i, n in enumerate(ptrace_header)}
    order = [b.name for b in bot_all] + [b.name for b in top_all]
    out_rows = ["\t".join(order)]
    for r in ptrace_rows:
        vals = []
        for n in order:
            if n.startswith("L2_B"):
                vals.append(f"{r[col_i['L2_shared']] / n_banks:.6f}")
            else:
                parts = n.split("_", 1)
                if len(parts) == 2 and parts[0].startswith("C") and parts[1] in members:
                    tot = sum(r[col_i[f"{parts[0]}_{u}"]] for u in members[parts[1]]
                              if f"{parts[0]}_{u}" in col_i)
                    vals.append(f"{tot:.6f}")
                else:
                    vals.append("0.0")
        out_rows.append("\t".join(vals))
    (work / "coremem.ptrace").write_text("\n".join(out_rows) + "\n")
    return bot_all, top_all


def parse_tmax_celsius(steady_path: Path) -> float:
    t_max_k = -1.0
    for line in Path(steady_path).read_text().splitlines():
        parts = line.strip().split("\t")
        if len(parts) != 2:
            continue
        try:
            t = float(parts[1])
        except ValueError:
            continue
        t_max_k = max(t_max_k, t)
    if t_max_k < 0:
        raise RuntimeError(f"no temperatures in {steady_path}")
    return t_max_k - 273.15


def run_hotspot(work: Path, tag: str, cooling: str = COOLING_DEFAULT):
    """One steady-state grid solve; returns (t_max_c, grid_steady_path, wall_s)."""
    cfg_name = cooling_config(cooling).name
    steady = work / f"_{tag}.steady"
    grid = work / f"_{tag}.grid.steady"
    cmd = [str(HOTSPOT_BIN), "-p", "coremem.ptrace", "-c", cfg_name,
           "-materials_file", MATERIALS_FILE, "-grid_layer_file", STACK_FILE,
           "-model_type", "grid", "-detailed_3D", "on",
           "-steady_file", str(steady), "-grid_steady_file", str(grid)]
    t0 = time.time()
    res = subprocess.run(cmd, cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if res.returncode != 0 or not steady.exists():
        raise RuntimeError(f"HotSpot failed in {work}: {res.stderr.decode()[-400:]}")
    return parse_tmax_celsius(steady), grid, round(time.time() - t0, 1)
