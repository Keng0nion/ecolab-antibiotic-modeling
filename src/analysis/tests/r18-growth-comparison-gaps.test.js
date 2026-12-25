import test from "node:test";
import assert from "node:assert/strict";
import { normalizeObservationDataset } from "../dataset-import.js";
import { createDatasetSplit } from "../split.js";
import { runGrowthModelComparison } from "../growth-comparison.js";

function observationsFor(ids, roles, times = [0, 1, 2], valueFn = (timeHours) => 0.1 + timeHours * 0.1) {
  return ids.flatMap((id, unit) => times.map((timeHours, time) => ({
    observationId: `${id}:reading-${time}`,
    seriesId: `series:${id}`,
    independentUnitId: id,
    role: roles[unit],
    timeHours,
    drugId: "none",
    concentrationMgPerL: 0,
    measurementType: "od600",
    value: valueFn(timeHours, id),
    censoring: "none",
    censoringBounds: null,
    replicate: `r${unit}`,
    conditions: {},
  })));
}

async function makeData(observations) {
  const dataset = normalizeObservationDataset({
    schemaVersion: "1.0.0",
    kind: "observation-dataset",
    metadata: { datasetId: "synthetic-growth-validation", title: "Synthetic", sourceIds: [], conditions: {} },
    observations,
  });
  const split = await createDatasetSplit(dataset);
  return { dataset, split };
}

function options(data, overrides = {}) {
  return {
    ...data,
    seed: 7,
    bounds: {
      baselineOd: [0, 0.2],
      amplitudeOd: [0.3, 1],
      ratePerHour: [0.15, 2],
      timingHours: [2, 9],
    },
    optimizer: {
      restarts: 1,
      populationSize: 8,
      differentialEvolutionMaxEvaluations: 60,
      nelderMeadMaxEvaluations: 60,
      tolerance: 1e-7,
      objectiveTolerance: 1e-12,
    },
    bootstrap: { samples: 0, intervalLevel: 0.95 },
    runtime: { yieldControl: async () => {} },
    ...overrides,
  };
}

function assertDeepFrozen(value) {
  if (value && typeof value === "object") {
    assert.equal(Object.isFrozen(value), true);
    Object.values(value).forEach(assertDeepFrozen);
  }
}

test("growth comparison covers restarts, non-finite fits and no eligible model", async () => {
  const data = await makeData(observationsFor(["a", "b", "c"], ["training", "training", "development"]));
  const restarted = await runGrowthModelComparison(options(data, {
    optimizer: { ...options(data).optimizer, restarts: 2 },
  }));
  const restarts = restarted.trainingFits.logistic.optimizer.restarts;
  assert.equal(restarts.length, 2);
  assert.equal(restarts[0].restart, 0);
  assert.equal(restarts[1].restart, 1);
  assert.equal(
    restarted.trainingFits.logistic.optimizer.bestValue,
    Math.min(...restarts.map((restart) => restart.bestValue)),
  );
  assert.ok(restarted.warnings.some((warning) => warning.code === "OPTIMIZER_STAGE_NOT_CONVERGED"));
  assertDeepFrozen(restarted);

  const hugeData = await makeData(observationsFor(["a", "b", "c"], ["training", "training", "development"], [0, 1, 2], () => 1e308));
  const huge = await runGrowthModelComparison(options(hugeData));
  assert.equal(huge.selection.selectedModel, "training_mean");
  assert.equal(huge.trainingFits.logistic.finite, false);
  assert.equal(huge.trainingFits.logistic.parameters, null);
  assert.equal(huge.trainingFits.logistic.metrics, null);
  assert.equal(huge.trainingFits.gompertz.finite, false);
  assert.equal(huge.trainingFits.logistic.optimizer.bestValue, null);
  assert.equal(huge.crossValidation.candidates.logistic.eligible, false);
  assert.equal(huge.crossValidation.candidates.logistic.score, null);
  assert.ok(huge.warnings.some((warning) => warning.code === "CV_CANDIDATE_UNAVAILABLE"));

  const alternating = await makeData(observationsFor(
    ["a", "b", "c"],
    ["training", "training", "development"],
    [0, 1, 2],
    (timeHours, id) => (id === "a" ? (timeHours === 0 ? 1e308 : -1e308) : 0.1 + timeHours * 0.1),
  ));
  await assert.rejects(
    runGrowthModelComparison(options(alternating)),
    (error) => error.name === "GrowthComparisonError" && error.code === "NO_ELIGIBLE_MODEL",
  );
});

test("growth comparison covers default optimizer and bootstrap configuration", async () => {
  const observations = observationsFor(["a", "b", "c", "d", "e"], ["training", "training", "training", "training", "development"])
    .filter((row) => !(["c", "d"].includes(row.independentUnitId) && row.timeHours === 2));
  const data = await makeData(observations);
  const result = await runGrowthModelComparison({
    ...data,
    seed: 7,
    bounds: {
      baselineOd: [0, 0.2],
      amplitudeOd: [0.3, 1],
      ratePerHour: [0.15, 2],
      timingHours: [2, 9],
    },
    runtime: { yieldControl: async () => {} },
  });
  assert.equal(result.selection.selectedModel, "training_mean");
  assert.deepEqual(result.configuration.optimizer, {
    restarts: 1,
    populationSize: 24,
    differentialEvolutionMaxEvaluations: 2000,
    nelderMeadMaxEvaluations: 1000,
    tolerance: 1e-7,
    objectiveTolerance: 1e-12,
  });
  assert.deepEqual(result.configuration.bootstrap, { samples: 200, intervalLevel: 0.95 });
  assert.equal(result.bootstrap.requestedSamples, 200);
  assert.ok(result.bootstrap.failures.length > 0);
  assert.ok(result.bootstrap.failures.every((failure) => failure.reason === "missing_prediction_support"));
  assert.ok(result.warnings.some((warning) => warning.code === "BOOTSTRAP_REFIT_FAILURES"));
  assert.ok(result.warnings.some((warning) => warning.code === "BOOTSTRAP_TAILS_UNRESOLVED"));
});

test("growth comparison covers calibration fit and prediction unavailability", async () => {
  const irregular = observationsFor(["a", "b", "c", "d", "e"], ["training", "training", "training", "training", "development"]);
  for (const row of irregular) {
    if (row.independentUnitId === "b") row.timeHours += 0.04;
    if (row.independentUnitId === "d") row.timeHours += 0.07;
  }
  const irregularData = await makeData(irregular);
  const notConverged = await runGrowthModelComparison(options(irregularData, {
    optimizer: {
      restarts: 1,
      populationSize: 4,
      differentialEvolutionMaxEvaluations: 1,
      nelderMeadMaxEvaluations: 1,
      tolerance: 1e-7,
      objectiveTolerance: 1e-12,
    },
  }));
  assert.ok(["logistic", "gompertz"].includes(notConverged.selection.selectedModel));
  assert.equal(notConverged.trajectoryPrediction.status, "unavailable");
  assert.equal(notConverged.trajectoryPrediction.reason, "calibration_fit_not_converged");
  assert.equal(notConverged.trajectoryPrediction.fit.status, "unavailable");
  assert.equal(notConverged.trajectoryPrediction.fit.model, notConverged.selection.selectedModel);
  assert.equal(notConverged.trajectoryPrediction.fit.finite, true);
  assert.equal(notConverged.trajectoryPrediction.fit.converged, false);
  assert.ok(notConverged.trajectoryPrediction.calibrationSelection);
  assert.ok(notConverged.warnings.some((warning) => warning.code === "OD_TRAJECTORY_CALIBRATION_FIT_NOT_CONVERGED"));

  const incomplete = await makeData([
    ...observationsFor(["a", "b", "c"], ["training", "training", "training"]),
    ...observationsFor(["d"], ["training"], [0, 1, 2, 3]),
    ...observationsFor(["e"], ["development"]),
  ]);
  const incompleteResult = await runGrowthModelComparison(options(incomplete, { seed: 0 }));
  assert.equal(incompleteResult.trajectoryPrediction.status, "unavailable");
  assert.equal(incompleteResult.trajectoryPrediction.reason, "calibration_trajectory_prediction_incomplete");
  assert.equal(incompleteResult.trajectoryPrediction.fit.status, "available");
  assert.equal(incompleteResult.trajectoryPrediction.calibration.status, "unavailable");
  assert.ok(incompleteResult.trajectoryPrediction.calibration.missingObservationIds.includes("d:reading-3"));
  assert.ok(incompleteResult.trajectoryPrediction.calibrationSelection);
});

test("growth comparison is deterministic and isolates development trajectories", async () => {
  const base = observationsFor(["a", "b", "c"], ["training", "training", "development"]);
  const data = await makeData(base);
  const first = await runGrowthModelComparison(options(data, { seed: 0 }));
  const second = await runGrowthModelComparison(options(data, { seed: 0 }));
  assert.equal(JSON.stringify(first), JSON.stringify(second));

  const shifted = base.map((row) => (row.role === "development" ? { ...row, value: row.value + 0.1 } : row));
  const shiftedData = await makeData(shifted);
  const changed = await runGrowthModelComparison(options(shiftedData, { seed: 0 }));
  assert.equal(JSON.stringify(changed.trainingFits), JSON.stringify(first.trainingFits));
  assert.equal(JSON.stringify(changed.crossValidation), JSON.stringify(first.crossValidation));
  assert.equal(JSON.stringify(changed.selection), JSON.stringify(first.selection));
  assert.equal(JSON.stringify(changed.bootstrap), JSON.stringify(first.bootstrap));
  assert.notEqual(JSON.stringify(changed.development), JSON.stringify(first.development));
});
