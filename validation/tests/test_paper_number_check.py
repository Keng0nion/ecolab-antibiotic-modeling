from pathlib import Path

import pytest

from validation.paper_number_check import _check, _require


def test_number_checker_accepts_a_value_within_its_tolerance(capsys):
    _check("validated example", 0.9488, 0.9488, 1e-12)
    assert "OK  validated example" in capsys.readouterr().out


def test_number_checker_fails_when_an_expected_value_is_changed():
    # Changing the manuscript expectation must stop the release check immediately.
    with pytest.raises(SystemExit) as exc:
        _check("production coverage", 0.9488, 0.9489, 1e-12)
    assert exc.value.code == 1


def test_number_checker_names_missing_evidence_file(tmp_path: Path):
    missing = tmp_path / "evidence" / "r07" / "width" / "r07_width.json"
    with pytest.raises(FileNotFoundError, match="missing required evidence file"):
        _require(missing)
