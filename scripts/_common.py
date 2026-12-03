"""Shared bootstrap for the entry-point scripts: make the package importable
from a plain clone without installation."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
