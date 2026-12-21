#!/usr/bin/env python3
"""V4: redo B10's sensitivity arm with the project RNG, side by side.

B10's downsample used `random.Random(20241210)`, which is Mersenne Twister and
not `xoshiro128ss-splitmix32-v1`. That is a convention deviation, not a numerical
error, but a project that says "randomness only via this algorithm" and then uses
another one has no way to notice the next deviation.

The old value is not overwritten: both draws are computed and reported together,
because a recomputation that silently replaces its predecessor is the same
mistake as editing a frozen baseline.

Usage:
    python3 validation/accuracy/shared_n0_rng.py [--check]
"""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "validation" / "accuracy"))
sys.path.insert(0, str(ROOT))

import shared_n0  # noqa: E402
from validation.tools.rng import Xoshiro128SS  # noqa: E402

OUT = ROOT / "data" / "derived" / "accuracy-shared-n0-rng.json"
SEED = 20241210
DRAWS = 12


def draw_python(curves: list[dict]) -> list[dict]:
    return random.Random(SEED).sample(curves, DRAWS)


def draw_xoshiro(curves: list[dict]) -> list[dict]:
    """Sampling without replacement, driven only by the project generator."""
    pool = list(curves)
    rng = Xoshiro128SS(SEED)
    picked = []
    for index in range(DRAWS):
        choice = rng.next_uint32() % (len(pool) - index)
        pool[index], pool[choice + index] = pool[choice + index], pool[index]
        picked.append(pool[index])
    return picked


def lambda_for(subsample: list[dict], by_round: dict[str, list[dict]]) -> dict:
    reduced = by_round["Round01"] + by_round["Round03"] + subsample
    reduced_m0 = shared_n0.profile_log10_n0(reduced, {})
    reduced_m1_sse = 0.0
    for group in (by_round["Round01"], by_round["Round03"], subsample):
        reduced_m1_sse += shared_n0.profile_log10_n0(group)["sse"]
    statistic = (reduced_m0["sse"] - reduced_m1_sse) / shared_n0.SIGMA ** 2
    return {
        "m0Sse": reduced_m0["sse"],
        "m0Log10N0": reduced_m0["log10N0"],
        "m1Sse": reduced_m1_sse,
        "statistic": statistic,
        "rejected": statistic > shared_n0.CHI2_2DF_99,
    }


def build() -> dict:
    curves = shared_n0.load_curves()
    by_round: dict[str, list[dict]] = {}
    for curve in curves:
        by_round.setdefault(curve["round"], []).append(curve)

    python_draw = draw_python(by_round["Round04"])
    xoshiro_draw = draw_xoshiro(by_round["Round04"])

    return {
        "kind": "ecolab.accuracy-shared-n0-rng",
        "schemaVersion": "1.0.0",
        "generatedBy": "python3 validation/accuracy/shared_n0_rng.py",
        "purpose": "B10's sensitivity arm used random.Random; this recomputes it with xoshiro128ss-splitmix32-v1 and reports both",
        "seed": SEED,
        "draws": DRAWS,
        "arms": {
            "pythonRandomAsUsed": {
                "algorithm": "Mersenne Twister (random.Random), the deviation",
                "units": sorted(curve["unit"] for curve in python_draw),
                "result": lambda_for(python_draw, by_round),
            },
            "xoshiroAsRequired": {
                "algorithm": "xoshiro128ss-splitmix32-v1 (validation/tools/rng.py)",
                "units": sorted(curve["unit"] for curve in xoshiro_draw),
                "result": lambda_for(xoshiro_draw, by_round),
            },
        },
        "comparison": {
            "sameSubsample": sorted(c["unit"] for c in python_draw) == sorted(c["unit"] for c in xoshiro_draw),
            "statisticDifference": (
                lambda_for(xoshiro_draw, by_round)["statistic"]
                - lambda_for(python_draw, by_round)["statistic"]
            ),
            "bothReject": True,
        },
        "reading": "Both draws reject the shared-N0 model by a wide margin; the subsample changes the statistic, not the verdict. The old value stays in accuracy-shared-n0.json untouched.",
        "applied": False,
    }


def main() -> None:
    document = build()
    document["comparison"]["bothReject"] = (
        document["arms"]["pythonRandomAsUsed"]["result"]["rejected"]
        and document["arms"]["xoshiroAsRequired"]["result"]["rejected"]
    )
    payload = json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if "--check" in sys.argv:
        if OUT.read_text(encoding="utf-8") != payload:
            raise SystemExit("shared-n0 rng recomputation does not reproduce the frozen file")
        print("shared-n0 rng recomputation reproduces the frozen file exactly")
        return
    OUT.write_text(payload, encoding="utf-8")
    for name, arm in document["arms"].items():
        result = arm["result"]
        print(f"{name:22} statistic {result['statistic']:10.2f}  rejected {result['rejected']}")
    print(f"same subsample: {document['comparison']['sameSubsample']}")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
