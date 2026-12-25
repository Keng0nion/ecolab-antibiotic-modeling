"""R24 tests for the N0, sigma and bridging modules in validation/accuracy.

Covers shared_n0, partial_pooling_n0, sigma_audit, bridging_correction,
n0_information and n0_information_v2 with synthetic small inputs and
monkeypatched optimisers. No implementation code is changed.
"""

from __future__ import annotations

import json
import math
import sys

import pytest

from validation.accuracy import bridging_correction as bc
from validation.accuracy import n0_information as n0i
from validation.accuracy import n0_information_v2 as n0v2
from validation.accuracy import partial_pooling_n0 as pp
from validation.accuracy import shared_n0 as sn
from validation.accuracy import sigma_audit as sa


def _curve(times, values, unit="U1", round_id="Round01", condition="C1"):
    return {"unit": unit, "round": round_id, "condition": condition,
            "times": list(times), "values": list(values)}


def _logistic_curve(times, base=0.1, amp=0.8, rate=1.2, mid=1.5):
    return [base + amp / (1.0 + math.exp(-rate * (t - mid))) for t in times]


# ---------------------------------------------------------------------------
# shared_n0
# ---------------------------------------------------------------------------
def test_r24_shared_n0_sse_cache_profile_interval(monkeypatch):
    curve = _curve([0.0, 1.0, 2.0, 3.0], _logistic_curve([0.0, 1.0, 2.0, 3.0]))
    assert sn.sse_at_psi(curve, 0.5, 1e-4) >= 0.0

    calls = []

    def fake_fit_curve(c, log10_n0):
        calls.append(log10_n0)
        return {"sse": (log10_n0 - 4.0) ** 2}

    monkeypatch.setattr(sn, "fit_curve", fake_fit_curve)
    cache = {}
    assert sn.total_sse([curve], 4.0, cache) == 0.0
    assert sn.total_sse([curve], 4.0, cache) == 0.0
    assert len(calls) == 1
    assert sn.total_sse([curve], 4.5) == pytest.approx(0.25)

    monkeypatch.setattr(sn, "LOG10_N0_GRID", [3.0, 4.0, 5.0])
    profile = sn.profile_log10_n0([curve])
    assert profile["interiorMinimum"] is True
    assert profile["log10N0"] == pytest.approx(4.0, abs=0.1)
    assert len(profile["grid"]) == 3

    monkeypatch.setattr(sn, "LOG10_N0_GRID", [4.0])
    single = sn.profile_log10_n0([curve])
    assert single["interiorMinimum"] is False
    assert single["log10N0"] == 4.0

    def quadratic(curves, value, cache=None):
        return (value - 4.0) ** 2

    monkeypatch.setattr(sn, "total_sse", quadratic)
    interval = sn.profile_interval([curve], 4.0, 0.0, 1.0)
    assert interval["low"] == pytest.approx(3.0, abs=0.05)
    assert interval["high"] == pytest.approx(5.0, abs=0.05)
    assert interval["widthDecades"] == pytest.approx(2.0, abs=0.1)

    monkeypatch.setattr(sn, "total_sse", lambda curves, value, cache=None: 0.0)
    wide = sn.profile_interval([curve], 4.0, 0.0, 1.0)
    assert wide["low"] == pytest.approx(-4.0)
    assert wide["high"] == pytest.approx(12.0)


def test_r24_shared_n0_load_curves_and_residuals(monkeypatch, tmp_path):
    document = {
        "observations": [
            {"independentUnitId": "U1", "roundId": "Round01", "timeHours": 1.0, "value": 0.4},
            {"independentUnitId": "U1", "roundId": "Round01", "timeHours": 0.0, "value": 0.1},
            {"independentUnitId": "U2", "roundId": "Round01", "timeHours": 0.0, "value": 0.2},
        ]
    }
    path = tmp_path / "data.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(sn, "DATASET", path)
    curves = sn.load_curves()
    assert len(curves) == 2
    assert curves[0]["times"] == [0.0, 1.0]
    assert curves[0]["values"] == [0.1, 0.4]
    assert curves[1]["times"] == [0.0]

    fits = [{"psi": 0.5, "f0": 1e-4, "baseline": 0.1, "scale": 0.8}]
    assert sn.per_curve_residual_rmse([curves[0]], fits) >= 0.0
    assert math.isnan(sn.per_curve_residual_rmse([], []))


def test_r24_shared_n0_main(monkeypatch, tmp_path):
    times = [0.0, 1.0, 2.0, 3.0]
    curves = []
    for i in range(12):
        curves.append(_curve(times, _logistic_curve(times, base=0.1 + 0.001 * i), unit=f"U{i:02d}", round_id="Round04"))
    for i in range(2):
        curves.append(_curve(times, _logistic_curve(times), unit=f"R1{i}", round_id="Round01"))
        curves.append(_curve(times, _logistic_curve(times), unit=f"R3{i}", round_id="Round03"))
    monkeypatch.setattr(sn, "load_curves", lambda: curves)
    monkeypatch.setattr(sn, "LOG10_N0_GRID", [3.0, 4.0, 5.0])
    real_golden = sn.golden_section
    monkeypatch.setattr(
        sn, "golden_section",
        lambda objective, low, high, iterations=60: real_golden(objective, low, high, iterations=2),
    )
    monkeypatch.setattr(sn, "ROOT", tmp_path)
    monkeypatch.setattr(sn, "DATASET", tmp_path / "data.json")
    monkeypatch.setattr(sn, "OUT", tmp_path / "out.json")
    monkeypatch.setattr(sys, "argv", ["shared_n0.py"])
    assert sn.main() == 0
    payload = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.accuracy-shared-n0"
    assert payload["data"]["curves"] == 16
    assert set(payload["m1"]["byRound"]) == {"Round01", "Round03", "Round04"}
    assert "reading" in payload

    monkeypatch.setattr(sys, "argv", ["shared_n0.py", "--check"])
    assert sn.main() == 0
    (tmp_path / "out.json").write_text("{}", encoding="utf-8")
    assert sn.main() == 1


# ---------------------------------------------------------------------------
# partial_pooling_n0
# ---------------------------------------------------------------------------
def _rounds():
    times = [0.0, 1.0, 2.0, 3.0]
    rounds = {}
    for ri, rid in enumerate(pp.ROUNDS):
        curves = {}
        for ui in range(2):
            curves[f"U{ri}{ui}"] = {t: v for t, v in zip(times, _logistic_curve(times, base=0.1 + 0.01 * ui))}
        rounds[rid] = {
            "times": times,
            "values": _logistic_curve(times),
            "curveCount": 2,
            "curves": curves,
        }
    return rounds


def test_r24_pp_load_rounds_and_fit_round(monkeypatch, tmp_path):
    document = {
        "observations": [
            {"roundId": "Round01", "independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
            {"roundId": "Round01", "independentUnitId": "U1", "timeHours": 1.0, "value": 0.5},
            {"roundId": "Round01", "independentUnitId": "U2", "timeHours": 0.0, "value": 0.2},
        ]
    }
    path = tmp_path / "data.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(pp, "DATASET", path)
    rounds = pp.load_rounds()
    assert rounds["Round01"]["curveCount"] == 2
    assert rounds["Round01"]["times"] == [0.0, 1.0]
    assert rounds["Round01"]["values"] == [pytest.approx(0.15), pytest.approx(0.5)]

    round_data = _rounds()["Round01"]
    sse, baseline, scale = pp.sse_at(round_data, 0.5, 4.0)
    assert sse >= 0.0 and math.isfinite(baseline) and math.isfinite(scale)

    real_golden = pp.golden_section
    monkeypatch.setattr(
        pp, "golden_section",
        lambda objective, low, high, iterations=60: real_golden(objective, low, high, iterations=2),
    )
    fit0 = pp.fit_round(round_data, 4.0, 0.0, 0.01)
    assert fit0["log10N0"] == 4.0
    assert fit0["penalised"] == fit0["sse"]

    real_nm = pp.nelder_mead
    monkeypatch.setattr(
        pp, "nelder_mead",
        lambda objective, start, steps, max_iterations=4000: real_nm(objective, start, steps, max_iterations=5),
    )
    fit1 = pp.fit_round(round_data, 4.0, 0.1, 0.01, start={"psi": 0.5, "log10N0": 4.0})
    assert 0.10 <= fit1["psi"] <= 1.80
    assert 1.0 <= fit1["log10N0"] <= 9.0
    assert fit1["penalised"] >= fit1["sse"]


def test_r24_pp_fit_all_and_validation(monkeypatch):
    rounds = _rounds()
    real_golden = pp.golden_section
    real_nm = pp.nelder_mead
    monkeypatch.setattr(
        pp, "golden_section",
        lambda objective, low, high, iterations=60: real_golden(objective, low, high, iterations=2),
    )
    monkeypatch.setattr(
        pp, "nelder_mead",
        lambda objective, start, steps, max_iterations=4000: real_nm(objective, start, steps, max_iterations=4),
    )
    shared = pp.fit_all(rounds, 0.0, 0.01)
    assert shared["tau"] == 0.0
    assert set(shared["rounds"]) == set(pp.ROUNDS)
    assert shared["psiSd"] is not None

    partial = pp.fit_all(rounds, 0.1, 0.01)
    assert partial["tau"] == 0.1
    assert partial["totalSse"] >= 0.0

    single = pp.fit_all(rounds, 0.0, 0.01, rounds_used=(pp.ROUNDS[0],))
    assert single["psiSd"] is None

    fit = {"psi": 0.5, "log10N0": 4.0, "baseline": 0.1, "scale": 0.8}
    predicted = pp.predict_curve(rounds[pp.ROUNDS[0]], fit)
    assert len(predicted) == 4
    assert pp.rmse([1.0, 2.0], [1.0, 2.0]) == 0.0

    monkeypatch.setattr(pp, "fit_all", lambda r, tau, sigma, rounds_used=None: {"mu": 4.0})
    monkeypatch.setattr(pp, "fit_round", lambda rd, mu, tau, sigma, start=None: {
        "psi": 0.5, "psiLog10": 0.2, "log10N0": 4.0, "baseline": 0.1, "scale": 0.8,
        "sse": 0.01, "penalised": 0.01,
    })
    loro = pp.leave_one_round_out(rounds, 0.1, 0.01)
    assert set(loro["folds"]) == set(pp.ROUNDS)
    assert loro["meanRmse"] >= 0.0
    halves = pp.half_split_validation(rounds, 0.1, 0.01)
    assert set(halves["folds"]) == set(pp.ROUNDS)
    assert halves["meanRmse"] >= 0.0


def test_r24_pp_build_and_main(monkeypatch, tmp_path):
    rounds = _rounds()
    monkeypatch.setattr(pp, "load_rounds", lambda: rounds)
    audit = {"datasets": {"figshare-cond00007-cross-round-v1": {"mismatchResidual": {"pooledRmse": 0.01}}}}
    audit_path = tmp_path / "audit.json"
    audit_path.write_text(json.dumps(audit), encoding="utf-8")
    monkeypatch.setattr(pp, "SIGMA_AUDIT", audit_path)
    monkeypatch.setattr(pp, "TAU_GRID", (0.0, math.inf))
    monkeypatch.setattr(pp, "runtime_stamp", lambda: {"python": "test"})
    monkeypatch.setattr(pp, "fit_all", lambda r, tau, sigma, rounds_used=None: {
        "mu": 4.0, "tau": None if math.isinf(tau) else tau,
        "rounds": {rid: {"psiLog10": 0.2, "log10N0": 4.0, "sse": 0.01} for rid in pp.ROUNDS},
        "totalSse": 0.03, "psiSd": 0.1, "roundsUsed": list(pp.ROUNDS),
    })
    monkeypatch.setattr(pp, "fit_round", lambda rd, mu, tau, sigma, start=None: {
        "psi": 0.5, "psiLog10": 0.2, "log10N0": 4.0, "baseline": 0.1, "scale": 0.8,
        "sse": 0.01, "penalised": 0.01,
    })
    monkeypatch.setattr(pp, "leave_one_round_out", lambda r, tau, sigma: {"folds": {}, "meanRmse": 0.1})
    monkeypatch.setattr(pp, "half_split_validation", lambda r, tau, sigma: {"folds": {}, "meanRmse": 0.1})
    document = pp.build()
    assert document["kind"] == "ecolab.accuracy-partial-pooling-n0"
    assert set(document["fullData"]) == {"0", "inf"}
    assert document["leaveOneRoundOut"]["bestTau"] in ("0", "inf")
    assert document["halfSplitValidation"]["gainVsNoSharing"] == pytest.approx(0.0)

    monkeypatch.setattr(pp, "ROOT", tmp_path)
    monkeypatch.setattr(pp, "OUT", tmp_path / "out.json")
    monkeypatch.setattr(pp, "check_frozen", lambda path, doc: 0)
    monkeypatch.setattr(sys, "argv", ["partial_pooling_n0.py"])
    pp.main()
    assert (tmp_path / "out.json").exists()
    monkeypatch.setattr(sys, "argv", ["partial_pooling_n0.py", "--check"])
    with pytest.raises(SystemExit) as excinfo:
        pp.main()
    assert excinfo.value.code == 0


# ---------------------------------------------------------------------------
# sigma_audit
# ---------------------------------------------------------------------------
def test_r24_sigma_audit_load_fit_and_describe(monkeypatch, tmp_path):
    dataset = tmp_path / "demo"
    dataset.mkdir()
    document = {
        "metadata": {"conditionId": "C1"},
        "observations": [
            {"roundId": "R1", "independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
            {"roundId": "R1", "independentUnitId": "U1", "timeHours": 1.0, "value": 0.2},
        ],
    }
    (dataset / "demo.json").write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(sa, "DATASETS", tmp_path)
    curves = sa.load_curves("demo")
    assert len(curves) == 1
    assert curves[0]["times"] == [0.0, 1.0]

    real_nm = sa.nelder_mead
    monkeypatch.setattr(
        sa, "nelder_mead",
        lambda objective, start, steps, max_iterations=4000: real_nm(objective, start, steps, max_iterations=5),
    )
    times = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5]
    curve = _curve(times, _logistic_curve(times))
    fit = sa.fit_curve(curve)
    assert fit["points"] == 6
    assert fit["rmse"] >= 0.0
    assert set(fit) == {"psiMax", "log10InitialFraction", "baselineOd", "scaleOd", "rmse", "points"}

    monkeypatch.setattr(sa, "n0_information", type("Stub", (), {"sse": staticmethod(lambda p, pts: (_ for _ in ()).throw(ValueError("bad")))}))
    guarded = sa.fit_curve(curve)
    assert guarded["rmse"] == float("inf")

    monkeypatch.setattr(sa, "fit_curve", lambda c: {
        "psiMax": 0.5, "log10InitialFraction": -3.0, "baselineOd": 0.1, "scaleOd": 0.8,
        "rmse": 0.01, "points": 6,
    })
    lag_times = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0]
    lag_values = [0.100, 0.101, 0.100, 0.102, 0.101, 0.100, 0.900]
    curves = [_curve(lag_times, lag_values, unit=f"U{i}", round_id="R1", condition="C1") for i in range(4)]
    described = sa.describe("demo", curves, sa.Xoshiro128SS(1))
    assert described["datasetId"] == "demo"
    assert described["curveCount"] == 4
    assert described["readNoise"]["curvesUsed"] == 4
    assert described["mismatchResidual"]["pooledRmse"] == pytest.approx(0.01)
    assert len(described["perCurve"]) == 4
    assert described["replicateCrossCheck"]["groups"]


def test_r24_sigma_audit_build_and_main(monkeypatch, tmp_path):
    monkeypatch.setattr(sa, "runtime_stamp", lambda: {"python": "test"})
    monkeypatch.setattr(sa, "load_curves", lambda name: [_curve([0.0, 1.0], [0.1, 0.2])])

    def fake_describe(name, curves, rng):
        return {
            "datasetId": name,
            "perCurve": [{"readNoiseSd": 0.001, "mismatchRmse": 0.01} for _ in range(4)],
            "replicateCrossCheck": {"groups": [{"medianCrossCurveSd": 0.002}]},
        }

    monkeypatch.setattr(sa, "describe", fake_describe)
    document = sa.build()
    assert document["kind"] == "ecolab.accuracy-sigma-audit"
    assert document["summary"]["pooledCurveCount"] == 12
    assert document["summary"]["readNoiseLowerBound"] == pytest.approx(0.001)
    assert document["summary"]["readNoiseUpperBound"] == pytest.approx(0.002)

    monkeypatch.setattr(sa, "ROOT", tmp_path)
    monkeypatch.setattr(sa, "OUT", tmp_path / "out.json")
    monkeypatch.setattr(sa, "check_frozen", lambda path, doc: 0)
    minimal = {
        "summary": {
            "readNoiseLowerBound": 0.001, "readNoiseUpperBound": 0.002, "censoredFraction": 0.5,
            "mismatchResidualMedian": 0.01, "mismatchResidualQuartiles": [0.005, 0.01, 0.02],
        },
        "datasets": {"demo": {
            "curveCount": 4,
            "readNoise": {"median": {"median": 0.001}},
            "replicateCrossCheck": {"median": {"median": 0.002}},
            "mismatchResidual": {"median": {"median": 0.01}},
        }},
    }
    monkeypatch.setattr(sa, "build", lambda: minimal)
    monkeypatch.setattr(sys, "argv", ["sigma_audit.py"])
    sa.main()
    assert (tmp_path / "out.json").exists()
    monkeypatch.setattr(sys, "argv", ["sigma_audit.py", "--check"])
    with pytest.raises(SystemExit) as excinfo:
        sa.main()
    assert excinfo.value.code == 0


# ---------------------------------------------------------------------------
# bridging_correction
# ---------------------------------------------------------------------------
def _bridge_curves():
    curves = []
    for ci in range(10):
        condition = f"C{ci}"
        for round_id, offset in (("R03", 0.0), ("R04", 0.05 + 0.01 * ci)):
            for ui in range(2):
                curves.append({
                    "label": f"Curve{ci}{round_id}{ui}",
                    "round": round_id,
                    "condition": condition,
                    "K": 1.0 + 0.01 * ci,
                    "r": 0.4 + 0.01 * ci + offset + 0.001 * ui,
                    "K_info": 0,
                    "r_info": 0,
                })
    return curves


def test_r24_bridging_load_and_helpers(monkeypatch):
    header = ["Label", "Assay ID", "Condition ID", "K", "r", "K_info", "r_info"]
    rows = [
        header,
        ["Curve1", "Round03_0001", "C1", 1.0, 0.4, 0, 0],
        ["legend", "Round03_0002", "C2", 1.0, 0.5, 0, 0],
    ]
    monkeypatch.setattr(bc, "read_first_sheet", lambda path: rows)
    curves = bc.load_curves()
    assert len(curves) == 1
    assert curves[0]["round"] == "R03"
    assert curves[0]["condition"] == "C1"

    monkeypatch.setattr(bc, "read_first_sheet", lambda path: [["Label", "Assay ID"]])
    with pytest.raises(SystemExit):
        bc.load_curves()

    assert math.isnan(bc.rmse([]))
    assert bc.rmse([3.0, 4.0]) == pytest.approx(math.sqrt(12.5))
    values = {("C1", "R03"): 0.4, ("C1", "R04"): 0.5, ("C2", "R03"): 0.6, ("C2", "R04"): 0.7}
    pairs = bc.bridge_pairs(values, "R03", "R04")
    assert pairs == [("C1", 0.4, 0.5), ("C2", 0.6, 0.7)]

    curves = _bridge_curves()
    floor = bc.noise_floor(curves, pairs, "R03", "R04")
    assert floor["available"] is True
    assert floor["bridges"] == 2
    assert floor["typicalShiftStandardError"] > 0.0
    empty = bc.noise_floor([], [], "R03", "R04")
    assert empty["available"] is False


def test_r24_bridging_main(monkeypatch, tmp_path):
    curves = _bridge_curves()
    monkeypatch.setattr(bc, "load_curves", lambda: curves)
    monkeypatch.setattr(bc, "ROOT", tmp_path)
    structure = tmp_path / "structure.json"
    structure.write_text(json.dumps({"crossRound": {"pairwiseOverlap": {"R03-R04": 10}}}), encoding="utf-8")
    monkeypatch.setattr(bc, "STRUCTURE", structure)
    workbook = tmp_path / "data" / "raw" / "book.xlsx"
    workbook.parent.mkdir(parents=True)
    workbook.write_bytes(b"fake")
    monkeypatch.setattr(bc, "WORKBOOK", workbook)
    monkeypatch.setattr(bc, "OUT", tmp_path / "out.json")
    monkeypatch.setattr(sys, "argv", ["bridging_correction.py"])
    assert bc.main() == 0
    payload = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.accuracy-bridging-correction"
    assert "r:R03-R04" in payload["results"]
    assert payload["results"]["r:R03-R04"]["observedBridgeCount"] == 10
    assert payload["results"]["r:R03-R04"]["transferAllowed"] is True
    assert "postHocNoiseFloor" in payload["results"]["r:R03-R04"]

    monkeypatch.setattr(sys, "argv", ["bridging_correction.py", "--check"])
    assert bc.main() == 0
    (tmp_path / "out.json").write_text("{}", encoding="utf-8")
    assert bc.main() == 1


# ---------------------------------------------------------------------------
# n0_information
# ---------------------------------------------------------------------------
def test_r24_n0_information_fit_load_and_errors(monkeypatch, tmp_path):
    points = [(t, 0.1 + 0.8 / (1.0 + math.exp(-1.2 * (t - 1.5)))) for t in [0.0, 1.0, 2.0, 3.0, 4.0]]
    real_nm = n0i.nelder_mead
    monkeypatch.setattr(
        n0i, "nelder_mead",
        lambda objective, start, steps, max_iterations=4000: real_nm(objective, start, steps, max_iterations=5),
    )
    params, value = n0i.fit(points)
    assert len(params) == 4
    assert value >= 0.0
    fixed_params, fixed_value = n0i.fit(points, fixed_psi=0.4)
    assert fixed_params[0] == 0.4
    assert fixed_value >= 0.0

    errors, inverse = n0i.standard_errors([[1.0, 0.0], [0.0, 1.0]])
    assert errors == [1.0, 1.0]
    assert inverse == [[1.0, 0.0], [0.0, 1.0]]
    assert n0i.standard_errors([[0.0, 0.0], [0.0, 0.0]]) == (None, None)

    document = {
        "observations": [
            {"roundId": "Round04", "independentUnitId": "U1", "timeHours": 0.0, "value": 0.1},
            {"roundId": "Round04", "independentUnitId": "U1", "timeHours": 1.0, "value": 0.5},
            {"roundId": "Round04", "independentUnitId": "U2", "timeHours": 0.0, "value": 0.2},
            {"roundId": "Round04", "independentUnitId": "U2", "timeHours": 1.0, "value": 0.6},
            {"roundId": "Round03", "independentUnitId": "U3", "timeHours": 0.0, "value": 9.0},
        ]
    }
    path = tmp_path / "cross.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    monkeypatch.setattr(n0i, "CROSS_ROUND", path)
    mean_curve, sd_curve, count = n0i.load_mean_curve("Round04")
    assert count == 2
    assert mean_curve == [(0.0, pytest.approx(0.15)), (1.0, pytest.approx(0.55))]
    assert len(sd_curve) == 2

    monkeypatch.setattr(n0i, "information", lambda points, parameters, sigma_od: [[0.0] * 4 for _ in range(4)])
    with pytest.raises(SystemExit):
        n0i.analyse(points, [0.4, -3.0, 0.1, 0.8], "singular")


def test_r24_n0_information_main(monkeypatch, tmp_path):
    times = [0.5 * i for i in range(24)]
    mean_curve = [(t, 0.1 + 0.8 / (1.0 + math.exp(-0.8 * (t - 6.0)))) for t in times]
    monkeypatch.setattr(n0i, "load_mean_curve", lambda round_id="Round04": (mean_curve, [0.01] * len(times), 3))
    monkeypatch.setattr(n0i, "fit", lambda points, fixed_psi=None: (
        [0.4 if fixed_psi is None else fixed_psi, -3.0, 0.1, 0.8], 0.001
    ))
    out = tmp_path / "out.json"
    monkeypatch.setattr(sys, "argv", ["n0_information.py", "--json-out", str(out)])
    n0i.main()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["kind"] == "ecolab.accuracy-n0-information"
    assert payload["fit"]["curvesAveraged"] == 3
    assert "primary" in payload and "ridgeSensitivity" in payload
    assert "denseDesign" in payload and "modelAdequacy" in payload


# ---------------------------------------------------------------------------
# n0_information_v2
# ---------------------------------------------------------------------------
def test_r24_n0_v2_scenarios_run_arm_reconcile(monkeypatch, tmp_path):
    analysis = {
        "scenarios": {
            "0.3": {"sigmaLog10N0": 0.3, "psiStandardError": 0.1, "reductionFraction": 0.1, "equivalentFreeCurves": 1.2},
            "pinned": {"sigmaLog10N0": 0.0, "psiStandardError": 0.05, "reductionFraction": 0.5, "equivalentFreeCurves": 4.0},
        }
    }
    scenarios = n0v2.scenarios(analysis)
    assert set(scenarios) == {"0.3", "pinned"}
    assert scenarios["0.3"]["reductionFraction"] == 0.1

    times = [0.0, 1.0, 2.0, 3.0, 4.0]
    points = [(t, 0.1 + 0.8 / (1.0 + math.exp(-1.2 * (t - 1.5)))) for t in times]
    monkeypatch.setattr(n0v2.n0_information, "fit", lambda pts: ([0.4, -3.0, 0.1, 0.8], 0.001))
    arm = n0v2.run_arm({1: points, 2: points}, 0.01)
    assert set(arm) == {"1", "2"}
    assert arm["1"]["sigmaOfMean"] == pytest.approx(0.01)
    assert arm["2"]["sigmaOfMean"] == pytest.approx(0.01 / math.sqrt(2))
    assert "0.3" in arm["1"]["scenarios"]

    monkeypatch.setattr(n0v2.n0_information, "load_mean_curve", lambda round_id="Round04": (points, [0.01] * 5, 2))
    rec = n0v2.reconcile()
    assert set(rec) == {"asRegistered", "requested", "matches", "originalMatches"}
    assert rec["requested"]["sigma"] == n0v2.REQUESTED_SIGMA
    assert set(rec["matches"]) == set(n0v2.REQUESTED_REDUCTIONS)


def test_r24_n0_v2_build_and_main(monkeypatch, tmp_path):
    times = [0.0, 1.0, 2.0, 3.0, 4.0]
    points = [(t, 0.1 + 0.8 / (1.0 + math.exp(-1.2 * (t - 1.5)))) for t in times]
    monkeypatch.setattr(n0v2.n0_information, "load_mean_curve", lambda round_id="Round04": (points, [0.01] * 5, 2))
    monkeypatch.setattr(n0v2.n0_information, "fit", lambda pts: ([0.4, -3.0, 0.1, 0.8], 0.001))
    audit = {
        "summary": {"readNoiseUpperBound": 0.002},
        "datasets": {"figshare-cond00007-cross-round-v1": {"mismatchResidual": {"pooledRmse": 0.01}}},
    }
    audit_path = tmp_path / "audit.json"
    audit_path.write_text(json.dumps(audit), encoding="utf-8")
    monkeypatch.setattr(n0v2, "AUDIT", audit_path)
    cross = {
        "observations": [
            {"roundId": "Round04", "independentUnitId": "U1", "timeHours": t, "value": v}
            for t, v in points
        ] + [
            {"roundId": "Round04", "independentUnitId": "U2", "timeHours": t, "value": v + 0.01}
            for t, v in points
        ]
    }
    cross_path = tmp_path / "cross.json"
    cross_path.write_text(json.dumps(cross), encoding="utf-8")
    monkeypatch.setattr(n0v2.n0_information, "CROSS_ROUND", cross_path)
    monkeypatch.setattr(n0v2, "CURVE_COUNTS", (1, 2))
    document = n0v2.build()
    assert document["kind"] == "ecolab.accuracy-n0-information-v2"
    assert set(document["arms"]) == {"readNoise", "mismatch"}
    assert set(document["reductionByCurveCount"]["readNoise"]) == {"1", "2"}
    assert "reconciliation" in document

    monkeypatch.setattr(n0v2, "ROOT", tmp_path)
    monkeypatch.setattr(n0v2, "OUT", tmp_path / "out.json")
    minimal = {
        "reconciliation": {
            "requested": {"sigma": 0.014, "scenarios": {
                "0.3": {"reductionFraction": 0.1}, "0.1": {"reductionFraction": 0.2}, "0.05": {"reductionFraction": 0.3},
            }},
            "matches": {"0.3": True, "0.1": True, "0.05": True},
        },
        "reductionByCurveCount": {"readNoise": {"1": {"0.3": 0.1, "0.1": 0.2, "0.05": 0.3}}},
    }
    monkeypatch.setattr(n0v2, "build", lambda: minimal)
    monkeypatch.setattr(sys, "argv", ["n0_information_v2.py"])
    n0v2.main()
    assert (tmp_path / "out.json").exists()
    monkeypatch.setattr(sys, "argv", ["n0_information_v2.py", "--check"])
    n0v2.main()
    (tmp_path / "out.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        n0v2.main()
