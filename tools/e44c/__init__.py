"""Six-language timing run. Never change an earlier campaign's code or data."""

from pathlib import Path

from tools.e44b import ROOT as ROOT  # also sets up the original E44 imports

HERE = Path(__file__).resolve().parent
LAB = ROOT / "data-template/experiments/44c-blood-rattle"
PREFLIGHT = ROOT / "results/e44c/preflight"
