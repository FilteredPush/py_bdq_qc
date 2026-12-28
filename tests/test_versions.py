"""Version exposure, and that non-spatial use needs no optional dependencies."""

import json
import subprocess
import sys
from pathlib import Path

import bdq_qc

ROOT = Path(__file__).resolve().parent.parent


def test_version_and_baseline_exposed():
    assert bdq_qc.__version__
    pinned = json.loads((ROOT / "baselines" / "provenance.json").read_text())["bdq"]
    for key, value in bdq_qc.BDQ_BASELINE.items():
        assert pinned[key] == value


def test_core_imports_do_not_load_optional_dependencies():
    code = (
        "import sys, bdq_qc, bdq_qc.ffdq, bdq_qc.providers, bdq_qc.runner;"
        "optional = ('shapely', 'pyproj', 'numpy', 'requests', 'rdflib', 'jinja2');"
        "bad = [m for m in optional if m in sys.modules];"
        "sys.exit(1 if bad else 0)"
    )
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0
