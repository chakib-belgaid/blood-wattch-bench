"""E44b reuses the frozen pilot's scripts without changing their imports or files."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools/e44"))
