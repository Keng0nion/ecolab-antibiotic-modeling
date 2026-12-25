import test from "node:test";
import assert from "node:assert/strict";
import {
  censoredGaussianLogLikelihood,
  logDifferenceExp,
  logNormalIntervalProbability,
  logStandardNormalCdf,
  logStandardNormalSurvival,
  sumGaussianLogLikelihood,
} from "../likelihood.js";
import {
  DatasetSplitError,
  assertNoSplitOverlap,
  assignSplitRolesByIndependentUnit,
  createDatasetSplit,
  validateDatasetSplit,
} from "../split.js";

function observation(id, unitId, role, timeHours = 0) {
  return {
    observationId: id,
    seriesId: `series-${unitId}`,
    independentUnitId: unitId,
    role,
    timeHours,
    drugId: "none",
    concentrationMgPerL: 0,
    measurementType: "log10_cfu_per_ml",
    value: 6,
    censoring: "none",
    censoringBounds: null,
    replicate: unitId,
    conditions: {
      organism: "Escherichia coli",
      strain: "BW25113",
      medium: "M9",
      temperature: { value: 37, unit: "degC" },
    },
  };
}

function dataset(observations) {
  return {
    schemaVersion: "1.0.0",
    kind: "observation-dataset",
    metadata: { datasetId: "split-dataset", title: "Split dataset" },
    observations,
  };
}

test("normal log helpers handle infinities, invalid numbers, and log differences", () => {
  assert.equal(logStandardNormalCdf(-Infinity), -Infinity);
  assert.equal(logStandardNormalCdf(Infinity), 0);
  assert.equal(logStandardNormalSurvival(-Infinity), 0);
  assert.equal(logStandardNormalSurvival(Infinity), -Infinity);
  assert.throws(() => logStandardNormalCdf(NaN), { code: "INVALID_NUMBER" });
  assert.throws(() => logStandardNormalCdf("0"), { code: "INVALID_NUMBER" });
  assert.throws(() => logStandardNormalSurvival(undefined), { code: "INVALID_NUMBER" });

  assert.equal(logDifferenceExp(-2, -Infinity), -2);
  assert.equal(logDifferenceExp(-2, -2), -Infinity);
  assert.throws(() => logDifferenceExp(-2, -1), { code: "INVALID_LOG_DIFFERENCE" });
  assert.throws(() => logDifferenceExp(NaN, -1), { code: "INVALID_NUMBER" });
});

test("normal interval probability handles reversed, equal, and infinite bounds", () => {
  assert.throws(() => logNormalIntervalProbability(1, 0, 0, 1), { code: "INVALID_INTERVAL" });
  assert.equal(logNormalIntervalProbability(0.5, 0.5, 0, 1), -Infinity);
  assert.equal(
    logNormalIntervalProbability(-Infinity, 0.5, 0, 1),
    logStandardNormalCdf(0.5),
  );
  assert.equal(
    logNormalIntervalProbability(0.5, Infinity, 0, 1),
    logStandardNormalSurvival(0.5),
  );
  assert.ok(Number.isFinite(logNormalIntervalProbability(-1, 1, 0, 1)));
  assert.ok(Number.isFinite(logNormalIntervalProbability(0.5, 1.5, 0, 1)));
  assert.throws(() => logNormalIntervalProbability(0, 1, 0, 0), { code: "INVALID_SIGMA" });
});

test("censored likelihood accepts every censoring descriptor and alias", () => {
  const exact = censoredGaussianLogLikelihood({ censoring: "exact", value: 0 }, 0, 1);
  assert.equal(censoredGaussianLogLikelihood({ censoring: "none", value: 0 }, 0, 1), exact);
  assert.equal(censoredGaussianLogLikelihood({ censoring: "uncensored", value: 0 }, 0, 1), exact);
  assert.equal(censoredGaussianLogLikelihood({ censoring: "observed", value: 0 }, 0, 1), exact);
  assert.equal(censoredGaussianLogLikelihood({ censorType: "exact", value: 0 }, 0, 1), exact);
  assert.equal(censoredGaussianLogLikelihood({ censoring: { type: "exact", value: 0 } }, 0, 1), exact);

  const left = censoredGaussianLogLikelihood({ censoring: "left", upper: 0 }, 0, 1);
  for (const alias of ["left_censored", "below", "<"]) {
    assert.equal(censoredGaussianLogLikelihood({ censoring: alias, upper: 0 }, 0, 1), left);
  }
  assert.equal(censoredGaussianLogLikelihood({ censoring: { type: "left", upper: 0 } }, 0, 1), left);
  assert.equal(censoredGaussianLogLikelihood({ censoring: "left", limit: 0 }, 0, 1), left);
  assert.equal(censoredGaussianLogLikelihood({ censoring: { type: "left", limit: 0 } }, 0, 1), left);

  const right = censoredGaussianLogLikelihood({ censoring: "right", lower: 0 }, 0, 1);
  for (const alias of ["right_censored", "above", ">"]) {
    assert.equal(censoredGaussianLogLikelihood({ censoring: alias, lower: 0 }, 0, 1), right);
  }
  assert.equal(censoredGaussianLogLikelihood({ censoring: { type: "right", lower: 0 } }, 0, 1), right);
  assert.equal(censoredGaussianLogLikelihood({ censoring: "right", limit: 0 }, 0, 1), right);
  assert.equal(censoredGaussianLogLikelihood({ censoring: { type: "right", limit: 0 } }, 0, 1), right);

  const interval = censoredGaussianLogLikelihood({ censoring: "interval_censored", lower: -1, upper: 1 }, 0, 1);
  assert.equal(censoredGaussianLogLikelihood({ censoringType: "interval_censored", lower: -1, upper: 1 }, 0, 1), interval);
  assert.equal(censoredGaussianLogLikelihood({ censoring: "interval_censored", interval: [-1, 1] }, 0, 1), interval);
  assert.equal(censoredGaussianLogLikelihood({ censoring: { type: "interval_censored", bounds: { lower: -1, upper: 1 } } }, 0, 1), interval);
  assert.equal(censoredGaussianLogLikelihood({ censoring: "interval_censored", lowerBound: -1, upperBound: 1 }, 0, 1), interval);

  assert.throws(() => censoredGaussianLogLikelihood(null, 0, 1), { code: "INVALID_OBSERVATION" });
  assert.throws(() => censoredGaussianLogLikelihood([], 0, 1), { code: "INVALID_OBSERVATION" });
  assert.throws(() => censoredGaussianLogLikelihood("exact", 0, 1), { code: "INVALID_OBSERVATION" });
  assert.throws(() => censoredGaussianLogLikelihood({ censoring: "weird" }, 0, 1), { code: "INVALID_CENSORING_TYPE" });
});

test("summed Gaussian likelihood supports per-observation sigma and numeric rows", () => {
  const observations = [
    0,
    { censoring: "left", upper: 0, sigma: 2 },
    { censoring: "exact", value: 1 },
  ];
  const predictions = [0, 0, 1];
  const total = sumGaussianLogLikelihood(observations, predictions, 1);
  assert.ok(Number.isFinite(total));
  const withFunction = sumGaussianLogLikelihood(observations, predictions, (row, index) => index + 1);
  assert.ok(Number.isFinite(withFunction));
  assert.throws(() => sumGaussianLogLikelihood("x", predictions, 1), { code: "INVALID_ARRAY" });
  assert.throws(() => sumGaussianLogLikelihood([0], [0, 1], 1), { code: "LENGTH_MISMATCH" });
});

test("DatasetSplitError defaults path to null and keeps explicit details", () => {
  const bare = new DatasetSplitError("BARE", "No details.");
  assert.equal(bare.name, "DatasetSplitError");
  assert.equal(bare.code, "BARE");
  assert.equal(bare.path, null);
  assert.equal(bare.actual, undefined);
  const detailed = new DatasetSplitError("DETAILED", "Details.", { path: "dataset", actual: 7 });
  assert.equal(detailed.path, "dataset");
  assert.equal(detailed.actual, 7);
});

test("dataset split rejects malformed datasets, identities, and roles", async () => {
  for (const value of [null, undefined, [], "dataset", 42]) {
    await assert.rejects(() => createDatasetSplit(value), { code: "INVALID_DATASET" });
  }
  await assert.rejects(() => createDatasetSplit({}), { code: "INVALID_DATASET" });
  await assert.rejects(() => createDatasetSplit({ metadata: { datasetId: "d" } }), { code: "INVALID_DATASET" });
  await assert.rejects(
    () => createDatasetSplit({ metadata: { datasetId: "d" }, observations: "x" }),
    { code: "INVALID_DATASET" },
  );
  await assert.rejects(
    () => createDatasetSplit({ metadata: { datasetId: "" }, observations: [] }),
    { code: "INVALID_DATASET_ID" },
  );
  await assert.rejects(
    () => createDatasetSplit({ metadata: { datasetId: 42 }, observations: [] }),
    { code: "INVALID_DATASET_ID" },
  );
  await assert.rejects(
    () => createDatasetSplit(dataset([null])),
    { code: "INVALID_OBSERVATION" },
  );
  await assert.rejects(
    () => createDatasetSplit(dataset([[]])),
    { code: "INVALID_OBSERVATION" },
  );
  await assert.rejects(
    () => createDatasetSplit(dataset([{ ...observation("o1", "u1", "training"), observationId: "" }])),
    { code: "INVALID_OBSERVATION_IDENTITY" },
  );
  await assert.rejects(
    () => createDatasetSplit(dataset([{ ...observation("o1", "u1", "training"), independentUnitId: 7 }])),
    { code: "INVALID_OBSERVATION_IDENTITY" },
  );
  await assert.rejects(
    () => createDatasetSplit(dataset([observation("o1", "u1", "test")])),
    { code: "INVALID_ROLE" },
  );
});

test("dataset split accepts null-prototype records and validates fingerprints and strategy", async () => {
  const nullProtoDataset = Object.assign(Object.create(null), {
    metadata: { datasetId: "null-proto" },
    observations: [observation("o1", "u1", "training")],
  });
  const split = await createDatasetSplit(nullProtoDataset);
  assert.equal(split.sourceDatasetId, "null-proto");
  assert.match(split.splitFingerprint, /^[0-9a-f]{64}$/);

  const input = dataset([observation("o1", "u1", "training")]);
  await assert.rejects(
    () => createDatasetSplit(input, { sourceDatasetFingerprint: "abc" }),
    { code: "INVALID_SOURCE_FINGERPRINT" },
  );
  await assert.rejects(
    () => createDatasetSplit(input, { sourceDatasetFingerprint: 42 }),
    { code: "INVALID_SOURCE_FINGERPRINT" },
  );
  await assert.rejects(
    () => createDatasetSplit(input, { strategy: "" }),
    { code: "INVALID_SPLIT_STRATEGY" },
  );
  await assert.rejects(
    () => createDatasetSplit(input, { strategy: 42 }),
    { code: "INVALID_SPLIT_STRATEGY" },
  );
});

test("split overlap validation rejects malformed manifests and duplicate units", () => {
  for (const value of [null, undefined, [], "split", { roles: null }, { roles: [] }]) {
    assert.throws(() => assertNoSplitOverlap(value), { code: "INVALID_SPLIT" });
  }
  const validRoles = {
    training: { independentUnitIds: [] },
    development: { independentUnitIds: [] },
    validation: { independentUnitIds: [] },
  };
  assert.throws(
    () => assertNoSplitOverlap({ roles: { ...validRoles, training: null } }),
    { code: "INVALID_SPLIT_ROLE" },
  );
  assert.throws(
    () => assertNoSplitOverlap({ roles: { ...validRoles, training: { independentUnitIds: "u1" } } }),
    { code: "INVALID_SPLIT_ROLE" },
  );
  assert.throws(
    () => assertNoSplitOverlap({ roles: { ...validRoles, training: { independentUnitIds: [""] } } }),
    { code: "INVALID_INDEPENDENT_UNIT_ID" },
  );
  assert.throws(
    () => assertNoSplitOverlap({ roles: { ...validRoles, training: { independentUnitIds: [42] } } }),
    { code: "INVALID_INDEPENDENT_UNIT_ID" },
  );
  assert.throws(
    () => assertNoSplitOverlap({ roles: { ...validRoles, training: { independentUnitIds: ["u1", "u1"] } } }),
    { code: "DUPLICATE_SPLIT_UNIT" },
  );
});

test("ratio assignment validates ratios, unknown roles, seeds, and defaults", () => {
  const input = dataset(Array.from({ length: 10 }, (_, index) => observation(`o${index}`, `u${index}`, "training")));
  for (const ratios of [[], "x", 42]) {
    assert.throws(() => assignSplitRolesByIndependentUnit(input, { ratios }), { code: "INVALID_SPLIT_RATIOS" });
  }
  assert.throws(
    () => assignSplitRolesByIndependentUnit(input, { ratios: { training: -0.1, development: 0.5, validation: 0.6 } }),
    { code: "INVALID_SPLIT_RATIO" },
  );
  assert.throws(
    () => assignSplitRolesByIndependentUnit(input, { ratios: { training: NaN, development: 0.5, validation: 0.5 } }),
    { code: "INVALID_SPLIT_RATIO" },
  );
  assert.throws(
    () => assignSplitRolesByIndependentUnit(input, { ratios: { training: 1.1, development: 0, validation: 0 } }),
    { code: "INVALID_SPLIT_RATIO" },
  );
  assert.throws(
    () => assignSplitRolesByIndependentUnit(input, { ratios: { training: 0.7, development: 0.15 } }),
    { code: "INVALID_SPLIT_RATIO" },
  );
  assert.throws(
    () => assignSplitRolesByIndependentUnit(input, {
      ratios: { training: 0.7, development: 0.15, validation: 0.15, extra: 0 },
    }),
    { code: "UNKNOWN_SPLIT_ROLE" },
  );
  assert.throws(
    () => assignSplitRolesByIndependentUnit(input, {
      ratios: { training: 0.5, development: 0.25, validation: 0.25 },
      seed: "",
    }),
    { code: "INVALID_SPLIT_SEED" },
  );
  assert.throws(
    () => assignSplitRolesByIndependentUnit(input, {
      ratios: { training: 0.5, development: 0.25, validation: 0.25 },
      seed: 42,
    }),
    { code: "INVALID_SPLIT_SEED" },
  );

  const defaulted = assignSplitRolesByIndependentUnit(input);
  const counts = { training: 0, development: 0, validation: 0 };
  for (const row of defaulted.observations) counts[row.role] += 1;
  assert.deepEqual(counts, { training: 7, development: 2, validation: 1 });
});

test("validateDatasetSplit reports missing or malformed fingerprints", async () => {
  const roles = {
    training: { independentUnitIds: ["u1"] },
    development: { independentUnitIds: [] },
    validation: { independentUnitIds: [] },
  };
  const missing = await validateDatasetSplit({ roles });
  assert.equal(missing.valid, false);
  assert.deepEqual(missing.errors, [{ code: "INVALID_SPLIT_FINGERPRINT", path: "split.splitFingerprint" }]);
  const malformed = await validateDatasetSplit({ roles, splitFingerprint: "abc" });
  assert.equal(malformed.valid, false);
  assert.equal(malformed.errors[0].code, "INVALID_SPLIT_FINGERPRINT");
});
