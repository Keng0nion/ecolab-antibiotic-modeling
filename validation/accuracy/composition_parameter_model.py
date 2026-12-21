#!/usr/bin/env python3
"""Composition to growth parameters, zero-shot (B11).

Implements docs/composition-model-design.md and nothing else. The protocol was
committed before this file existed.

Three grouped cross-validation schemes, all reported:

  (a) leave-condition-out, 5 grouped folds      - reference, interpolation
  (b) leave-round-out, 7 folds                  - primary, extrapolation
  (c) leave-one-component-out, 44 folds         - primary, zero-shot along one axis

Three models: the training mean, ridge with an inner-CV alpha, and a gradient
boosted tree with fixed hyperparameters.

Pure standard library. numpy is not installed here and the protocol forbids
adding it, so the linear algebra and the trees are written out.

Usage:
    python3 validation/accuracy/composition_parameter_model.py            # write results
    python3 validation/accuracy/composition_parameter_model.py --check    # compare only
    python3 validation/accuracy/composition_parameter_model.py --quick    # mean+ridge only
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from validation.tools.xlsx_table import read_first_sheet  # noqa: E402

RAW = ROOT / "data" / "raw" / "figshare-bw25113-growth-v1"
EVALUATION = RAW / "BW25113_GrowthDataEvaluation.xlsx"
COMPOSITION = RAW / "BW25113_Medium composition.xlsx"
STRUCTURE = ROOT / "data" / "derived" / "accuracy-deposit-structure.json"
OUT = ROOT / "validation" / "results" / "composition-parameter-model.json"

# ---- pre-registered constants ------------------------------------------
ZERO_LOG10 = -7.0  # one decade below the smallest observed concentration (1e-6 mM)
FOLDS_CONDITION = 5
RIDGE_ALPHAS = (0.01, 0.1, 1.0, 10.0, 100.0)
GBDT_ROUNDS = 150
GBDT_DEPTH = 3
GBDT_RATE = 0.1
GBDT_THRESHOLDS = 8  # quantile candidates per feature
PASS_RATIO = 0.5
CLEARLY_BETTER = 0.25

# Standard 1x M9, in mM, for the coverage check only. Sources differ on the
# exact recipe; these are the common values and the check is reported as a
# nearest-condition distance rather than a binary "covered" claim.
M9_REFERENCE = {
    "Na2HPO4": 33.7,
    "KH2PO4": 22.0,
    "NaCl": 8.56,
    "NH4Cl": 18.7,
    "MgSO4": 2.0,
    "CaCl2": 0.1,
    "Glucose": 20.0,
}


# --------------------------------------------------------------------------
# data
# --------------------------------------------------------------------------
def load_targets() -> dict[str, dict]:
    """condition -> {r, K, round, reliableR curves, reliableK curves}."""
    rows = read_first_sheet(EVALUATION)
    header = [None if name is None else str(name).strip() for name in rows[0]]
    index = {name: position for position, name in enumerate(header)}
    needed = ["Label", "Assay ID", "Condition ID", "K", "r", "K_info", "r_info"]
    for name in needed:
        if name not in index:
            raise SystemExit(f"{EVALUATION.name} has no {name!r} column")

    buckets: dict[str, dict] = {}
    for row in rows[1:]:
        label = row[index["Label"]]
        if not isinstance(label, str) or not label.startswith("Curve"):
            continue
        condition = row[index["Condition ID"]]
        entry = buckets.setdefault(
            condition, {"r": [], "K": [], "rounds": set()}
        )
        entry["rounds"].add(row[index["Assay ID"]].split("_")[0].replace("Round", "R"))
        r = row[index["r"]]
        k = row[index["K"]]
        if row[index["r_info"]] == 0 and isinstance(r, (int, float)) and r > 0:
            entry["r"].append(float(r))
        if row[index["K_info"]] == 0 and isinstance(k, (int, float)) and k > 0:
            entry["K"].append(float(k))

    targets = {}
    for condition, entry in buckets.items():
        if not entry["r"]:
            continue  # not a reliable condition
        targets[condition] = {
            "r": statistics.fmean(entry["r"]),
            "K": statistics.fmean(entry["K"]) if entry["K"] else None,
            "reliableR": len(entry["r"]),
            "reliableK": len(entry["K"]),
            # A condition can span rounds; keep the first for fold purposes.
            "round": sorted(entry["rounds"])[0],
            "rounds": sorted(entry["rounds"]),
        }
    return targets


def load_composition() -> tuple[list[str], dict[str, list[float]]]:
    rows = read_first_sheet(COMPOSITION)
    header = [
        "" if name is None else " ".join(str(name).split()) for name in rows[0]
    ]
    compounds = header[3:]
    index = {name: position for position, name in enumerate(header)}
    vectors: dict[str, list[float]] = {}
    for row in rows[1:]:
        label = row[index["Label"]]
        if not isinstance(label, str) or not label.startswith("Curve"):
            continue
        condition = row[index["Condition ID"]]
        if condition in vectors:
            continue
        vectors[condition] = [float(row[3 + j] or 0.0) for j in range(len(compounds))]
    return compounds, vectors


def log10_features(vector: list[float]) -> list[float]:
    return [math.log10(value) if value > 0 else ZERO_LOG10 for value in vector]


def composition_key(vector: list[float]) -> str:
    return "|".join(f"{value:.12g}" for value in vector)


# --------------------------------------------------------------------------
# models
# --------------------------------------------------------------------------
def solve(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting."""
    n = len(matrix)
    augmented = [row[:] + [rhs[i]] for i, row in enumerate(matrix)]
    for column in range(n):
        pivot = max(range(column, n), key=lambda r: abs(augmented[r][column]))
        if abs(augmented[pivot][column]) < 1e-12:
            continue
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        divisor = augmented[column][column]
        for j in range(column, n + 1):
            augmented[column][j] /= divisor
        for row in range(n):
            if row == column:
                continue
            factor = augmented[row][column]
            if factor == 0.0:
                continue
            for j in range(column, n + 1):
                augmented[row][j] -= factor * augmented[column][j]
    return [augmented[i][n] for i in range(n)]


class FoldStats:
    """Sufficient statistics for ridge, so a subset costs O(d^2) not O(n d^2).

    Holding the uncentred gram, the per-feature sums, and the cross-products with
    y makes any subset obtainable by subtraction. The inner alpha search then
    costs five small solves per outer fold instead of five full passes over the
    training rows, which is the difference between minutes and hours here.
    """

    __slots__ = ("n", "sum_x", "sum_xx", "sum_y", "sum_yy", "sum_xy", "gram")

    def __init__(self, n, d):
        self.n = n
        self.sum_x = [0.0] * d
        self.sum_xx = [0.0] * d
        self.sum_y = 0.0
        self.sum_yy = 0.0
        self.sum_xy = [0.0] * d
        self.gram = [[0.0] * d for _ in range(d)]

    def add(self, row, y):
        self.n += 1
        self.sum_y += y
        self.sum_yy += y * y
        for j, value in enumerate(row):
            self.sum_x[j] += value
            self.sum_xx[j] += value * value
            self.sum_xy[j] += value * y
        gram = self.gram
        for i, value in enumerate(row):
            if value == 0.0:
                continue
            gram_i = gram[i]
            for j in range(i, len(row)):
                gram_i[j] += value * row[j]
        for i in range(len(row)):
            for j in range(i):
                gram[i][j] = gram[j][i]

    def subtract(self, other):
        result = FoldStats(self.n - other.n, len(self.sum_x))
        result.sum_y = self.sum_y - other.sum_y
        result.sum_yy = self.sum_yy - other.sum_yy
        for j in range(len(self.sum_x)):
            result.sum_x[j] = self.sum_x[j] - other.sum_x[j]
            result.sum_xx[j] = self.sum_xx[j] - other.sum_xx[j]
            result.sum_xy[j] = self.sum_xy[j] - other.sum_xy[j]
        for i in range(len(self.gram)):
            for j in range(len(self.gram)):
                result.gram[i][j] = self.gram[i][j] - other.gram[i][j]
        return result


def build_stats(rows: list[list[float]], y: list[float], d: int) -> FoldStats:
    stats = FoldStats(0, d)
    for row, value in zip(rows, y):
        stats.add(row, value)
    return stats


def ridge_fit_from_stats(stats: FoldStats, alpha: float) -> dict:
    n, d = stats.n, len(stats.sum_x)
    means = [value / n for value in stats.sum_x]
    sds = []
    for j in range(d):
        variance = stats.sum_xx[j] / n - means[j] ** 2
        sds.append(math.sqrt(variance) if variance > 1e-12 else 1.0)
    y_mean = stats.sum_y / n
    # Centred cross-products, then rescaled by the standard deviations so the
    # penalty applies to standardised coefficients.
    matrix = [[0.0] * d for _ in range(d)]
    rhs = [0.0] * d
    for i in range(d):
        for j in range(d):
            centred = stats.gram[i][j] - n * means[i] * means[j]
            matrix[i][j] = centred / (sds[i] * sds[j])
        # The right-hand side is Z'y_c = D^-1 r, so it needs the 1/s_i factor.
        # Leaving it out multiplies every coefficient by that feature's SD, which
        # silently inflates the wide-range log10 columns and made the first
        # version of this model worse than the training mean.
        rhs[i] = (stats.sum_xy[i] - n * means[i] * y_mean) / sds[i]
        matrix[i][i] += alpha
    standardised = solve(matrix, rhs)
    coefficients = [standardised[j] / sds[j] for j in range(d)]
    return {"means": means, "coefficients": coefficients, "yMean": y_mean}


def ridge_predict(model: dict, row: list[float]) -> float:
    total = model["yMean"]
    coefficients = model["coefficients"]
    means = model["means"]
    for j, value in enumerate(row):
        total += coefficients[j] * (value - means[j])
    return total


def best_split(
    residual: list[float],
    orders: list[list[int]],
    x: list[list[float]],
    indices: list[int],
    features: list[int],
    member: bytearray,
) -> dict | None:
    """One split, by squared-error reduction, over pre-sorted feature orders.

    The per-feature sort is done once per fold rather than once per node per
    round, which is the only reason a pure-Python depth-3 boosting run finishes
    in minutes instead of hours.
    """
    total = len(indices)
    if total < 8:
        return None
    base = 0.0
    for i in indices:
        base += residual[i]
    best = None
    for feature in features:
        order = orders[feature]
        left_sum = 0.0
        left_count = 0
        previous_value = None
        step = max(1, total // (GBDT_THRESHOLDS + 1))
        for position, index in enumerate(order):
            if not member[index]:
                continue
            left_sum += residual[index]
            left_count += 1
            value = x[index][feature]
            if left_count % step != 0 or left_count == total:
                previous_value = value
                continue
            if previous_value is not None and value == previous_value:
                previous_value = value
                continue
            right_sum = base - left_sum
            right_count = total - left_count
            if right_count == 0:
                continue
            gain = left_sum * left_sum / left_count + right_sum * right_sum / right_count
            if best is None or gain > best["gain"]:
                best = {
                    "feature": feature,
                    "threshold": value,
                    "gain": gain,
                }
            previous_value = value
    return best


def build_tree(
    x: list[list[float]],
    residual: list[float],
    orders: list[list[int]],
    indices: list[int],
    features: list[int],
    depth: int,
    member: bytearray,
) -> dict:
    split = best_split(residual, orders, x, indices, features, member)
    if split is None or depth == 0:
        mean = sum(residual[i] for i in indices) / len(indices)
        return {"leaf": mean}
    left = [i for i in indices if x[i][split["feature"]] <= split["threshold"]]
    right = [i for i in indices if x[i][split["feature"]] > split["threshold"]]
    if not left or not right:
        mean = sum(residual[i] for i in indices) / len(indices)
        return {"leaf": mean}
    for i in right:
        member[i] = 0
    left_tree = build_tree(x, residual, orders, left, features, depth - 1, member)
    for i in right:
        member[i] = 1
    for i in left:
        member[i] = 0
    right_tree = build_tree(x, residual, orders, right, features, depth - 1, member)
    for i in left:
        member[i] = 1
    return {
        "feature": split["feature"],
        "threshold": split["threshold"],
        "gain": split["gain"],
        "left": left_tree,
        "right": right_tree,
    }


def tree_predict(tree: dict, row: list[float]) -> float:
    node = tree
    while "leaf" not in node:
        node = node["left"] if row[node["feature"]] <= node["threshold"] else node["right"]
    return node["leaf"]


def gbdt_fit(x: list[list[float]], y: list[float]) -> dict:
    d = len(x[0])
    features = list(range(d))
    orders = [sorted(range(len(x)), key=lambda i: x[i][f]) for f in features]
    mean = sum(y) / len(y)
    prediction = [mean] * len(x)
    trees = []
    importance = [0.0] * d
    indices = list(range(len(x)))
    member = bytearray([1]) * len(x)
    for _ in range(GBDT_ROUNDS):
        residual = [y[i] - prediction[i] for i in range(len(x))]
        tree = build_tree(x, residual, orders, indices, features, GBDT_DEPTH, member)
        stack = [tree]
        while stack:
            node = stack.pop()
            if "leaf" in node:
                continue
            importance[node["feature"]] += node["gain"]
            stack.append(node["left"])
            stack.append(node["right"])
        trees.append(tree)
        for i in range(len(x)):
            prediction[i] += GBDT_RATE * tree_predict(tree, x[i])
    return {"mean": mean, "trees": trees, "importance": importance}


def gbdt_predict(model: dict, row: list[float]) -> float:
    total = model["mean"]
    for tree in model["trees"]:
        total += GBDT_RATE * tree_predict(tree, row)
    return total


# --------------------------------------------------------------------------
# cross-validation
# --------------------------------------------------------------------------
def rmse(errors: list[float]) -> float:
    return math.sqrt(sum(e * e for e in errors) / len(errors)) if errors else float("nan")


def inner_alpha(stats: FoldStats, rows: list[list[float]], y: list[float], d: int) -> float:
    """Pick alpha on an inner 5-fold built from the outer training set only."""
    n = len(rows)
    fold_stats = [FoldStats(0, d) for _ in range(FOLDS_CONDITION)]
    fold_y = [[] for _ in range(FOLDS_CONDITION)]
    for i in range(n):
        fold_stats[i % FOLDS_CONDITION].add(rows[i], y[i])
        fold_y[i % FOLDS_CONDITION].append(y[i])
    best_alpha, best_score = RIDGE_ALPHAS[0], float("inf")
    for alpha in RIDGE_ALPHAS:
        errors = []
        for fold in range(FOLDS_CONDITION):
            train_stats = stats.subtract(fold_stats[fold])
            if train_stats.n < 20:
                continue
            model = ridge_fit_from_stats(train_stats, alpha)
            test_rows = [rows[i] for i in range(n) if i % FOLDS_CONDITION == fold]
            test_y = [y[i] for i in range(n) if i % FOLDS_CONDITION == fold]
            errors.extend(yv - ridge_predict(model, row) for row, yv in zip(test_rows, test_y))
        score = rmse(errors)
        if score < best_score:
            best_alpha, best_score = alpha, score
    return best_alpha


def run_scheme(
    name: str,
    folds: list[tuple[str, list[int], list[int]]],
    x: list[list[float]],
    y: list[float],
    use_gbdt: bool,
    keep: dict[str, list[int]] | None = None,
) -> dict:
    """folds: (fold label, train indices, test indices)."""
    errors = {"mean": [], "ridge": [], "gbdt": []}
    alphas = []
    for label, train, test in folds:
        if not train or not test:
            continue
        columns = keep.get(label) if keep else None
        if columns is None:
            x_train = [x[i] for i in train]
            x_test = {i: x[i] for i in test}
        else:
            x_train = [[x[i][j] for j in columns] for i in train]
            x_test = {i: [x[i][j] for j in columns] for i in test}
        d = len(x_train[0])
        y_train = [y[i] for i in train]
        mean_model = sum(y_train) / len(y_train)
        stats = build_stats(x_train, y_train, d)
        alpha = inner_alpha(stats, x_train, y_train, d)
        alphas.append(alpha)
        ridge_model = ridge_fit_from_stats(stats, alpha)
        gbdt_model = gbdt_fit(x_train, y_train) if use_gbdt else None
        for i in test:
            errors["mean"].append(y[i] - mean_model)
            errors["ridge"].append(y[i] - ridge_predict(ridge_model, x_test[i]))
            if gbdt_model is not None:
                errors["gbdt"].append(y[i] - gbdt_predict(gbdt_model, x_test[i]))
    result = {
        "scheme": name,
        "foldCount": len(folds),
        "testPoints": len(errors["mean"]),
        "rmse": {key: rmse(value) for key, value in errors.items() if value},
    }
    if alphas:
        result["medianAlpha"] = statistics.median(alphas)
    return result


def condition_folds(conditions: list[str], groups: dict[str, int]) -> list[tuple[str, list[int], list[int]]]:
    """Grouped 5-fold: sort by condition id, index mod 5, duplicates share a fold."""
    order = sorted(range(len(conditions)), key=lambda i: conditions[i])
    fold_of = {}
    counter = 0
    for i in order:
        representative = groups.get(conditions[i], conditions[i])
        if representative not in fold_of:
            fold_of[representative] = counter % FOLDS_CONDITION
            counter += 1
        fold_of[conditions[i]] = fold_of[representative]
    folds = []
    for fold in range(FOLDS_CONDITION):
        test = [i for i in range(len(conditions)) if fold_of[conditions[i]] == fold]
        train = [i for i in range(len(conditions)) if fold_of[conditions[i]] != fold]
        folds.append((f"fold{fold}", train, test))
    return folds


def round_folds(rounds: list[str]) -> list[tuple[str, list[int], list[int]]]:
    folds = []
    for value in sorted(set(rounds)):
        test = [i for i, r in enumerate(rounds) if r == value]
        train = [i for i, r in enumerate(rounds) if r != value]
        folds.append((value, train, test))
    return folds


def component_folds(
    conditions: list[str],
    families: dict[str, list[str]],
    compounds: list[str],
    drop_column: bool,
) -> tuple[list[tuple[str, list[int], list[int]]], dict[str, list[int]]]:
    """Hold out each compound's OFAT family, optionally dropping its column.

    Returns the folds and, per fold, the column indices to keep. Dropping the
    column is what makes the scheme zero-shot along that axis: with the column
    present the model has still seen the compound at other concentrations inside
    the 790 mixture conditions.
    """
    folds = []
    keep: dict[str, list[int]] = {}
    for compound, members in sorted(families.items()):
        held = set(members)
        test = [i for i, c in enumerate(conditions) if c in held]
        train = [i for i, c in enumerate(conditions) if c not in held]
        if not test or not train:
            continue
        folds.append((compound, train, test))
        if drop_column:
            position = compounds.index(compound) if compound in compounds else None
            keep[compound] = [j for j in range(len(compounds)) if j != position]
        else:
            keep[compound] = list(range(len(compounds)))
    return folds, keep


def nn_distance(x_train: list[list[float]], x_test: list[list[float]]) -> list[float]:
    """Per-dimension RMS Euclidean distance to the nearest training point."""
    out = []
    d = len(x_train[0])
    for row in x_test:
        best = float("inf")
        for other in x_train:
            total = 0.0
            for j in range(d):
                delta = row[j] - other[j]
                total += delta * delta
            distance = math.sqrt(total) / math.sqrt(d)
            if distance < best:
                best = distance
        out.append(best)
    return out


def main() -> int:
    check_only = "--check" in sys.argv
    quick = "--quick" in sys.argv

    targets = load_targets()
    compounds, vectors = load_composition()
    structure = json.loads(STRUCTURE.read_text(encoding="utf-8"))

    conditions = sorted(
        condition for condition in targets if condition in vectors
    )
    missing = sorted(set(targets) - set(vectors))
    features = [log10_features(vectors[condition]) for condition in conditions]

    # Bind duplicate compositions to one group so they never straddle a fold.
    groups: dict[str, int] = {}
    seen: dict[str, str] = {}
    for index, condition in enumerate(conditions):
        key = composition_key(vectors[condition])
        if key in seen:
            groups[condition] = seen[key]
        else:
            seen[key] = condition
            groups[condition] = condition

    families = {
        compound: entry["conditions"]
        for compound, entry in structure["design"]["ofat"]["families"].items()
        if not compound.startswith("(none")
    }

    rounds = [targets[condition]["round"] for condition in conditions]
    results = {}
    for endpoint in ("r", "K"):
        usable = [
            i for i, condition in enumerate(conditions)
            if targets[condition][endpoint] is not None
        ]
        if len(usable) < 50:
            continue
        sub_conditions = [conditions[i] for i in usable]
        sub_features = [features[i] for i in usable]
        sub_rounds = [rounds[i] for i in usable]
        sub_groups = {conditions[i]: groups[conditions[i]] for i in usable}
        y = [targets[condition][endpoint] for condition in sub_conditions]
        sd_between = statistics.stdev(y)

        use_gbdt = not quick
        scheme_a = run_scheme(
            "leave-condition-out", condition_folds(sub_conditions, sub_groups), sub_features, y, use_gbdt
        )
        scheme_b = run_scheme(
            "leave-round-out", round_folds(sub_rounds), sub_features, y, use_gbdt
        )
        folds_c, keep_c = component_folds(sub_conditions, families, compounds, True)
        scheme_c = run_scheme(
            "leave-component-out (column dropped)", folds_c, sub_features, y, use_gbdt, keep_c
        )
        folds_c_alt, keep_c_alt = component_folds(sub_conditions, families, compounds, False)
        scheme_c_alt = run_scheme(
            "leave-component-out (column kept)", folds_c_alt, sub_features, y, False, keep_c_alt
        )

        # Extrapolation distance per scheme, using the full 44 dimensions.
        def distance_summary(folds):
            distances = []
            for _, train, test in folds:
                if not train or not test:
                    continue
                sample = test if len(test) <= 40 else test[:: max(1, len(test) // 40)][:40]
                distances.extend(
                    nn_distance([sub_features[i] for i in train], [sub_features[i] for i in sample])
                )
            if not distances:
                return None
            distances.sort()
            return {
                "median": distances[len(distances) // 2],
                "q90": distances[int(0.9 * (len(distances) - 1))],
                "max": distances[-1],
            }

        entry = {
            "endpoint": endpoint,
            "conditions": len(sub_conditions),
            "betweenConditionSd": sd_between,
            "schemes": {
                "a_leaveConditionOut": scheme_a,
                "b_leaveRoundOut": scheme_b,
                "c_leaveComponentOut": scheme_c,
                "cAlt_columnKept": scheme_c_alt,
            },
            "distanceToTraining": {
                "a": distance_summary(condition_folds(sub_conditions, sub_groups)),
                "b": distance_summary(round_folds(sub_rounds)),
            },
        }
        if endpoint == "r":
            ratio_b = scheme_b["rmse"].get("ridge", float("inf")) / sd_between
            ratio_c = scheme_c["rmse"].get("ridge", float("inf")) / sd_between
            best_b = min(scheme_b["rmse"].values())
            best_c = min(scheme_c["rmse"].values())
            entry["verdict"] = {
                "passRatio": PASS_RATIO,
                "ratioB": best_b / sd_between,
                "ratioC": best_c / sd_between,
                "passes": (best_b / sd_between) <= PASS_RATIO and (best_c / sd_between) <= PASS_RATIO,
                "clearlyBetterThreshold": CLEARLY_BETTER,
                "aVsBRidge": (scheme_b["rmse"].get("ridge", float("nan")) - scheme_a["rmse"].get("ridge", float("nan")))
                / scheme_b["rmse"].get("ridge", float("nan")),
                "aVsCRidge": (scheme_c["rmse"].get("ridge", float("nan")) - scheme_a["rmse"].get("ridge", float("nan")))
                / scheme_c["rmse"].get("ridge", float("nan")),
            }
        results[endpoint] = entry

    # ---- coverage of the target medium ---------------------------------
    def m9_check() -> dict:
        reference = [0.0] * len(compounds)
        found = {}
        for j, name in enumerate(compounds):
            for key, value in M9_REFERENCE.items():
                if name.startswith(key):
                    reference[j] = value
                    found[key] = j
        if not found:
            return {"available": False, "reason": "no M9 component matched a column name"}
        best = None
        for condition, vector in vectors.items():
            log_reference = log10_features(reference)
            log_vector = log10_features(vector)
            distance = math.sqrt(
                sum((a - b) ** 2 for a, b in zip(log_vector, log_reference))
            ) / math.sqrt(len(compounds))
            if best is None or distance < best["distance"]:
                best = {"condition": condition, "distance": distance}
        matched = sorted(found)
        return {
            "available": True,
            "referenceM9mM": M9_REFERENCE,
            "matchedCompounds": matched,
            "unmatchedCompounds": [key for key in M9_REFERENCE if key not in found],
            "closestCondition": best,
            "note": (
                "Distance is the same per-dimension RMS log10 metric as B8. A value near 0 "
                "means the deposit contains an M9-like medium; a value above about 0.5 means "
                "any M9 prediction would be pure extrapolation."
            ),
        }

    payload = {
        "kind": "ecolab.composition-parameter-model",
        "schemaVersion": "1.0.0",
        "generatedBy": "python3 validation/accuracy/composition_parameter_model.py",
        "protocol": "docs/composition-model-design.md (committed before this script existed)",
        "data": {
            "conditionsWithReliableR": len(targets),
            "conditionsUsed": len(conditions),
            "conditionsMissingComposition": missing,
            "compounds": len(compounds),
            "duplicateGroups": len(conditions) - len(set(groups.values())),
            "download": "none; both workbooks are already in data/raw/",
        },
        "zeroHandling": {
            "zeroMapsTo": ZERO_LOG10,
            "reason": "one decade below the smallest observed concentration (1e-6 mM), matching B8",
            "caveat": (
                "The paper states some compounds' minimum is non-zero because of transfer from the "
                "inoculum stock, so part of the non-zero minimum is carry-over rather than design."
            ),
        },
        "models": {
            "mean": "training mean",
            "ridge": {"alphas": list(RIDGE_ALPHAS), "selectedOn": "inner 5-fold over the training set only"},
            "gbdt": {
                "rounds": GBDT_ROUNDS,
                "depth": GBDT_DEPTH,
                "learningRate": GBDT_RATE,
                "thresholdsPerFeature": GBDT_THRESHOLDS,
                "tuning": "none; fixed by the protocol",
                "omittedFor": ["cAlt_columnKept"] if not quick else ["cAlt_columnKept", "all"],
            },
        },
        "results": results,
        "coverage": {"m9": m9_check()},
        "readingConvention": {
            "source": "this file, recomputable from the two workbooks",
            "viewed": "DEVELOPMENT_ALREADY_VIEWED",
            "marginality": "marginal (condition-level means)",
            "batch": "cross-batch for scheme b, same-batch for a and c",
            "pool": "out-of-sample in every scheme (grouped folds, no condition in both sides)",
        },
        "applied": False,
    }

    serialised = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if check_only:
        if OUT.read_text(encoding="utf-8") != serialised:
            print(f"{OUT.relative_to(ROOT)} is out of date", file=sys.stderr)
            return 1
        print(f"{OUT.relative_to(ROOT)} matches a fresh recomputation")
        return 0

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(serialised, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    for endpoint, entry in results.items():
        print(f"== {endpoint}: {entry['conditions']} conditions, SD_between={entry['betweenConditionSd']:.4f}")
        for name, scheme in entry["schemes"].items():
            print(f"   {name:34s} rmse=" + ", ".join(f"{k}={v:.4f}" for k, v in scheme["rmse"].items()))
        if "verdict" in entry:
            v = entry["verdict"]
            print(f"   ratioB={v['ratioB']:.3f} ratioC={v['ratioC']:.3f} passes={v['passes']}")
    print("m9:", json.dumps(payload["coverage"]["m9"], ensure_ascii=False)[:300])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
