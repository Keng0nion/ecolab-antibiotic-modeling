/**
 * Contract tests for the locked-validation rejection paths.
 *
 * `validateLockedPlan` is the gate that stops a caller from turning a holdout
 * evaluation into a fit. Each error code below is part of that contract: the
 * app and the CLI surface the code, and the analysis manifest records the
 * outcome. A renamed code, a reordered check or a swallowed branch is a
 * behaviour change, so every case asserts both the code and the message text.
 *
 * The table is data-driven on purpose: one row per contract, so a missing row
 * is visible in review rather than hidden inside a long procedural test.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { fingerprintValue, validateLockedPlan } from "../validation.js";

const observations = [
  { id: "v1", role: "validation", independentUnitId: "validation-batch-1", value: 2, x: 1 },
  { id: "v2", role: "validation", independentUnitId: "validation-batch-2", value: 4, x: 2 },
];

function plan() {
  return {
    id: "locked-plan",
    locked: true,
    datasetFingerprint: "dataset:v1",
    splitFingerprint: "split:v1",
    parameters: { slope: 2 },
    errorModel: { kind: "fixed_gaussian", sigma: 0.5 },
    exclusions: [],
    metrics: ["macro_rmse", "pooled_rmse", "mae"],
    validationIndependentUnitIds: ["validation-batch-1", "validation-batch-2"],
  };
}

function validOptions() {
  return {
    plan: plan(),
    observations: structuredClone(observations),
    datasetFingerprint: "dataset:v1",
    splitFingerprint: "split:v1",
    trainingIndependentUnitIds: ["training-batch-1"],
    predictor: ({ slope }, observation) => slope * observation.x,
  };
}

/** The split fingerprint the module itself would compute for a split object. */
function splitFingerprintOf(split) {
  const fingerprintable = {};
  for (const [key, value] of Object.entries(split)) {
    if (key !== "splitFingerprint") fingerprintable[key] = value;
  }
  return fingerprintValue(fingerprintable);
}

/** Attach a split object while keeping the locked fingerprints consistent. */
function withSplit(options, split) {
  options.split = split;
  options.plan.splitFingerprint = splitFingerprintOf(split);
  return options;
}

function rejects(options, expected) {
  assert.throws(
    () => validateLockedPlan(options),
    (error) => {
      assert.equal(error.code, expected.code, `expected ${expected.code}, received ${error.code}: ${error.message}`);
      if (expected.message instanceof RegExp) assert.match(error.message, expected.message);
      else if (expected.message !== undefined) assert.equal(error.message, expected.message);
      return true;
    },
  );
}

const cases = [
  {
    name: "a non-object options argument",
    mutate: () => null,
    expect: { code: "INVALID_OPTIONS", message: "validateLockedPlan requires an options object." },
  },
  {
    name: "parameters supplied at validation time",
    mutate: (options) => Object.assign(options, { parameters: { slope: 99 } }),
    expect: { code: "VALIDATION_PARAMETER_OVERRIDE", message: /use the locked plan parameters/u },
  },
  {
    name: "a plan field supplied at validation time",
    mutate: (options) => Object.assign(options, { metrics: ["mae"] }),
    expect: { code: "VALIDATION_PLAN_OVERRIDE", message: /^metrics cannot be supplied at validation time/u },
  },
  {
    name: "a missing plan",
    mutate: (options) => { options.plan = undefined; },
    expect: { code: "LOCKED_PLAN_REQUIRED", message: "A locked validation plan is required." },
  },
  {
    name: "a plan that is not marked locked",
    mutate: (options) => { options.plan.locked = false; },
    expect: { code: "PLAN_NOT_LOCKED", message: "Validation plan must be explicitly locked before validation." },
  },
  {
    name: "a blank dataset fingerprint in the plan",
    mutate: (options) => { options.plan.datasetFingerprint = ""; },
    expect: { code: "DATASET_FINGERPRINT_REQUIRED", message: "Locked plan must contain datasetFingerprint." },
  },
  {
    name: "a missing split fingerprint in the plan",
    mutate: (options) => { options.plan.splitFingerprint = undefined; },
    expect: { code: "SPLIT_FINGERPRINT_REQUIRED", message: "Locked plan must contain splitFingerprint." },
  },
  {
    name: "parameters that are not an object",
    mutate: (options) => { options.plan.parameters = []; },
    expect: { code: "LOCKED_PARAMETERS_REQUIRED", message: "Locked plan must contain fixed parameters." },
  },
  {
    name: "a missing error model",
    mutate: (options) => { delete options.plan.errorModel; },
    expect: { code: "LOCKED_ERROR_MODEL_REQUIRED", message: /fixed errorModel declaration/u },
  },
  {
    name: "exclusions that are not an array",
    mutate: (options) => { options.plan.exclusions = "v1"; },
    expect: { code: "LOCKED_EXCLUSIONS_REQUIRED", message: /even if empty/u },
  },
  {
    name: "an empty metric declaration",
    mutate: (options) => { options.plan.metrics = []; },
    expect: { code: "LOCKED_METRICS_REQUIRED", message: "Locked plan must contain predeclared metrics." },
  },
  {
    name: "an optimizer smuggled into the plan",
    mutate: (options) => { options.plan.optimizer = { kind: "nelder-mead" }; },
    expect: { code: "OPTIMIZATION_FORBIDDEN", message: /^Locked validation plan cannot contain optimizer\.$/u },
  },
  {
    name: "an empty observation list",
    mutate: (options) => { options.observations = []; },
    expect: { code: "INVALID_OBSERVATIONS", message: "observations must be a non-empty array." },
  },
  {
    name: "a non-object observation",
    mutate: (options) => { options.observations = [null]; },
    expect: { code: "INVALID_OBSERVATION", message: "observations[0] must be an object." },
  },
  {
    name: "training data presented as validation data",
    mutate: (options) => { options.observations[0].role = "training"; },
    expect: { code: "TRAINING_DATA_IN_VALIDATION", message: "observations[0] is training data." },
  },
  {
    name: "an observation with no validation role",
    mutate: (options) => { options.observations[0].role = "exploratory"; },
    expect: { code: "VALIDATION_ROLE_REQUIRED", message: /must be explicitly marked as validation data/u },
  },
  {
    name: "an observation with no independent unit",
    mutate: (options) => { options.observations[0].independentUnitId = "  "; },
    expect: { code: "INDEPENDENT_UNIT_REQUIRED", message: /must specify independentUnitId/u },
  },
  {
    name: "a dataset fingerprint that disagrees with the plan",
    mutate: (options) => { options.datasetFingerprint = "dataset:other"; },
    expect: { code: "DATASET_FINGERPRINT_MISMATCH", message: /dataset fingerprint does not match/u },
  },
  {
    name: "a split fingerprint that disagrees with the plan",
    mutate: (options) => { options.splitFingerprint = "split:other"; },
    expect: { code: "SPLIT_FINGERPRINT_MISMATCH", message: /split fingerprint does not match/u },
  },
  {
    name: "a split record whose own fingerprint was edited",
    mutate: (options) => {
      options.split = { splitFingerprint: "split:forged", roles: {} };
    },
    expect: { code: "SPLIT_RECORD_FINGERPRINT_MISMATCH", message: /no longer matches its recorded fingerprint/u },
  },
  {
    name: "a split taken from a different dataset",
    mutate: (options) => withSplit(options, {
      sourceDatasetFingerprint: "dataset:other",
      roles: { training: { independentUnitIds: ["training-batch-1"] } },
    }),
    expect: { code: "SPLIT_DATASET_FINGERPRINT_MISMATCH", message: /does not belong to the verified validation dataset/u },
  },
  {
    name: "training and validation units that overlap",
    mutate: (options) => { options.trainingIndependentUnitIds = ["validation-batch-1"]; },
    expect: { code: "INDEPENDENT_UNIT_LEAKAGE", message: /Training and validation independent units overlap/u },
  },
  {
    name: "validation units that changed since the plan was locked",
    mutate: (options) => { options.plan.validationIndependentUnitIds = ["validation-batch-1"]; },
    expect: { code: "VALIDATION_UNITS_CHANGED", message: /do not match the locked plan/u },
  },
  {
    name: "no training unit list at all",
    mutate: (options) => { delete options.trainingIndependentUnitIds; },
    expect: { code: "TRAINING_UNITS_REQUIRED", message: /Training independent unit IDs are required/u },
  },
  {
    name: "a blank training unit ID",
    mutate: (options) => { options.trainingIndependentUnitIds = [""]; },
    expect: { code: "INVALID_TRAINING_UNIT", message: "trainingIndependentUnitIds[0] is invalid." },
  },
  {
    name: "a duplicated unit inside one split role",
    mutate: (options) => withSplit(options, {
      roles: { training: { independentUnitIds: ["a", "a"] } },
    }),
    expect: { code: "DUPLICATE_SPLIT_UNIT", message: /is duplicated within split role training/u },
  },
  {
    name: "a non-string unit inside a split role",
    mutate: (options) => withSplit(options, {
      roles: { training: { independentUnitIds: [42] } },
    }),
    expect: { code: "INVALID_SPLIT_UNIT", message: /split\.roles\.training contains an invalid unit ID/u },
  },
  {
    name: "a unit shared across two split roles",
    mutate: (options) => withSplit(options, {
      roles: {
        training: { independentUnitIds: ["shared"] },
        validation: { independentUnitIds: ["shared"] },
      },
    }),
    expect: { code: "INDEPENDENT_UNIT_LEAKAGE", message: /appears in both training and validation/u },
  },
  {
    name: "an exclusion that identifies nothing",
    mutate: (options) => { options.plan.exclusions = [{}]; },
    expect: { code: "INVALID_LOCKED_EXCLUSION", message: /Every locked exclusion must identify an observation/u },
  },
  {
    name: "an exclusion for an observation that is not present",
    mutate: (options) => { options.plan.exclusions = ["v9"]; },
    expect: { code: "LOCKED_EXCLUSION_NOT_FOUND", message: "Locked exclusion v9 is not present in the validation data." },
  },
  {
    name: "exclusions that remove every validation observation",
    mutate: (options) => { options.plan.exclusions = ["v1", "v2"]; },
    expect: { code: "NO_INCLUDED_VALIDATION_DATA", message: /remove all validation observations/u },
  },
  {
    name: "an unsupported metric name",
    mutate: (options) => { options.plan.metrics = ["bogus_metric"]; },
    expect: { code: "INVALID_LOCKED_METRIC", message: "Unsupported locked metric: bogus_metric." },
  },
  {
    name: "a non-string metric name",
    mutate: (options) => { options.plan.metrics = [42]; },
    expect: { code: "INVALID_LOCKED_METRIC", message: "Locked metric names must be strings." },
  },
  {
    name: "no predictor or evaluator",
    mutate: (options) => { delete options.predictor; },
    expect: { code: "PREDICTOR_REQUIRED", message: /requires a predictor or evaluator callback/u },
  },
  {
    name: "a predictor that returns the wrong number of predictions",
    // `predictor` is mapped per observation, so only `evaluator` can return a
    // whole array whose length disagrees with the observation count.
    mutate: (options) => {
      delete options.predictor;
      options.evaluator = () => [1];
    },
    expect: { code: "INVALID_EVALUATOR_RESULT", message: /one prediction per included observation/u },
  },
  {
    name: "a predictor that returns a non-finite value",
    mutate: (options) => { options.predictor = (parameters, observation, index) => (index === 0 ? 1 : Number.NaN); },
    expect: { code: "INVALID_PREDICTION", message: "prediction 1 must be finite." },
  },
  {
    name: "an evidence qualification that is not an object",
    mutate: (options) => { options.evidenceQualification = "yes"; },
    expect: { code: "INVALID_VALIDATION_EVIDENCE_QUALIFICATION", message: /must be a plain object when supplied/u },
  },
  {
    name: "a non-boolean evidence qualification field",
    mutate: (options) => { options.evidenceQualification = { eligibleAsValidationEvidence: "yes" }; },
    expect: { code: "INVALID_VALIDATION_EVIDENCE_QUALIFICATION", message: /eligibleAsValidationEvidence must be boolean/u },
  },
  {
    name: "evidence declared eligible without documented independent units",
    mutate: (options) => {
      options.evidenceQualification = { independentUnitsDocumented: false, eligibleAsValidationEvidence: true };
    },
    expect: { code: "CONFLICTING_VALIDATION_EVIDENCE_QUALIFICATION", message: /cannot be marked eligible/u },
  },
  {
    name: "a dataset whose observations are not an array",
    mutate: (options) => { options.dataset = { observations: "rows" }; },
    expect: { code: "INVALID_DATASET", message: "dataset.observations must be an array." },
  },
  {
    name: "validation observations that no longer match the verified dataset",
    mutate: (options) => {
      options.dataset = {
        observations: [
          { id: "v1", role: "validation", independentUnitId: "validation-batch-1", value: 2, x: 1 },
          { id: "v2", role: "validation", independentUnitId: "validation-batch-2", value: 99, x: 2 },
        ],
      };
    },
    expect: { code: "VALIDATION_OBSERVATIONS_CHANGED", message: /do not match the verified dataset/u },
  },
  {
    name: "validation observation IDs that no longer match the locked split",
    mutate: (options) => withSplit(options, {
      roles: { validation: { independentUnitIds: ["validation-batch-1", "validation-batch-2"], observationIds: ["v1"] } },
    }),
    expect: { code: "VALIDATION_OBSERVATIONS_CHANGED", message: /do not match the verified split/u },
  },
];

for (const contract of cases) {
  test(`rejects ${contract.name} with ${contract.expect.code}`, () => {
    const base = validOptions();
    const returned = contract.mutate(base);
    // A row either mutates in place (returns undefined) or returns a
    // replacement options object, including `null` for the non-object case.
    const options = returned === undefined ? base : returned;
    rejects(options, contract.expect);
  });
}

test("the accepted path still reports a procedural holdout evaluation", () => {
  const result = validateLockedPlan(validOptions());
  assert.equal(result.role, "locked_holdout_evaluation");
  assert.equal(result.fittedOnThisData, false);
  assert.equal(result.parametersAltered, false);
  assert.equal(result.observationCount, 2);
});
