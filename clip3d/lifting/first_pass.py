"""Access to the first-pass results of a cell: gem5 statistics, McPAT power and area, and the power-frequency split."""
from __future__ import annotations
import gzip
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional

from ..paths import FIRST_PASS
from .area_model import N_CORES, read_mcpat_areas

ARCH_RE = re.compile(r"arch_\d+_L2(\w+?)_L1D(\w+)$")


def parse_arch(arch: str):
    """'arch_017_L22MB_L1D16kB' -> ('2MB', '16kB')"""
    m = ARCH_RE.match(arch)
    if not m:
        raise ValueError(f"unrecognised architecture id {arch!r}")
    return m.group(1), m.group(2)


def read_text_maybe_gz(p: Path) -> str:
    gz = p.with_name(p.name + ".gz")
    if p.exists():
        return p.read_text()
    if gz.exists():
        return gzip.decompress(gz.read_bytes()).decode()
    raise FileNotFoundError(p)


def sum_ipc(stats_text: str) -> float:
    ipcs = {int(m.group(1)): float(m.group(2))
            for m in re.finditer(r"system\.cpu(\d+)\.ipc\s+([\d.]+)", stats_text)}
    if len(ipcs) != N_CORES:
        raise ValueError(f"{len(ipcs)} cores with IPC, expected {N_CORES}")
    return sum(ipcs.values())


def l2_density(stats_text: str) -> float:
    """L2 demand accesses per instruction."""
    acc = insts = None
    for ln in stats_text.splitlines():
        if ln.startswith("simInsts"):
            insts = float(ln.split()[1])
        elif ln.startswith("system.l2.demandAccesses::total"):
            acc = float(ln.split()[1])
        if acc is not None and insts is not None:
            break
    return acc / insts if acc and insts else 0.0


def read_ptrace(p: Path):
    """Power trace -> (header list, [row floats ...])."""
    lines = [l for l in Path(p).read_text().splitlines() if l.strip() and not l.startswith("#")]
    hdr = lines[0].split()
    rows = [[float(v) for v in l.split()] for l in lines[1:]]
    return hdr, rows


@dataclass
class FirstPass:
    workload: str
    arch: str
    l2: str
    l1d: str
    directory: Path
    stats_text: str
    ptrace_header: list
    ptrace_rows: list
    raw_area_mm2: Dict[str, float]
    gamma_leakage: float
    gamma_eff: Optional[float]

    @property
    def sum_ipc(self) -> float:
        return sum_ipc(self.stats_text)

    @property
    def l2_density(self) -> float:
        return l2_density(self.stats_text)

    @property
    def p_unit(self) -> Dict[str, float]:
        return dict(zip(self.ptrace_header, self.ptrace_rows[0]))

    @property
    def gamma(self) -> float:
        """The power-frequency split used by the closed-form clock."""
        return self.gamma_eff if self.gamma_eff is not None else self.gamma_leakage


def load(workload: str, arch: str, root: Path = FIRST_PASS) -> FirstPass:
    d = Path(root) / workload / arch
    if not d.exists():
        raise FileNotFoundError(f"no first-pass data for {workload}/{arch} under {root}")
    l2, l1d = parse_arch(arch)
    hdr, rows = read_ptrace(d / "mcpat_out.ptrace")
    leak = json.loads((d / "mcpat_leakage.json").read_text())
    gcal = d / "gamma_calibration.json"
    gamma_eff = json.loads(gcal.read_text())["gamma_eff"] if gcal.exists() else None
    return FirstPass(workload, arch, l2, l1d, d, read_text_maybe_gz(d / "stats.txt"),
                     hdr, rows, read_mcpat_areas(d / "mcpat_out.area"),
                     round(float(leak["chip"]["gamma_runtime"]), 4), gamma_eff)


def cells(root: Path = FIRST_PASS):
    """All (workload, arch) cells with first-pass data, sorted."""
    out = []
    for wl in sorted(p.name for p in Path(root).iterdir() if p.is_dir()):
        for a in sorted(p.name for p in (Path(root) / wl).iterdir() if p.is_dir()):
            out.append((wl, a))
    return out
