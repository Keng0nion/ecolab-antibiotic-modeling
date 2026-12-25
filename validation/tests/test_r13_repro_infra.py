"""R13 reproducibility-infrastructure guards.

These tests pin the pieces that make the recorded environment and evidence
reproducible: the lock file against the compatible ranges, the CI runtime pins
and gates, the R07 launcher's seed/input-hash/provenance record, the dataset
checksums, and the repository-side paper-number self-check.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from validation.tools.check_requirements_lock import (
    check_consistency,
    check_installed,
    load_lock,
    load_requirements,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = REPO_ROOT / ".github" / "workflows"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_requirements_lock_satisfies_requirements_ranges():
    assert check_consistency() == []
    requirements = load_requirements()
    locked = load_lock()
    assert set(locked) == set(requirements)
    assert locked == {"numpy": "1.26.4", "scipy": "1.13.1", "pandas": "2.2.2", "pytest": "7.4.4"}


def test_requirements_lock_matches_installed_baseline(monkeypatch):
    from validation.tools import check_requirements_lock

    locked = load_lock()
    monkeypatch.setattr(check_requirements_lock.metadata, "version", lambda name: locked[name])
    assert check_installed() == []
    monkeypatch.setattr(
        check_requirements_lock.metadata,
        "version",
        lambda name: "0.0.0" if name == "numpy" else locked[name],
    )
    errors = check_installed()
    assert any("numpy is installed at 0.0.0" in error for error in errors)


def test_requirements_lock_checker_rejects_mismatches(tmp_path: Path):
    requirements = tmp_path / "requirements.txt"
    lock = tmp_path / "requirements-lock.txt"
    requirements.write_text("numpy>=2,<3\nscipy>=1.10,<2\n", encoding="utf-8")
    lock.write_text("numpy==1.26.4\n", encoding="utf-8")
    errors = check_consistency(requirements, lock)
    assert any("numpy==1.26.4" in error and "does not satisfy" in error for error in errors)
    assert any("scipy is required" in error for error in errors)

    lock.write_text("numpy==2.1.0\nscipy==1.13.1\npandas==2.2.2\n", encoding="utf-8")
    errors = check_consistency(requirements, lock)
    assert any("pandas is pinned" in error for error in errors)


def test_workflows_pin_reproduce_runtime_and_gates():
    validate_python = (WORKFLOWS / "validate-python.yml").read_text(encoding="utf-8")
    reproduce = (WORKFLOWS / "python-reproduce.yml").read_text(encoding="utf-8")
    coverage = (WORKFLOWS / "coverage.yml").read_text(encoding="utf-8")
    deploy = (WORKFLOWS / "deploy-pages.yml").read_text(encoding="utf-8")
    real_dataset = (WORKFLOWS / "real-dataset.yml").read_text(encoding="utf-8")

    assert "runs-on: ubuntu-latest" in validate_python
    assert 'python-version: "3.12"' in validate_python
    assert "validation/requirements.txt" in validate_python
    assert "validation/requirements-lock.txt" not in validate_python
    assert "runs-on: ubuntu-24.04" in reproduce
    assert 'python-version: "3.12.7"' in reproduce
    assert 'python-version: "3.12"' not in reproduce
    assert "validation/requirements-lock.txt" in reproduce
    assert "validation/tools/check_requirements_lock.py --check-installed" in reproduce

    for text in (coverage, deploy, real_dataset):
        assert "node-version: 20.19.0" in text
    assert "coverage-gate.log" in coverage
    assert "npm=$(npm -v)" in coverage
    assert "npm run check:reproducible -- --out dist/reproducible-build.json" in deploy
    assert "dist/release-provenance.json" in deploy
    assert "dist/reproducible-build.json" in deploy
    assert "npm=$(npm -v)" in real_dataset


def test_run_r07_records_seeds_input_hashes_and_provenance():
    launcher = REPO_ROOT / "validation" / "research_replication" / "run_r07.sh"
    text = launcher.read_text(encoding="utf-8")
    stages = re.findall(r"run_logged\s+(\S+)\s+(\S+)\s+(\d+)\s+(\d+)", text)
    names = [name for name, _, _, _ in stages]
    assert len(stages) >= 9
    assert len(names) == len(set(names))
    assert {"production-aligned", "width", "mechanism", "tobit-lod", "box-relaxation",
            "wild-bootstrap", "tobit-parity", "real-r06", "wild-hc2-diagnostic"} <= set(names)
    assert '"seed": int(seed)' in text
    assert '"input_sha256": hashes' in text
    assert '"missing_inputs": missing' in text
    assert '"launcher_sha256": launcher_sha256' in text
    for field in ('"python_implementation": platform.python_implementation()',
                  '"pytest": pytest_version',
                  '"platform": platform.platform()',
                  '"machine": platform.machine()',
                  '"git_commit": _git("rev-parse", "HEAD")',
                  '"git_dirty": None if dirty is None else bool(dirty)'):
        assert field in text
    box_line = next(line for line in text.splitlines() if "run_logged box-relaxation" in line)
    assert "simulation_seed" in box_line and "stress_seed" in box_line
    assert '"stress_problems": 240' in box_line
    assert '"refit_seed": 20261240' in text
    assert '"boot_seed": 20261231' in text
    assert '"B": 19' in text and '"B": 99' in text

    blocks = re.findall(r"<<'PY'\n(.*?)\nPY\n", text, re.S)
    assert blocks, "run_r07.sh must embed its config writer as a Python heredoc"
    for block in blocks:
        compile(block, str(launcher), "exec")


def test_dataset_checksums_match_files():
    foerster = REPO_ROOT / "validation" / "datasets" / "foerster-2016-timekill-v1"
    foerster_checksums = json.loads((foerster / "checksums.json").read_text(encoding="utf-8"))
    assert len(foerster_checksums["sha256"]) == 29
    for name, expected in foerster_checksums["sha256"].items():
        candidate = foerster / "raw" / name
        path = candidate if candidate.is_file() else foerster / name
        assert path.is_file(), f"missing checksummed file: {name}"
        assert _sha256(path) == expected, f"checksum mismatch: {name}"

    figshare = REPO_ROOT / "data" / "datasets" / "figshare-bw25113-growth-v1"
    figshare_checksums = json.loads((figshare / "checksums.json").read_text(encoding="utf-8"))
    normalized = figshare / "figshare-bw25113-growth-v1.json"
    assert _sha256(normalized) == figshare_checksums["normalizedDataSha256"]
    for artifact in figshare_checksums["artifacts"]:
        path = REPO_ROOT / artifact["path"]
        assert path.is_file(), f"missing artifact: {artifact['path']}"
        assert path.stat().st_size == artifact["bytes"]
        assert _sha256(path) == artifact["sha256"]


def test_paper_number_check_self_check_passes():
    result = subprocess.run(
        [sys.executable, "validation/paper_number_check.py", "--self-check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert "self-check passed" in result.stdout
