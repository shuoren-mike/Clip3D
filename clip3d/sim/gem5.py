"""gem5 SE-mode runs through the vendored Cool-3D launcher."""
from __future__ import annotations
import json
import shutil
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple

import yaml

from ..paths import COOL3D_ROOT, CONFIGS, CUSTOM_WORKLOADS, ROOT, SPLASH2_ROOT, export_tool_env

N_CORES = 4
MEM_SIZE = "8GB"
MEM_RANKS = 4
JITTER_GHZ = (0.0, 1e-4, -1e-4, 3e-4, -3e-4, 1e-3, -1e-3, 3e-3, 1e-2, -1e-2, 2e-2, -2e-2)


def _run_helper():
    export_tool_env()
    if str(COOL3D_ROOT) not in sys.path:
        sys.path.insert(0, str(COOL3D_ROOT))
    from utils import run_helper
    return run_helper


def workloads() -> Dict[str, dict]:
    return yaml.safe_load((CONFIGS / "workloads.yaml").read_text())


def workload_binary(name: str) -> Tuple[str, str]:
    """(absolute binary path, gem5 --options string) for a workload."""
    w = workloads()[name]
    sub = {"splash2": str(SPLASH2_ROOT), "custom": str(CUSTOM_WORKLOADS), "root": str(ROOT)}
    return w["bin"].format(**sub), w["opt"].format(**sub)


def gem5_args(l2: str, l1d: str, clock_ghz: float,
              cache_latency: Optional[Dict[str, int]] = None, opt: str = "") -> list:
    """The SE-mode argument list."""
    args = [f"-n={N_CORES}", f"--cpu-clock={clock_ghz:.4f}GHz", f"--l2_size={l2}",
            f"--l1d_size={l1d}", f"--mem-size={MEM_SIZE}", f"--mem-ranks={MEM_RANKS}",
            "--cpu-type=X86O3CPU", "--caches", "--l2cache"]
    for knob, flag in (("l2_tag", "--clip3d-l2-tag-latency"),
                       ("l2_data", "--clip3d-l2-data-latency"),
                       ("l2_response", "--clip3d-l2-response-latency"),
                       ("l1d_tag", "--clip3d-l1d-tag-latency"),
                       ("l1d_data", "--clip3d-l1d-data-latency"),
                       ("l1d_response", "--clip3d-l1d-response-latency")):
        if cache_latency and cache_latency.get(knob) is not None:
            args.append(f"{flag}={cache_latency[knob]}")
    return args + [f"--options={opt}", "--input="]


def run_gem5(workload: str, l2: str, l1d: str, clock_ghz: float, run_dir: Path,
             cache_latency: Optional[Dict[str, int]] = None) -> Tuple[Path, float]:
    """One gem5 run; returns (perf_dir, clock used)."""
    rh = _run_helper()
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    perf = run_dir / "perf"
    binary, opt = workload_binary(workload)
    config_file = str(COOL3D_ROOT / "examples" / "example_0" / "se.py")
    last_err = None
    for dj in JITTER_GHZ:
        clk = clock_ghz + dj
        if perf.exists():
            shutil.rmtree(perf)
        args = gem5_args(l2, l1d, clk, cache_latency, opt)
        (run_dir / "gem5_args.json").write_text(json.dumps(
            {"config": config_file, "binary": binary, "args": args}, indent=1))
        try:
            rh.gen_performance_trace(config_file, args, binary, str(perf))
        except Exception as e:
            last_err = e
            continue
        if dj != 0.0:
            (run_dir / "gem5_clock.json").write_text(json.dumps(
                {"requested_ghz": round(clock_ghz, 6), "used_ghz": round(clk, 6),
                 "reason": "gem5 O3 deterministic assertion at the requested clock; "
                           "clock offset applied"}, indent=1))
        return perf, clk
    raise RuntimeError(f"gem5 crashed at every jitter clock around {clock_ghz:.4f} GHz "
                       f"({workload} L2 {l2} L1D {l1d}): {last_err!r}")
