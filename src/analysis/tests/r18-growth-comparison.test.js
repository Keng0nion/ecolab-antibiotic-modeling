import test from "node:test";
import assert from "node:assert/strict";
import { normalizeObservationDataset } from "../dataset-import.js";
import { createDatasetSplit } from "../split.js";
import { runGrowthModelComparison, GROWTH_COMPARISON_LIMITS } from "../growth-comparison.js";

const TIMES = [0, 1, 2];

function observationsFor(ids, roles) {
  return ids.flatMap((id, unit) => TIMES.map((timeHours, time) => ({
    observationId: `${id}:reading-${time}`,
    seriesId: `series:${id}`,
    independentUnitId: id,
    role: roles[unit],
    timeHours,
    drugId: "none",
    concentrationMgPerL: 0,
    measurementType: "od600",
    value: 0.1 + timeHours * 0.1,
    censoring: "none",
    censoringBounds: null,
    replicate: `r${unit}`,
    conditions: {},
  })));
}

async function fixture() {
  const dataset = normalizeObservationDataset({
    schemaVersion: "1.0.0",
    kind: "observation-dataset",
    metadata: { datasetId: "synthetic-growth-validation", title: "Synthetic", sourceIds: [], conditions: {} },
    observations: observationsFor(["a", "b", "c"], ["training", "training", "development"]),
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
      populationSize: 20,
      differentialEvolutionMaxEvaluations: 1600,
      nelderMeadMaxEvaluations: 1800,
      tolerance: 1e-7,
      objectiveTolerance: 1e-12,
    },
    bootstrap: { samples: 0, intervalLevel: 0.95 },
    runtime: { yieldControl: async () => {} },
    ...overrides,
  };
}

async function expectCode(promise, code) {
  await assert.rejects(promise, (error) => error.name === "GrowthComparisonError" && error.code === code);
}

test("growth comparison validates options, runtime hooks and dataset contract", async () => {
  const data = await fixture();
  await expectCode(runGrowthModelComparison(null), "INVALID_OPTIONS");
  await expectCode(runGrowthModelComparison([]), "INVALID_OPTIONS");
  await expectCode(runGrowthModelComparison(options(data, { extra: 1 })), "UNKNOWN_OPTION");
  await expectCode(runGrowthModelComparison(options(data, { runtime: [] })), "INVALID_OPTIONS");
  await expectCode(runGrowthModelComparison(options(data, { runtime: { checkCancelled: 1 } })), "INVALID_CALLBACK");
  await expectCode(runGrowthModelComparison(options(data, { runtime: { yieldControl: "x" } })), "INVALID_CALLBACK");
  await expectCode(runGrowthModelComparison(options(data, { onProgress: 1 })), "INVALID_CALLBACK");
  await expectCode(runGrowthModelComparison(options(data, { runtime: { signal: {} } })), "INVALID_SIGNAL");
  await expectCode(runGrowthModelComparison(options(data, { runtime: { signal: null } })), "INVALID_SIGNAL");

  await expectCode(runGrowthModelComparison(options(data, { dataset: null })), "INVALID_OBJECT");
  const wrongSource = structuredClone(data.split);
  wrongSource.sourceDatasetId = "other";
  await expectCode(runGrowthModelComparison(options(data, { split: wrongSource })), "SPLIT_DATASET_MISMATCH");

  const empty = { ...data.dataset, observations: [] };
  await expectCode(runGrowthModelComparison(options({ dataset: empty, split: data.split })), "OBSERVATION_LIMIT");

  const tooMany = { ...data.dataset, observations: Array.from({ length: GROWTH_COMPARISON_LIMITS.maximumObservations + 1 }, () => data.dataset.observations[0]) };
  await expectCode(runGrowthModelComparison(options({ dataset: tooMany, split: data.split })), "OBSERVATION_LIMIT");

  const nonOd = structuredClone(data.dataset);
  nonOd.observations[0].measurementType = "log10_cfu_per_ml";
  await expectCode(runGrowthModelComparison(options({ dataset: nonOd, split: data.split })), "OD600_REQUIRED");

  const censored = structuredClone(data.dataset);
  censored.observations[0].censoring = "left";
  censored.observations[0].censoringBounds = { upper: 1 };
  await expectCode(runGrowthModelComparison(options({ dataset: censored, split: data.split })), "OD600_REQUIRED");

  const duplicateId = structuredClone(data.dataset);
  duplicateId.observations[1].observationId = duplicateId.observations[0].observationId;
  await expectCode(runGrowthModelComparison(options({ dataset: duplicateId, split: data.split })), "DUPLICATE_OBSERVATION_ID");

  const mixedRole = structuredClone(data.dataset);
  mixedRole.observations[0].role = "development";
  await expectCode(runGrowthModelComparison(options({ dataset: mixedRole, split: data.split })), "INCOMPLETE_TRAJECTORY_SPLIT");

  const mixedSeries = structuredClone(data.dataset);
  mixedSeries.observations[0].seriesId = "other-series";
  await expectCode(runGrowthModelComparison(options({ dataset: mixedSeries, split: data.split })), "INCOMPLETE_TRAJECTORY_SPLIT");

  const duplicateTime = structuredClone(data.dataset);
  duplicateTime.observations[1].timeHours = duplicateTime.observations[0].timeHours;
  await expectCode(runGrowthModelComparison(options({ dataset: duplicateTime, split: data.split })), "DUPLICATE_TRAJECTORY_TIME");
});

test("growth comparison validates split roles, development role and training limits", async () => {
  const data = await fixture();
  const badIds = structuredClone(data.split);
  badIds.roles.training.observationIds = "a";
  await expectCode(runGrowthModelComparison(options(data, { split: badIds })), "INVALID_IDS");

  const duplicateIds = structuredClone(data.split);
  duplicateIds.roles.training.observationIds = ["a:reading-0", "a:reading-0"];
  await expectCode(runGrowthModelComparison(options(data, { split: duplicateIds })), "INVALID_IDS");

  const badRoleList = structuredClone(data.split);
  badRoleList.roles.training.independentUnitIds = "a";
  await expectCode(runGrowthModelComparison(options(data, { split: badRoleList })), "INVALID_SPLIT_ROLE");

  const mismatchIds = structuredClone(data.split);
  mismatchIds.roles.training.independentUnitIds = ["a"];
  await expectCode(runGrowthModelComparison(options(data, { split: mismatchIds })), "SPLIT_ID_MISMATCH");

  const mismatchObservations = structuredClone(data.split);
  mismatchObservations.roles.training.observationIds = ["a:reading-0"];
  await expectCode(runGrowthModelComparison(options(data, { split: mismatchObservations })), "SPLIT_ID_MISMATCH");

  await expectCode(runGrowthModelComparison(options(data, { developmentRole: "validation" })), "EMPTY_DEVELOPMENT_SPLIT");
  await expectCode(runGrowthModelComparison(options(data, { developmentRole: "other" })), "INVALID_DEVELOPMENT_ROLE");

  const singleTraining = structuredClone(data.dataset);
  singleTraining.observations = singleTraining.observations.map((row) => (
    row.independentUnitId === "b" ? { ...row, role: "development" } : row
  ));
  const singleSplit = await createDatasetSplit(singleTraining);
  await expectCode(runGrowthModelComparison(options({ dataset: singleTraining, split: singleSplit })), "TRAINING_TRAJECTORY_LIMIT");

  const overlap = structuredClone(data.split);
  overlap.roles.development.independentUnitIds = ["a", "c"];
  overlap.roles.development.observationIds = [...overlap.roles.development.observationIds, ...overlap.roles.training.observationIds.filter((id) => id.startsWith("a:"))];
  await expectCode(runGrowthModelComparison(options(data, { split: overlap })), "SPLIT_OVERLAP");
});

test("growth comparison validates bounds, optimizer, folds and bootstrap options", async () => {
  const data = await fixture();
  await expectCode(runGrowthModelComparison(options(data, { bounds: null })), "INVALID_OPTIONS");
  await expectCode(runGrowthModelComparison(options(data, { bounds: { ...options(data).bounds, extra: [0, 1] } })), "UNKNOWN_OPTION");
  await expectCode(runGrowthModelComparison(options(data, { bounds: { ...options(data).bounds, baselineOd: [0] } })), "INVALID_BOUNDS");
  await expectCode(runGrowthModelComparison(options(data, { bounds: { ...options(data).bounds, baselineOd: [1, 0] } })), "INVALID_BOUNDS");
  await expectCode(runGrowthModelComparison(options(data, { bounds: { ...options(data).bounds, amplitudeOd: [0, 1] } })), "INVALID_BOUNDS");
  await expectCode(runGrowthModelComparison(options(data, { bounds: { ...options(data).bounds, ratePerHour: [-1, 1] } })), "INVALID_BOUNDS");
  await expectCode(runGrowthModelComparison(options(data, {
    bounds: { ...options(data).bounds, baselineOd: [0, 1e308], amplitudeOd: [0.3, 1e308] },
  })), "INVALID_BOUNDS");

  await expectCode(runGrowthModelComparison(options(data, { optimizer: { ...options(data).optimizer, extra: 1 } })), "UNKNOWN_OPTION");
  await expectCode(runGrowthModelComparison(options(data, { optimizer: { ...options(data).optimizer, restarts: 0 } })), "INVALID_NUMBER");
  await expectCode(runGrowthModelComparison(options(data, { optimizer: { ...options(data).optimizer, restarts: 1.5 } })), "INVALID_INTEGER");
  await expectCode(runGrowthModelComparison(options(data, { optimizer: { ...options(data).optimizer, populationSize: 3 } })), "INVALID_NUMBER");
  await expectCode(runGrowthModelComparison(options(data, { optimizer: { ...options(data).optimizer, differentialEvolutionMaxEvaluations: 0 } })), "INVALID_NUMBER");
  await expectCode(runGrowthModelComparison(options(data, { optimizer: { ...options(data).optimizer, tolerance: 0 } })), "INVALID_NUMBER");
  await expectCode(runGrowthModelComparison(options(data, { optimizer: { ...options(data).optimizer, objectiveTolerance: -1 } })), "INVALID_NUMBER");

  await expectCode(runGrowthModelComparison(options(data, { crossValidation: { folds: [["a"]] } })), "INVALID_FOLDS");
  await expectCode(runGrowthModelComparison(options(data, { crossValidation: { folds: [[], ["a", "b"]] } })), "INVALID_FOLDS");
  await expectCode(runGrowthModelComparison(options(data, { crossValidation: { folds: [["a", "b"], ["a"]] } })), "INVALID_FOLDS");
  await expectCode(runGrowthModelComparison(options(data, { crossValidation: { folds: [["a", "a"], ["b"]] } })), "INVALID_IDS");
  await expectCode(runGrowthModelComparison(options(data, { crossValidation: { folds: [["a"], ["a"]] } })), "SPLIT_ID_MISMATCH");
  await expectCode(runGrowthModelComparison(options(data, { crossValidation: { extra: 1 } })), "UNKNOWN_OPTION");

  await expectCode(runGrowthModelComparison(options(data, { bootstrap: { samples: -1, intervalLevel: 0.95 } })), "INVALID_NUMBER");
  await expectCode(runGrowthModelComparison(options(data, { bootstrap: { samples: 0, intervalLevel: 1 } })), "INVALID_NUMBER");
  await expectCode(runGrowthModelComparison(options(data, { bootstrap: { samples: 0, intervalLevel: 0.95, extra: 1 } })), "UNKNOWN_OPTION");

  await expectCode(runGrowthModelComparison(options(data, {
    optimizer: {
      ...options(data).optimizer,
      restarts: 5,
      differentialEvolutionMaxEvaluations: 10000,
      nelderMeadMaxEvaluations: 10000,
    },
    bootstrap: { samples: 2000, intervalLevel: 0.95 },
  })), "EVALUATION_LIMIT");
});
