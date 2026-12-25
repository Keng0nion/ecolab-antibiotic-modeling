"""R32 accuracy coverage tests for shared_n0, partial_pooling_n0 and sigma_audit.

Covers the remaining R11 baseline gaps and the residual lines after R11+R24
for validation/accuracy/shared_n0.py, partial_pooling_n0.py and sigma_audit.py.
All inputs are small synthetic fixtures, fixed seeds and tmp_path; optimisers
are monkeypatched to deterministic stubs where needed. No implementation code
is changed.
"""

from __future__ import annotations

import json
import math
import runpy
import sys
from pathlib import Path

import pytest

from validation.accuracy import partial_pooling_n0 as pp
from validation.accuracy import shared_n0 as sn
from validation.accuracy import sigma_audit as sa


def _shared_curves():
    times = [0.0, 1.0, 2.0]
    curves = []
    for index in range(12):
        curves.append(
            {
                "unit": f"U{index:02d}",
                "round": "Round04",
                "times": list(times),
                "values": [0.1 + 0.001 * index, 0.3, 0.5],
            }
        )
    for index in range(2):
        curves.append(
            {
                "unit": f"A{index}",
                "round": "Round01",
                "times": list(times),
                "values": [0.1, 0.3, 0.5],
            }
        )
        curves.append(
            {
                "unit": f"B{index}",
                "round": "Round03",
                "times": list(times),
                "values": [0.1, 0.3, 0.5],
            }
        )
    return curves


def _patch_shared_main(monkeypatch, tmp_path, *, m0_sse, m1_sse, interior=True, width=0.5):
    curves = _shared_curves()
    monkeypatch.setattr(sn, "load_curves", lambda: curves)
    monkeypatch.setattr(sn, "LOG10_N0_GRID", [3.0, 4.0])

    def fake_profile(curve_list, cache=None):
        sse = m0_sse if len(curve_list) == 16 else m1_sse
        return {"log10N0": 4.0, "sse": sse, "grid": [], "interiorMinimum": interior}

    monkeypatch.setattr(sn, "profile_log10_n0", fake_profile)
    monkeypatch.setattr(
        sn,
        "profile_interval",
        lambda curves_, best, best_sse, delta, cache=None: {
            "low": 3.5,
            "high": 4.5,
            "widthDecades": width,
        },
    )
    monkeypatch.setattr(
        sn,
        "fit_curve",
        lambda curve, log10_n0: {
            "psi": 0.4,
            "f0": 1e-5,
            "baseline": 0.1,
            "scale": 0.8,
            "sse": 0.001,
        },
    )
    monkeypatch.setattr(sn, "ROOT", tmp_path)
    monkeypatch.setattr(sn, "DATASET", tmp_path / "validation" / "datasets" / "x.json")
    monkeypatch.setattr(sn, "OUT", tmp_path / "out.json")
    monkeypatch.setattr(sys, "argv", ["shared_n0.py"])
    return curves


def _pp_rounds(curves_per_round=4):
    times = [0.0, 1.0, 2.0, 3.0]
    rounds = {}
    for round_index, round_id in enumerate(pp.ROUNDS):
        curves = {}
        for unit_index in range(curves_per_round):
            curves[f"U{round_index}{unit_index}"] = {
                time: 0.1 + 0.01 * unit_index + 0.2 * time for time in times
            }
        rounds[round_id] = {
            "times": list(times),
            "values": [0.1 + 0.2 * time for time in times],
            "curveCount": curves_per_round,
            "curves": curves,
        }
    return rounds


# ---------------------------------------------------------------------------
# shared_n0
# ---------------------------------------------------------------------------
def test_r32_shared_n0_latent_fraction_overflow_and_underflow():
    assert sn.latent_fraction([0.0], 0.0, 1e-305) == [0.0]
    assert sn.latent_fraction([400.0], 2.0, 0.5) == [1.0]
    assert sn.latent_fraction([0.0, 1.0], 0.4, 0.0) == [0.0, 0.0]
    assert sn.latent_fraction([0.0, 1.0], 0.4, 1.0) == [0.0, 0.0]


def test_r32_shared_n0_profile_single_grid_and_interval_bisection(monkeypatch):
    times = [0.0, 1.0, 2.0, 3.0]
    fractions = sn.latent_fraction(times, 0.4, 10.0 ** -4.5)
    curve = {"times": times, "values": [0.08 + 0.25 * value for value in fractions]}
    monkeypatch.setattr(sn, "LOG10_N0_GRID", [4.0])
    single = sn.profile_log10_n0([curve])
    assert single["log10N0"] == 4.0
    assert single["interiorMinimum"] is False
    assert single["sse"] == pytest.approx(sn.total_sse([curve], 4.0))
    assert len(single["grid"]) == 1

    monkeypatch.setattr(sn, "total_sse", lambda curves, value, cache=None: (value - 4.0) ** 2)
    interval = sn.profile_interval([curve], 4.0, 0.0, 1.0)
    assert interval["low"] == pytest.approx(3.0, abs=0.05)
    assert interval["high"] == pytest.approx(5.0, abs=0.05)
    assert interval["widthDecades"] == pytest.approx(2.0, abs=0.1)


def test_r32_shared_n0_load_curves_grouping_and_sorting(monkeypatch, tmp_path):
    document = {
        "observations": [
            {"independentUnitId": "U1", "roundId": "Round01", "timeHours": 2.0, "value": 0.5},
            {"independentUnitId": "U1", "roundId": "Round01", "timeHours": 0.0, "value": 0.1},
            {"independentUnitId": "U1", "roundId": "Round01", "timeHours": 1.0, "value": 0.3},
            {"independentUnitId": "U2", "roundId": "Round03", "timeHours": 1.0, "value": 0.4},
            {"independentUnitId": "U2", "roundId": "Round03", "timeHours": 0.0, "value": 0.2},
        ]
    }
    path = tmp_path / "curves.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(sn, "DATASET", path)
    curves = sn.load_curves()
    assert [curve["unit"] for curve in curves] == ["U1", "U2"]
    assert curves[0]["round"] == "Round01"
    assert curves[0]["times"] == [0.0, 1.0, 2.0]
    assert curves[0]["values"] == [0.1, 0.3, 0.5]
    assert curves[1]["round"] == "Round03"
    assert curves[1]["times"] == [0.0, 1.0]
    assert curves[1]["values"] == [0.2, 0.4]


def test_r32_shared_n0_main_rejected_branch(monkeypatch, tmp_path):
    _patch_shared_main(monkeypatch, tmp_path, m0_sse=1.0, m1_sse=0.001)
    assert sn.main() == 0
    payload = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.accuracy-shared-n0"
    assert payload["data"]["curves"] == 16
    assert set(payload["m1"]["byRound"]) == {"Round01", "Round03", "Round04"}
    assert payload["likelihoodRatio"]["rejected"] is True
    assert payload["powerCheck"]["hasPower"] is True
    assert "M0 rejected at the pre-registered level" in payload["reading"]
    assert payload["calibration"]["lambdaWithEstimatedSigma"] > 0.0
    assert payload["sensitivity"]["curveCount"] == 16
    assert payload["applied"] is False

    monkeypatch.setattr(sys, "argv", ["shared_n0.py", "--check"])
    assert sn.main() == 0
    (tmp_path / "out.json").write_text("{}", encoding="utf-8")
    assert sn.main() == 1


def test_r32_shared_n0_main_compatible_branch(monkeypatch, tmp_path):
    _patch_shared_main(monkeypatch, tmp_path, m0_sse=0.003, m1_sse=0.001)
    assert sn.main() == 0
    payload = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert payload["likelihoodRatio"]["rejected"] is False
    assert payload["powerCheck"]["hasPower"] is True
    assert "shared N0 is compatible with the data" in payload["reading"]
    assert "profile has an interior minimum" in payload["powerCheck"]["reason"]
    assert payload["powerCheck"]["m0IntervalWidthDecades"] == pytest.approx(0.5)


def test_r32_shared_n0_main_indistinguishable_branch(monkeypatch, tmp_path):
    _patch_shared_main(monkeypatch, tmp_path, m0_sse=0.003, m1_sse=0.001, interior=False)
    assert sn.main() == 0
    payload = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert payload["likelihoodRatio"]["rejected"] is False
    assert payload["powerCheck"]["hasPower"] is False
    assert "cannot resolve N0" in payload["reading"]
    assert "profile interval is wide or has no interior minimum" in payload["powerCheck"]["reason"]

    _patch_shared_main(
        monkeypatch, tmp_path, m0_sse=0.003, m1_sse=0.001, interior=True, width=3.0
    )
    assert sn.main() == 0
    payload = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert payload["powerCheck"]["hasPower"] is False
    assert payload["powerCheck"]["m0IntervalWidthDecades"] == pytest.approx(3.0)


def test_r32_shared_n0_main_real_functions_payload(monkeypatch, tmp_path):
    curves = _shared_curves()
    monkeypatch.setattr(sn, "load_curves", lambda: curves)
    monkeypatch.setattr(sn, "LOG10_N0_GRID", [3.0, 4.0, 5.0])
    real_golden = sn.golden_section
    monkeypatch.setattr(
        sn,
        "golden_section",
        lambda objective, low, high, iterations=60: real_golden(
            objective, low, high, iterations=2
        ),
    )
    monkeypatch.setattr(sn, "ROOT", tmp_path)
    monkeypatch.setattr(sn, "DATASET", tmp_path / "validation" / "datasets" / "x.json")
    monkeypatch.setattr(sn, "OUT", tmp_path / "out.json")
    monkeypatch.setattr(sys, "argv", ["shared_n0.py"])
    assert sn.main() == 0
    payload = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.accuracy-shared-n0"
    assert payload["data"]["curves"] == 16
    assert set(payload["m1"]["byRound"]) == {"Round01", "Round03", "Round04"}
    assert len(payload["m0"]["profileGrid"]) == 3
    assert set(payload["m0"]["profileInterval"]) == {"low", "high", "widthDecades"}
    assert payload["calibration"]["observationCount"] == 48
    assert payload["calibration"]["m1ParameterCount"] == 51
    assert payload["documentedPsiComparison"]["documented"] == sn.DOCUMENTED_ROUND_PSI
    assert set(payload["m2Reference"]["byRound"]) == {"Round01", "Round03", "Round04"}
    assert set(payload["roundMeanPsi"]["m0"]) == {"Round01", "Round03", "Round04"}
    assert payload["sensitivity"]["curveCount"] == 16
    assert payload["identifiabilityCaveat"]["threshold"] == 1.0
    assert payload["applied"] is False

    monkeypatch.setattr(sys, "argv", ["shared_n0.py", "--check"])
    assert sn.main() == 0
    (tmp_path / "out.json").write_text("{}", encoding="utf-8")
    assert sn.main() == 1


def test_r32_shared_n0_main_entry_guard(monkeypatch):
    original_read_text = Path.read_text

    def fake_read_text(self, *args, **kwargs):
        if self == sn.DATASET:
            raise RuntimeError("dataset read blocked")
        return original_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", fake_read_text)
    with pytest.raises(RuntimeError, match="dataset read blocked"):
        runpy.run_path(str(sn.__file__), run_name="__main__")


# ---------------------------------------------------------------------------
# partial_pooling_n0
# ---------------------------------------------------------------------------
def test_r32_partial_pooling_load_rounds_and_sse_predict(monkeypatch, tmp_path):
    document = {
        "observations": [
            {"roundId": "Round01", "independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
            {"roundId": "Round01", "independentUnitId": "U1", "timeHours": 1.0, "value": 0.3},
            {"roundId": "Round01", "independentUnitId": "U2", "timeHours": 0.0, "value": 0.2},
            {"roundId": "Round01", "independentUnitId": "U2", "timeHours": 2.0, "value": 0.5},
        ]
    }
    path = tmp_path / "rounds.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(pp, "DATASET", path)
    rounds = pp.load_rounds()
    assert set(rounds) == {"Round01"}
    round_data = rounds["Round01"]
    assert round_data["times"] == [0.0, 1.0, 2.0]
    assert round_data["values"] == pytest.approx([0.15, 0.3, 0.5])
    assert round_data["curveCount"] == 2
    assert round_data["curves"] == {
        "U1": {0.0: 0.1, 1.0: 0.3},
        "U2": {0.0: 0.2, 2.0: 0.5},
    }

    sse, baseline, scale = pp.sse_at(round_data, 0.5, 4.0)
    fractions = pp.latent_fraction(round_data["times"], 0.5, 10.0 ** (4.0 - pp.LOG10_K))
    expected = pp.linear_fit(round_data["values"], fractions)
    assert sse == pytest.approx(expected[0])
    assert baseline == pytest.approx(expected[1])
    assert scale == pytest.approx(expected[2])
    assert sse >= 0.0
    assert math.isfinite(baseline) and math.isfinite(scale)

    fit = {"psi": 0.5, "log10N0": 4.0, "baseline": 0.1, "scale": 0.8}
    predicted = pp.predict_curve(round_data, fit)
    expected_fractions = pp.latent_fraction(round_data["times"], 0.5, 10.0 ** (4.0 - 9.0))
    assert predicted == pytest.approx([0.1 + 0.8 * value for value in expected_fractions])
    assert len(predicted) == len(round_data["times"])


def test_r32_partial_pooling_fit_round_tau_zero_and_bounds(monkeypatch):
    round_data = _pp_rounds(2)["Round01"]
    monkeypatch.setattr(
        pp,
        "golden_section",
        lambda objective, low, high, iterations=60: (0.5, objective(0.5)),
    )
    fit_zero = pp.fit_round(round_data, 4.0, 0.0, 0.01)
    assert fit_zero["psi"] == 0.5
    assert fit_zero["psiLog10"] == pytest.approx(0.5 / math.log(10.0))
    assert fit_zero["log10N0"] == 4.0
    assert fit_zero["penalised"] == fit_zero["sse"]
    assert math.isfinite(fit_zero["baseline"]) and math.isfinite(fit_zero["scale"])

    recorded = []

    def fake_nelder_mead(objective, start, steps, max_iterations=600):
        value = objective(start)
        recorded.append((list(start), value))
        return (list(start), value, True)

    monkeypatch.setattr(pp, "nelder_mead", fake_nelder_mead)
    fit_psi_out = pp.fit_round(
        round_data, 4.0, 0.1, 0.01, start={"psi": 5.0, "log10N0": 4.0}
    )
    assert recorded[0][1] == float("inf")
    assert pp.PSI_BOUNDS[0] <= fit_psi_out["psi"] <= pp.PSI_BOUNDS[1]
    assert pp.LOG10_N0_BOUNDS[0] <= fit_psi_out["log10N0"] <= pp.LOG10_N0_BOUNDS[1]
    expected_penalty = pp.penalty(fit_psi_out["log10N0"], 4.0, 0.1, 0.01)
    assert fit_psi_out["penalised"] == pytest.approx(fit_psi_out["sse"] + expected_penalty)

    recorded.clear()
    fit_n0_out = pp.fit_round(
        round_data, 4.0, 0.1, 0.01, start={"psi": 0.5, "log10N0": 20.0}
    )
    assert recorded[0][1] == float("inf")
    assert pp.PSI_BOUNDS[0] <= fit_n0_out["psi"] <= pp.PSI_BOUNDS[1]
    assert pp.LOG10_N0_BOUNDS[0] <= fit_n0_out["log10N0"] <= pp.LOG10_N0_BOUNDS[1]


def test_r32_partial_pooling_fit_all_tau_zero_and_nonconvergence(monkeypatch):
    rounds = _pp_rounds(2)
    real_golden = pp.golden_section
    monkeypatch.setattr(
        pp,
        "golden_section",
        lambda objective, low, high, iterations=60: real_golden(
            objective, low, high, iterations=2
        ),
    )
    shared = pp.fit_all(rounds, 0.0, 0.01)
    assert shared["tau"] == 0.0
    assert math.isfinite(shared["mu"])
    assert set(shared["rounds"]) == set(pp.ROUNDS)
    assert shared["totalSse"] == pytest.approx(
        sum(fit["sse"] for fit in shared["rounds"].values())
    )
    assert shared["psiSd"] is not None
    assert shared["roundsUsed"] == list(pp.ROUNDS)

    single = pp.fit_all(rounds, 0.0, 0.01, rounds_used=(pp.ROUNDS[0],))
    assert single["psiSd"] is None
    assert single["roundsUsed"] == [pp.ROUNDS[0]]

    def fake_fit_round(round_data, mu, tau, sigma, start=None):
        n0 = 4.0 if start is None else mu
        return {
            "psi": 0.5,
            "psiLog10": 0.2,
            "log10N0": n0,
            "baseline": 0.1,
            "scale": 0.8,
            "sse": 0.01,
            "penalised": 0.01,
        }

    monkeypatch.setattr(pp, "fit_round", fake_fit_round)
    converged = pp.fit_all(rounds, 0.1, 0.01)
    assert converged["mu"] == pytest.approx(4.0)
    assert converged["tau"] == 0.1
    assert converged["totalSse"] == pytest.approx(0.03)
    assert converged["psiSd"] == pytest.approx(0.0)
    assert converged["roundsUsed"] == list(pp.ROUNDS)

    infinite = pp.fit_all(rounds, math.inf, 0.01)
    assert infinite["tau"] is None
    assert infinite["mu"] == pytest.approx(4.0)

    def fake_fit_round_shift(round_data, mu, tau, sigma, start=None):
        return {
            "psi": 0.5,
            "psiLog10": 0.2,
            "log10N0": mu + 1.0,
            "baseline": 0.1,
            "scale": 0.8,
            "sse": 0.01,
            "penalised": 0.01,
        }

    monkeypatch.setattr(pp, "fit_round", fake_fit_round_shift)
    shifted = pp.fit_all(rounds, 0.1, 0.01)
    assert shifted["mu"] == pytest.approx(201.0)
    assert shifted["tau"] == 0.1
    assert shifted["totalSse"] == pytest.approx(0.03)


def test_r32_partial_pooling_leave_one_out_and_half_split(monkeypatch):
    rounds = _pp_rounds(4)
    monkeypatch.setattr(
        pp,
        "fit_all",
        lambda rounds_, tau, sigma, rounds_used=None: {"mu": 4.0},
    )
    monkeypatch.setattr(
        pp,
        "fit_round",
        lambda round_data, mu, tau, sigma, start=None: {
            "psi": 0.5,
            "psiLog10": 0.2,
            "log10N0": 4.0,
            "baseline": 0.1,
            "scale": 0.8,
            "sse": 0.01,
            "penalised": 0.01,
        },
    )
    loro = pp.leave_one_round_out(rounds, 0.1, 0.01)
    assert set(loro["folds"]) == set(pp.ROUNDS)
    for fold in loro["folds"].values():
        assert fold["muFromOthers"] == 4.0
        assert fold["log10N0"] == 4.0
        assert fold["psiLog10"] == 0.2
        assert fold["rmse"] >= 0.0
    assert loro["meanRmse"] == pytest.approx(
        sum(fold["rmse"] for fold in loro["folds"].values()) / len(pp.ROUNDS)
    )

    halves = pp.half_split_validation(rounds, 0.1, 0.01)
    assert set(halves["folds"]) == set(pp.ROUNDS)
    for fold in halves["folds"].values():
        assert fold["muFromOthers"] == 4.0
        assert fold["log10N0"] == 4.0
        assert fold["psiLog10"] == 0.2
        assert fold["firstCurves"] == 2
        assert fold["secondCurves"] == 2
        assert fold["rmse"] >= 0.0
    assert halves["meanRmse"] == pytest.approx(
        sum(fold["rmse"] for fold in halves["folds"].values()) / len(pp.ROUNDS)
    )


def test_r32_partial_pooling_build_payload_and_sensitivity(monkeypatch, tmp_path):
    rounds = _pp_rounds(4)
    monkeypatch.setattr(pp, "load_rounds", lambda: rounds)
    audit = {
        "datasets": {
            "figshare-cond00007-cross-round-v1": {
                "mismatchResidual": {"pooledRmse": 0.01}
            }
        }
    }
    audit_path = tmp_path / "audit.json"
    audit_path.write_text(json.dumps(audit), encoding="utf-8")
    monkeypatch.setattr(pp, "SIGMA_AUDIT", audit_path)
    monkeypatch.setattr(pp, "TAU_GRID", (0.0, 0.1, math.inf))
    monkeypatch.setattr(pp, "runtime_stamp", lambda: {"python": "test"})

    def fake_fit_all(rounds_, tau, sigma, rounds_used=None):
        return {
            "mu": 4.0,
            "tau": None if math.isinf(tau) else tau,
            "rounds": {
                round_id: {"psiLog10": 0.2, "log10N0": 4.0, "sse": 0.01}
                for round_id in pp.ROUNDS
            },
            "totalSse": 0.03,
            "psiSd": 0.1 if tau == 0.0 else 0.2,
            "roundsUsed": list(pp.ROUNDS),
        }

    monkeypatch.setattr(pp, "fit_all", fake_fit_all)
    monkeypatch.setattr(
        pp,
        "fit_round",
        lambda round_data, mu, tau, sigma, start=None: {
            "psi": 0.5,
            "psiLog10": 0.2,
            "log10N0": 4.0,
            "baseline": 0.1,
            "scale": 0.8,
            "sse": 0.01,
            "penalised": 0.01,
        },
    )
    monkeypatch.setattr(
        pp,
        "leave_one_round_out",
        lambda rounds_, tau, sigma: {
            "folds": {},
            "meanRmse": 0.3 if tau == 0.0 else (0.2 if tau == 0.1 else 0.1),
        },
    )
    monkeypatch.setattr(
        pp,
        "half_split_validation",
        lambda rounds_, tau, sigma: {
            "folds": {},
            "meanRmse": 0.1 if tau == 0.0 else (0.15 if tau == 0.1 else 0.2),
        },
    )
    document = pp.build()
    assert document["kind"] == "ecolab.accuracy-partial-pooling-n0"
    assert document["schemaVersion"] == "1.0.0"
    assert document["inputs"]["sigma"] == pytest.approx(0.01)
    assert document["inputs"]["rounds"] == {round_id: 4 for round_id in pp.ROUNDS}
    assert document["inputs"]["tauGrid"] == [0.0, 0.1, "inf"]
    assert set(document["fullData"]) == {"0", "0.1", "inf"}
    assert document["fullData"]["0"]["psiSd"] == pytest.approx(0.1)
    assert document["fullData"]["inf"]["psiSd"] == pytest.approx(0.2)
    assert document["leaveOneRoundOut"]["bestTau"] == "inf"
    assert document["leaveOneRoundOut"]["nonIncreasingInTau"] is True
    assert document["leaveOneRoundOut"]["structurallyBiasedTowardInfinity"] is True
    assert document["halfSplitValidation"]["bestTau"] == "0"
    assert document["halfSplitValidation"]["gainVsNoSharing"] == pytest.approx(0.5)
    assert document["psiSd"]["sharedN0"] == pytest.approx(0.1)
    assert document["psiSd"]["freeN0"] == pytest.approx(0.2)
    assert document["psiSd"]["relativeChange"] == pytest.approx(-0.5)
    assert set(document["sensitivity"]["fullData"]) == {"0", "0.1", "inf"}
    sigma_per_round = document["sensitivity"]["fullData"]["0.1"]["sigmaPerRound"]
    for round_id in pp.ROUNDS:
        assert sigma_per_round[round_id] == pytest.approx(0.005)
    assert set(document["sensitivity"]["fullData"]["0.1"]["rounds"]) == set(pp.ROUNDS)
    assert document["applied"] is False

    monkeypatch.setattr(
        pp,
        "leave_one_round_out",
        lambda rounds_, tau, sigma: {
            "folds": {},
            "meanRmse": 0.1 if tau == 0.0 else (0.2 if tau == 0.1 else 0.3),
        },
    )
    increasing = pp.build()
    assert increasing["leaveOneRoundOut"]["nonIncreasingInTau"] is False
    assert increasing["leaveOneRoundOut"]["structurallyBiasedTowardInfinity"] is False
    assert increasing["leaveOneRoundOut"]["bestTau"] == "0"


def test_r32_partial_pooling_main_and_check(monkeypatch, tmp_path, capsys):
    document = {
        "inputs": {"sigma": 0.01},
        "fullData": {
            "0": {"psiSd": 0.1, "totalSse": 0.03, "mu": 4.0},
            "inf": {"psiSd": 0.2, "totalSse": 0.04, "mu": 4.5},
        },
        "leaveOneRoundOut": {
            "perTau": {"0": {"meanRmse": 0.3}, "inf": {"meanRmse": 0.1}},
            "bestTau": "inf",
            "nonIncreasingInTau": True,
        },
        "halfSplitValidation": {
            "perTau": {"0": {"meanRmse": 0.1}, "inf": {"meanRmse": 0.2}},
            "bestTau": "0",
            "gainVsNoSharing": 0.5,
        },
        "psiSd": {"sharedN0": 0.1, "freeN0": 0.2, "relativeChange": -0.5},
    }
    monkeypatch.setattr(pp, "build", lambda: document)
    monkeypatch.setattr(pp, "ROOT", tmp_path)
    monkeypatch.setattr(pp, "OUT", tmp_path / "out.json")
    calls = []

    def fake_check_frozen(path, produced):
        calls.append((path, produced))
        return 0 if len(calls) == 1 else 1

    monkeypatch.setattr(pp, "check_frozen", fake_check_frozen)
    monkeypatch.setattr(sys, "argv", ["partial_pooling_n0.py"])
    pp.main()
    assert (tmp_path / "out.json").exists()
    assert json.loads((tmp_path / "out.json").read_text(encoding="utf-8")) == document
    output = capsys.readouterr().out
    assert "sigma = 0.010000" in output
    assert "LORO best tau: inf" in output
    assert "half-split best tau: 0" in output
    assert "gain vs no sharing: 50.00%" in output
    assert "psi SD shared 0.10000 vs free 0.20000 (-50.0%)" in output
    assert "wrote out.json" in output

    monkeypatch.setattr(sys, "argv", ["partial_pooling_n0.py", "--check"])
    with pytest.raises(SystemExit) as first:
        pp.main()
    assert first.value.code == 0
    with pytest.raises(SystemExit) as second:
        pp.main()
    assert second.value.code == 1
    assert calls == [(pp.OUT, document), (pp.OUT, document)]


def test_r32_partial_pooling_main_entry_guard(monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "argv", ["partial_pooling_n0.py", "--help"])
    with pytest.raises(SystemExit) as excinfo:
        runpy.run_path(str(pp.__file__), run_name="__main__")
    assert excinfo.value.code == 0


# ---------------------------------------------------------------------------
# sigma_audit
# ---------------------------------------------------------------------------
def test_r32_sigma_audit_load_curves_defaults_and_sorting(monkeypatch, tmp_path):
    dataset = tmp_path / "demo"
    dataset.mkdir()
    document = {
        "metadata": {"conditionId": "C1"},
        "observations": [
            {"roundId": "R2", "conditionId": "C2", "independentUnitId": "U2", "timeHours": 1.0, "value": 0.2},
            {"roundId": "R2", "conditionId": "C2", "independentUnitId": "U2", "timeHours": 0.0, "value": 0.1},
            {"independentUnitId": "U1", "timeHours": 2.0, "value": 0.3},
            {"independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
            {"roundId": "R1", "conditionId": "C1", "independentUnitId": "U3", "timeHours": 0.0, "value": 0.5},
        ],
    }
    (dataset / "demo.json").write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(sa, "DATASETS", tmp_path)
    curves = sa.load_curves("demo")
    assert [(curve["round"], curve["condition"], curve["unit"]) for curve in curves] == [
        ("R1", "C1", "U3"),
        ("R2", "C2", "U2"),
        ("single", "C1", "U1"),
    ]
    assert curves[1]["times"] == [0.0, 1.0]
    assert curves[1]["values"] == [0.1, 0.2]
    assert curves[2]["times"] == [0.0, 2.0]
    assert curves[2]["values"] == [0.1, 0.3]

    other = tmp_path / "other"
    other.mkdir()
    other_document = {
        "metadata": {},
        "observations": [
            {"independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
            {"independentUnitId": "U1", "timeHours": 0.0, "value": 0.9},
            {"independentUnitId": "U1", "timeHours": 1.0, "value": 0.2},
        ],
    }
    (other / "other.json").write_text(json.dumps(other_document), encoding="utf-8")
    other_curves = sa.load_curves("other")
    assert len(other_curves) == 1
    assert other_curves[0]["round"] == "single"
    assert other_curves[0]["condition"] == "single"
    assert other_curves[0]["times"] == [0.0, 1.0]
    assert other_curves[0]["values"] == [0.9, 0.2]


def test_r32_sigma_audit_lag_window_max_points_break():
    times = list(range(10))
    values = [0.1, 0.101, 0.099, 0.1, 0.102, 0.1, 0.099, 0.101, 0.9, 0.9]
    window = sa.lag_window(times, values)
    assert len(window) == sa.MAX_WINDOW_POINTS
    assert window == values[: sa.MAX_WINDOW_POINTS]


def test_r32_sigma_audit_lag_timepoints_skip_and_empty():
    assert sa.lag_timepoints([]) == []
    good = {
        "times": [0.0, 1.0, 2.0, 3.0, 4.0, 5.0],
        "values": [0.1, 0.101, 0.099, 0.1, 0.102, 0.9],
    }
    flat = {
        "times": [0.0, 1.0, 2.0, 3.0, 4.0, 5.0],
        "values": [0.1] * 6,
    }
    ten_good = [dict(good) for _ in range(10)]
    assert sa.lag_timepoints(ten_good + [dict(flat)]) == [0.0, 1.0, 2.0, 3.0, 4.0]
    assert sa.lag_timepoints([dict(good), dict(good), dict(flat)]) == []


def test_r32_sigma_audit_cross_curve_sd_missing_time():
    curves = [
        {"times": [0.0, 1.0], "values": [0.1, 0.2]},
        {"times": [0.0, 1.0], "values": [0.2, 0.3]},
        {"times": [0.0], "values": [0.3]},
    ]
    rows = sa.cross_curve_sd(curves, [0.0, 1.0])
    assert len(rows) == 1
    assert rows[0]["timeHours"] == 0.0
    assert rows[0]["curveCount"] == 3
    assert rows[0]["standardDeviation"] == pytest.approx(0.1)
    assert rows[0]["distinctValues"] == 3
    assert sa.cross_curve_sd(curves[:2], [0.0, 1.0]) == []


def test_r32_sigma_audit_fit_curve_guarded_and_flat(monkeypatch):
    calls = []

    def fake_nelder_mead(objective, start, steps, max_iterations=4000):
        value = objective(start)
        calls.append((list(start), list(steps), value))
        return (list(start), value, True)

    monkeypatch.setattr(sa, "nelder_mead", fake_nelder_mead)

    class Overflowing:
        @staticmethod
        def sse(parameters, points):
            raise OverflowError("overflow")

    monkeypatch.setattr(sa, "n0_information", Overflowing)
    curve = {"times": [0.0, 1.0, 2.0], "values": [0.1, 0.2, 0.3]}
    guarded = sa.fit_curve(curve)
    assert guarded["rmse"] == float("inf")
    assert guarded["points"] == 3
    assert set(guarded) == {
        "psiMax",
        "log10InitialFraction",
        "baselineOd",
        "scaleOd",
        "rmse",
        "points",
    }

    class Finite:
        @staticmethod
        def sse(parameters, points):
            return 0.04

    monkeypatch.setattr(sa, "n0_information", Finite)
    calls.clear()
    fitted = sa.fit_curve(curve)
    assert fitted["rmse"] == pytest.approx(math.sqrt(0.04 / 3))
    assert len(calls) == 9
    assert calls[0][0] == pytest.approx([0.2, -4.8, 0.1, 0.2])
    assert calls[0][1] == pytest.approx([0.05, 0.2, 0.01, 0.05])

    calls.clear()
    flat = {"times": [0.0, 1.0, 2.0], "values": [0.1, 0.1, 0.1]}
    flat_fit = sa.fit_curve(flat)
    assert flat_fit["rmse"] == pytest.approx(math.sqrt(0.04 / 3))
    assert calls[0][0] == pytest.approx([0.2, -4.8, 0.1, 1e-3])
    assert calls[0][1] == pytest.approx([0.05, 0.2, 0.01, 0.05])


def test_r32_sigma_audit_describe_dropped_and_empty_cross(monkeypatch):
    monkeypatch.setattr(
        sa,
        "fit_curve",
        lambda curve: {
            "psiMax": 0.5,
            "log10InitialFraction": -3.0,
            "baselineOd": 0.1,
            "scaleOd": 0.8,
            "rmse": 0.01,
            "points": len(curve["times"]),
        },
    )
    times = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    good_values = [0.1, 0.101, 0.099, 0.1, 0.102, 0.9]
    curves = [
        {
            "unit": f"U{index}",
            "round": "R1",
            "condition": "C1",
            "times": list(times),
            "values": list(good_values),
        }
        for index in range(3)
    ]
    curves.append(
        {
            "unit": "U3",
            "round": "R1",
            "condition": "C1",
            "times": list(times),
            "values": [0.1] * 6,
        }
    )
    described = sa.describe("demo", curves, sa.Xoshiro128SS(1))
    assert described["datasetId"] == "demo"
    assert described["curveCount"] == 4
    assert described["rounds"] == ["R1"]
    assert described["conditions"] == ["C1"]
    assert described["readNoise"]["curvesUsed"] == 3
    assert described["readNoise"]["curvesDropped"] == 1
    assert described["readNoise"]["censoredFraction"] == 0.0
    assert described["readNoise"]["censoredBranch"] is False
    assert described["readNoise"]["quartiles"] is None
    assert described["replicateCrossCheck"]["groups"] == []
    assert described["replicateCrossCheck"]["median"]["median"] is None
    assert described["mismatchResidual"]["pooledRmse"] == pytest.approx(0.01)
    assert len(described["mismatchResidual"]["quartiles"]) == 3
    assert len(described["perCurve"]) == 4
    assert described["perCurve"][3]["readNoiseSd"] is None
    assert described["perCurve"][0]["readNoiseSd"] is not None


def test_r32_sigma_audit_describe_empty_read_noise(monkeypatch):
    monkeypatch.setattr(
        sa,
        "fit_curve",
        lambda curve: {
            "psiMax": 0.5,
            "log10InitialFraction": -3.0,
            "baselineOd": 0.1,
            "scaleOd": 0.8,
            "rmse": 0.01,
            "points": len(curve["times"]),
        },
    )
    times = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    flat_curves = [
        {
            "unit": f"U{index}",
            "round": "R1",
            "condition": "C1",
            "times": list(times),
            "values": [0.1] * 6,
        }
        for index in range(4)
    ]
    described = sa.describe("flat", flat_curves, sa.Xoshiro128SS(2))
    assert described["readNoise"]["curvesUsed"] == 0
    assert described["readNoise"]["curvesDropped"] == 4
    assert described["readNoise"]["censoredFraction"] == 1.0
    assert described["readNoise"]["censoredBranch"] is True
    assert described["readNoise"]["median"]["median"] is None
    assert described["readNoise"]["quartiles"] is None
    assert described["readNoise"]["maximum"] is None
    assert described["replicateCrossCheck"]["groups"] == []
    assert described["mismatchResidual"]["minimum"] == pytest.approx(0.01)
    assert described["mismatchResidual"]["maximum"] == pytest.approx(0.01)
    assert described["mismatchResidual"]["pooledRmse"] == pytest.approx(0.01)

    zero_curves = [
        {
            "unit": f"Z{index}",
            "round": "R1",
            "condition": "C1",
            "times": list(times),
            "values": [0.1, 0.1, 0.1, 0.1, 0.1, 0.9],
        }
        for index in range(4)
    ]
    zero_described = sa.describe("zero", zero_curves, sa.Xoshiro128SS(3))
    assert zero_described["readNoise"]["curvesUsed"] == 4
    assert zero_described["readNoise"]["zeroSdCurves"] == 4
    assert zero_described["readNoise"]["censoredFraction"] == 1.0
    assert zero_described["readNoise"]["censoredBranch"] is True
    assert zero_described["readNoise"]["quartiles"] == [0.0, 0.0, 0.0]
    assert zero_described["readNoise"]["maximum"] == 0.0
    assert len(zero_described["replicateCrossCheck"]["groups"]) == 1
    assert zero_described["replicateCrossCheck"]["groups"][0]["medianCrossCurveSd"] == 0.0
    assert zero_described["replicateCrossCheck"]["median"]["median"] == 0.0


def test_r32_sigma_audit_build_pooled_and_ratio_branches(monkeypatch):
    monkeypatch.setattr(sa, "runtime_stamp", lambda: {"python": "test"})
    monkeypatch.setattr(sa, "load_curves", lambda name: [])

    def fake_describe(name, curves, rng):
        return {
            "datasetId": name,
            "perCurve": [
                {"readNoiseSd": 0.001, "mismatchRmse": 0.01},
                {"readNoiseSd": 0.002, "mismatchRmse": 0.02},
                {"readNoiseSd": 0.0, "mismatchRmse": 0.03},
                {"readNoiseSd": None, "mismatchRmse": 0.04},
            ],
            "replicateCrossCheck": {"groups": [{"medianCrossCurveSd": 0.003}]},
        }

    monkeypatch.setattr(sa, "describe", fake_describe)
    document = sa.build()
    assert document["kind"] == "ecolab.accuracy-sigma-audit"
    assert document["schemaVersion"] == "1.0.0"
    assert set(document["datasets"]) == {
        "figshare-cond00003-replicates-v1",
        "figshare-cond00007-cross-round-v1",
        "figshare-cross-condition-panel-v1",
    }
    summary = document["summary"]
    assert summary["pooledCurveCount"] == 9
    assert summary["censoredFraction"] == pytest.approx(1.0 / 3.0)
    assert summary["censoredBranchApplied"] is True
    assert summary["readNoiseLowerBound"] == pytest.approx(0.001)
    assert summary["readNoiseUpperBound"] == pytest.approx(0.003)
    assert summary["mismatchResidualMedian"] == pytest.approx(0.025)
    assert len(summary["mismatchResidualQuartiles"]) == 3
    assert summary["ratioUpperToLower"] == pytest.approx(3.0)
    assert document["applied"] is False

    def zero_describe(name, curves, rng):
        return {
            "datasetId": name,
            "perCurve": [
                {"readNoiseSd": 0.0, "mismatchRmse": 0.01}
                for _ in range(4)
            ],
            "replicateCrossCheck": {"groups": [{"medianCrossCurveSd": 0.003}]},
        }

    monkeypatch.setattr(sa, "describe", zero_describe)
    zero_document = sa.build()
    zero_summary = zero_document["summary"]
    assert zero_summary["pooledCurveCount"] == 12
    assert zero_summary["censoredFraction"] == 1.0
    assert zero_summary["censoredBranchApplied"] is True
    assert zero_summary["readNoiseLowerBound"] == 0.0
    assert zero_summary["ratioUpperToLower"] is None


def test_r32_sigma_audit_main_and_json_out(monkeypatch, tmp_path, capsys):
    document = {
        "summary": {
            "readNoiseLowerBound": 0.001,
            "readNoiseUpperBound": 0.002,
            "censoredFraction": 0.5,
            "mismatchResidualMedian": 0.01,
            "mismatchResidualQuartiles": [0.005, 0.01, 0.02],
        },
        "datasets": {
            "demo": {
                "curveCount": 4,
                "readNoise": {"median": {"median": 0.001}},
                "replicateCrossCheck": {"median": {"median": 0.002}},
                "mismatchResidual": {"median": {"median": 0.01}},
            }
        },
    }
    root = tmp_path / "root"
    root.mkdir()
    monkeypatch.setattr(sa, "build", lambda: document)
    monkeypatch.setattr(sa, "ROOT", root)
    monkeypatch.setattr(sa, "OUT", root / "out.json")
    calls = []

    def fake_check_frozen(path, produced):
        calls.append((path, produced))
        return 0 if len(calls) == 1 else 1

    monkeypatch.setattr(sa, "check_frozen", fake_check_frozen)
    monkeypatch.setattr(sys, "argv", ["sigma_audit.py"])
    sa.main()
    assert (root / "out.json").exists()
    assert json.loads((root / "out.json").read_text(encoding="utf-8")) == document
    output = capsys.readouterr().out
    assert "read noise: lower 0.001000 upper 0.002000 (censored 50.0%)" in output
    assert "mismatch residual: median 0.010000" in output
    assert "demo: curves 4 read median 0.001 cross 0.002000 misfit 0.010000" in output
    assert "wrote out.json" in output

    outside = tmp_path / "outside.json"
    monkeypatch.setattr(sys, "argv", ["sigma_audit.py", "--json-out", str(outside)])
    sa.main()
    assert outside.exists()
    output = capsys.readouterr().out
    assert f"wrote {outside}" in output

    monkeypatch.setattr(sys, "argv", ["sigma_audit.py", "--check"])
    with pytest.raises(SystemExit) as first:
        sa.main()
    assert first.value.code == 0
    with pytest.raises(SystemExit) as second:
        sa.main()
    assert second.value.code == 1
    assert calls == [(sa.OUT, document), (sa.OUT, document)]


def test_r32_sigma_audit_main_entry_guard(monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "argv", ["sigma_audit.py", "--help"])
    with pytest.raises(SystemExit) as excinfo:
        runpy.run_path(str(sa.__file__), run_name="__main__")
    assert excinfo.value.code == 0
