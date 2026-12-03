"""Run the per-cell driver over many cells in parallel and collect the rows."""
from __future__ import annotations
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from ..lifting import first_pass as FP
from ..paths import WORK
from .cell import run_cell

RETRIES = 1


def _job(args):
    wl, arch, out_root, kw = args
    for k in range(RETRIES + 1):
        try:
            return run_cell(wl, arch, Path(out_root) / wl / arch, verbose=True, **kw)
        except Exception as e:  # noqa: BLE001
            print(f"[sweep] {wl} {arch} attempt {k} failed: {e!r}", flush=True)
    return {"workload": wl, "arch": arch, "status": "failed"}


def select_cells(workloads: Optional[Iterable[str]] = None,
                 archs: Optional[Iterable[str]] = None,
                 first_pass_root: Optional[Path] = None) -> List[Tuple[str, str]]:
    cells = FP.cells(first_pass_root) if first_pass_root else FP.cells()
    if workloads:
        cells = [c for c in cells if c[0] in set(workloads)]
    if archs:
        cells = [c for c in cells if c[1] in set(archs)]
    return cells


def run_sweep(cells: List[Tuple[str, str]], out_root: Path = WORK / "runs",
              jobs: int = 16, **kw) -> List[dict]:
    t0 = time.time()
    print(f"[sweep] {len(cells)} cells, {jobs} parallel workers", flush=True)
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        rows = list(ex.map(_job, [(wl, a, str(out_root), kw) for wl, a in cells], chunksize=1))
    ok = [r for r in rows if r.get("status") != "failed"]
    summary = Path(out_root) / "summary.json"
    summary.parent.mkdir(parents=True, exist_ok=True)
    summary.write_text(json.dumps(rows, indent=1))
    print(f"[sweep] done: {len(ok)}/{len(cells)} cells in {time.time() - t0:.0f}s -> {summary}",
          flush=True)
    return rows
