import test from "node:test";
import assert from "node:assert/strict";
import { simulatePiecewise } from "../../model.js";
import {
  KILL_MEASUREMENT_TYPE,
  assertKillDataset,
  classifyKillProfile,
  restartKillProfileFit,
  runKillWorkflow,
  unitGrowthRateIdentifiability,
} from "../kill-workflow.js";

const CONDITIONS = {
  organism: "Neisseria gonorrhoeae",
  medium: "GC liquid medium",
  temperatureC: 37,
  treatment: "ciprofloxacin time-kill",
  antibioticExposure: true,
};

const TRUE_PARAMS = {
  StrainA: { psiMax: 0.35, psiMin: -2.5, zMic: 0.05, kappa: 1.2, n0: 6.0, sigma: 0.05 },
};

const CONCENTRATIONS = [0.01, 0.05, 0.2, 0.5];
const TIMES = [0, 1, 2, 3, 4];
const ROLE_BY_CONC = { 0.01: "training", 0.05: "training", 0.2: "validation", 0.5: "validation" };

function syntheticModel(params) {
  return {
    ref: { modelId: "ecolab.single-population.regoes-logistic", modelVersion: "1.0.0", parameterSetId: "test", parameterSetVersion: "test" },
    warnings: [],
    parameters: {
      psiMaxLog10PerHour: params.psiMax,
      carryingCapacityLog10CfuPerMl: 9.5,
      drugs: {
        ciprofloxacin: {
          zMicMgPerL: params.zMic,
          hillKappa: params.kappa,
          psiMinLog10PerHour: params.psiMin,
        },
      },
    },
  };
}

function makeObservation(strain, unitId, role, timeHours, concentration, value, censored) {
  return {
    observationId: `${unitId}|t=${timeHours}`,
    seriesId: unitId,
    independentUnitId: unitId,
    role,
    timeHours,
    drugId: "ciprofloxacin",
    concentrationMgPerL: concentration,
    measurementType: KILL_MEASUREMENT_TYPE,
    value,
    censoring: censored ? "left" : "none",
    censoringBounds: censored ? { upper: 2 } : null,
    replicate: "synthetic",
    conditions: { ...CONDITIONS, strain },
  };
}

function syntheticDataset() {
  const observations = [];
  let index = 0;
  for (const [strain, truth] of Object.entries(TRUE_PARAMS)) {
    for (const concentration of CONCENTRATIONS) {
      const unitId = `${strain}|C=${concentration}`;
      const role = ROLE_BY_CONC[concentration];
      const model = syntheticModel(truth);
      const sim = simulatePiecewise(model, {
        protocol: {
          kind: "piecewise_constant",
          drugId: "ciprofloxacin",
          segments: [{
            start: { value: 0, unit: "h" },
            end: { value: 4, unit: "h" },
            concentration: { value: concentration, unit: "mg/L" },
          }],
        },
        sampleTimes: TIMES.map((value) => ({ value, unit: "h" })),
        initialState: { populationDensity: { value: 10 ** truth.n0, unit: "CFU/mL" } },
      });
      for (const row of sim.trajectory) {
        const noise = 0.03 * Math.sin(index * 12.9898);
        index += 1;
        const value = row.latentLog10PopulationDensity + noise;
        const censored = value < 2.0;
        observations.push(makeObservation(strain, unitId, role, row.timeHours, concentration, censored ? 2 : value, censored));
      }
    }
  }
  return {
    schemaVersion: "1.0.0",
    kind: "observation-dataset",
    metadata: {
      datasetId: "synthetic-kill-curves",
      title: "Synthetic ciprofloxacin time-kill curves",
      conditions: { ...CONDITIONS },
    },
    observations,
  };
}

function clone(dataset) {
  return JSON.parse(JSON.stringify(dataset));
}

function expectCode(fn, code) {
  assert.throws(fn, (error) => error.name === "KillWorkflowError" && error.code === code);
}

test("assertKillDataset rejects malformed containers and metadata", () => {
  expectCode(() => assertKillDataset(null), "INVALID_WORKFLOW_INPUT");
  expectCode(() => assertKillDataset([]), "INVALID_WORKFLOW_INPUT");
  expectCode(() => assertKillDataset({ metadata: null, observations: [] }), "INVALID_WORKFLOW_INPUT");
  expectCode(() => assertKillDataset({ metadata: {}, observations: [] }), "EMPTY_DATASET");
  expectCode(() => assertKillDataset({ metadata: {}, observations: "nope" }), "EMPTY_DATASET");
  const missingOrganism = clone(syntheticDataset());
  delete missingOrganism.metadata.conditions.organism;
  delete missingOrganism.observations[0].conditions.organism;
  expectCode(() => assertKillDataset(missingOrganism), "MISSING_REQUIRED_CONDITION");
  const missingTemperature = clone(syntheticDataset());
  delete missingTemperature.metadata.conditions.temperatureC;
  delete missingTemperature.observations[0].conditions.temperatureC;
  expectCode(() => assertKillDataset(missingTemperature), "MISSING_REQUIRED_CONDITION");
});

test("assertKillDataset fills dataset-level conditions from the first observation", () => {
  const dataset = clone(syntheticDataset());
  delete dataset.metadata.conditions;
  const facts = assertKillDataset(dataset);
  assert.equal(facts.maximumTimeHours, 4);
  assert.equal(facts.units.size, 4);
  assert.deepEqual(facts.incompleteUnits, []);
});

test("assertKillDataset validates per-observation fields", () => {
  const badRole = clone(syntheticDataset());
  badRole.observations[0].role = "test";
  expectCode(() => assertKillDataset(badRole), "INCOMPLETE_TRAINING_VALIDATION_ROLES");

  const negativeTime = clone(syntheticDataset());
  negativeTime.observations[0].timeHours = -1;
  expectCode(() => assertKillDataset(negativeTime), "NEGATIVE_TIME_FORBIDDEN");

  const nonFiniteTime = clone(syntheticDataset());
  nonFiniteTime.observations[0].timeHours = Number.NaN;
  expectCode(() => assertKillDataset(nonFiniteTime), "INVALID_WORKFLOW_NUMBER");

  const nonFiniteValue = clone(syntheticDataset());
  nonFiniteValue.observations[0].value = Number.POSITIVE_INFINITY;
  expectCode(() => assertKillDataset(nonFiniteValue), "INVALID_WORKFLOW_NUMBER");

  const badCensoringBounds = clone(syntheticDataset());
  badCensoringBounds.observations[0].censoring = "left";
  badCensoringBounds.observations[0].censoringBounds = {};
  expectCode(() => assertKillDataset(badCensoringBounds), "INVALID_WORKFLOW_NUMBER");

  const emptyDrug = clone(syntheticDataset());
  emptyDrug.observations[0].drugId = "  ";
  expectCode(() => assertKillDataset(emptyDrug), "INVALID_WORKFLOW_STRING");

  const negativeConcentration = clone(syntheticDataset());
  negativeConcentration.observations[0].concentrationMgPerL = -0.5;
  expectCode(() => assertKillDataset(negativeConcentration), "NEGATIVE_CONCENTRATION");

  const missingStrain = clone(syntheticDataset());
  delete missingStrain.observations[0].conditions.strain;
  expectCode(() => assertKillDataset(missingStrain), "MISSING_REQUIRED_CONDITION");

  const mismatchedOrganism = clone(syntheticDataset());
  mismatchedOrganism.observations[0].conditions.organism = "Escherichia coli";
  expectCode(() => assertKillDataset(mismatchedOrganism), "DATASET_CONDITION_MISMATCH");

  const mismatchedMedium = clone(syntheticDataset());
  mismatchedMedium.observations[0].conditions.medium = "LB";
  expectCode(() => assertKillDataset(mismatchedMedium), "DATASET_CONDITION_MISMATCH");

  const mismatchedTemperature = clone(syntheticDataset());
  mismatchedTemperature.observations[0].conditions.temperatureC = 30;
  expectCode(() => assertKillDataset(mismatchedTemperature), "DATASET_CONDITION_MISMATCH");

  const nonRecordObservation = clone(syntheticDataset());
  nonRecordObservation.observations[0] = null;
  expectCode(() => assertKillDataset(nonRecordObservation), "INVALID_WORKFLOW_INPUT");

  const missingBounds = clone(syntheticDataset());
  missingBounds.observations[0].censoring = "left";
  missingBounds.observations[0].censoringBounds = null;
  expectCode(() => assertKillDataset(missingBounds), "INVALID_WORKFLOW_NUMBER");
});

test("assertKillDataset enforces exposure consistency and non-zero exposure", () => {
  const mixedExposure = clone(syntheticDataset());
  mixedExposure.observations[0].conditions.antibioticExposure = false;
  expectCode(() => assertKillDataset(mixedExposure), "DATASET_EXPOSURE_MISMATCH");

  const noExposure = clone(syntheticDataset());
  for (const observation of noExposure.observations) observation.concentrationMgPerL = 0;
  expectCode(() => assertKillDataset(noExposure), "ANTIBIOTIC_EXPOSURE_MISSING");
});

test("assertKillDataset enforces strain grid, trajectory completeness and split rules", () => {
  const unitId = "StrainA|C=0.01";
  const noBaseline = clone(syntheticDataset());
  noBaseline.observations = noBaseline.observations.filter((o) => o.timeHours !== 0);
  expectCode(() => assertKillDataset(noBaseline), "INCOMPLETE_INDEPENDENT_UNIT_TRAJECTORY");

  const allValidation = clone(syntheticDataset());
  for (const observation of allValidation.observations) observation.role = "validation";
  expectCode(() => assertKillDataset(allValidation), "INCOMPLETE_TRAINING_VALIDATION_ROLES");

  const leaked = clone(syntheticDataset());
  leaked.observations.find((o) => o.independentUnitId === unitId && o.timeHours === 1).role = "validation";
  expectCode(() => assertKillDataset(leaked), "INDEPENDENT_UNIT_ROLE_LEAKAGE");

  const duplicated = clone(syntheticDataset());
  const duplicate = clone(duplicated.observations.find((o) => o.independentUnitId === unitId && o.timeHours === 1));
  duplicate.observationId = "dup";
  duplicated.observations.push(duplicate);
  expectCode(() => assertKillDataset(duplicated), "DUPLICATE_UNIT_TIME");

  const inconstant = clone(syntheticDataset());
  inconstant.observations.find((o) => o.independentUnitId === unitId && o.timeHours === 1).concentrationMgPerL = 0.02;
  expectCode(() => assertKillDataset(inconstant), "UNIT_DRUG_CONSTANCY");

  const missingUnitBaseline = clone(syntheticDataset());
  missingUnitBaseline.observations = missingUnitBaseline.observations
    .filter((o) => !(o.independentUnitId === unitId && o.timeHours === 0));
  expectCode(() => assertKillDataset(missingUnitBaseline), "INCOMPLETE_INDEPENDENT_UNIT_TRAJECTORY");

  const missingTail = clone(syntheticDataset());
  missingTail.observations = missingTail.observations
    .filter((o) => !(o.independentUnitId === unitId && o.timeHours === 4));
  expectCode(() => assertKillDataset(missingTail), "INCOMPLETE_INDEPENDENT_UNIT_TRAJECTORY");

  const twoInteriorGaps = clone(syntheticDataset());
  twoInteriorGaps.observations = twoInteriorGaps.observations
    .filter((o) => !(o.independentUnitId === unitId && (o.timeHours === 1 || o.timeHours === 2)));
  expectCode(() => assertKillDataset(twoInteriorGaps), "INCOMPLETE_INDEPENDENT_UNIT_TRAJECTORY");

  const strainOnlyTraining = clone(syntheticDataset());
  const strainB = strainOnlyTraining.observations
    .filter((o) => o.independentUnitId === "StrainA|C=0.01" || o.independentUnitId === "StrainA|C=0.05")
    .map((o) => ({
      ...o,
      observationId: o.observationId.replace("StrainA", "StrainB"),
      seriesId: o.seriesId.replace("StrainA", "StrainB"),
      independentUnitId: o.independentUnitId.replace("StrainA", "StrainB"),
      conditions: { ...o.conditions, strain: "StrainB" },
    }));
  strainOnlyTraining.observations.push(...strainB);
  expectCode(() => assertKillDataset(strainOnlyTraining), "STRAIN_SPLIT_INCOMPLETE");

  const singleDose = clone(syntheticDataset());
  for (const observation of singleDose.observations) observation.concentrationMgPerL = 0.05;
  expectCode(() => assertKillDataset(singleDose), "MIN_DOSE_LEVELS_PER_STRAIN");
});

test("classifyKillProfile covers insufficient, flat, monotone and interior shapes", () => {
  const insufficient = classifyKillProfile([
    { value: 0, negativeLogLikelihood: 1, converged: true },
    { value: 1, negativeLogLikelihood: 1, converged: false },
  ]);
  assert.equal(insufficient.status, "lower-unidentified");
  assert.equal(insufficient.trend, "insufficient_profile_points");
  assert.equal(insufficient.usablePointCount, 1);

  const flatLower = classifyKillProfile([
    { value: 0, negativeLogLikelihood: 5, converged: true },
    { value: 1, negativeLogLikelihood: 5, converged: true },
    { value: 2, negativeLogLikelihood: 5, converged: true },
  ]);
  assert.equal(flatLower.status, "lower-unidentified");
  assert.equal(flatLower.trend, "flat");

  const increasing = classifyKillProfile([
    { value: 0, negativeLogLikelihood: 1, converged: true },
    { value: 1, negativeLogLikelihood: 2, converged: true },
    { value: 2, negativeLogLikelihood: 3, converged: true },
  ]);
  assert.equal(increasing.status, "lower-unidentified");
  assert.equal(increasing.trend, "monotone_increasing_from_lower_limit");

  const decreasing = classifyKillProfile([
    { value: 0, negativeLogLikelihood: 3, converged: true },
    { value: 1, negativeLogLikelihood: 2, converged: true },
    { value: 2, negativeLogLikelihood: 1, converged: true },
  ]);
  assert.equal(decreasing.status, "upper-unidentified");
  assert.equal(decreasing.trend, "monotone_decreasing_to_upper_limit");

  const interior = classifyKillProfile([
    { value: 0, negativeLogLikelihood: 4, converged: true },
    { value: 1, negativeLogLikelihood: 1, converged: true },
    { value: 2, negativeLogLikelihood: 4, converged: true },
  ]);
  assert.equal(interior.status, "identified");
  assert.equal(interior.trend, "interior_profile_minimum");

  const upperBest = classifyKillProfile([
    { value: 0, negativeLogLikelihood: 4, converged: true },
    { value: 1, negativeLogLikelihood: 1, converged: true },
    { value: 2, negativeLogLikelihood: 3, converged: true },
    { value: 3, negativeLogLikelihood: 1, converged: true },
  ]);
  assert.equal(upperBest.status, "upper-unidentified");
  assert.equal(upperBest.trend, "best_supported_at_upper_limit");

  const lowerBest = classifyKillProfile([
    { value: 0, negativeLogLikelihood: 1, converged: true },
    { value: 1, negativeLogLikelihood: 3, converged: true },
    { value: 2, negativeLogLikelihood: 1, converged: true },
    { value: 3, negativeLogLikelihood: 4, converged: true },
  ]);
  assert.equal(lowerBest.status, "lower-unidentified");
  assert.equal(lowerBest.trend, "best_supported_at_lower_limit_or_profile_flat");
});

test("restartKillProfileFit reports grid consistency and stops on non-improving refits", () => {
  const fit = { objectiveValue: 10, converged: true, resolvedParameters: { a: 1 } };
  const consistent = restartKillProfileFit(
    fit,
    () => ({ a: { status: "ASSESSED" } }),
    () => { throw new Error("should not refit"); },
  );
  assert.equal(consistent.diagnostics.status, "GRID_CONSISTENT");
  assert.equal(consistent.diagnostics.restarts, 0);
  assert.equal(consistent.diagnostics.cycles.length, 1);

  const notConverged = restartKillProfileFit(
    { objectiveValue: 10, converged: false, resolvedParameters: { a: 1 } },
    () => ({ a: { status: "ASSESSED" } }),
    () => { throw new Error("should not refit"); },
  );
  assert.equal(notConverged.diagnostics.status, "NOT_ASSESSED");

  const unassessed = restartKillProfileFit(
    fit,
    () => ({ a: { status: "NOT_ASSESSED" } }),
    () => { throw new Error("should not refit"); },
  );
  assert.equal(unassessed.diagnostics.status, "NOT_ASSESSED");

  let refitCalls = 0;
  const noImprovement = restartKillProfileFit(
    fit,
    (current, candidates) => {
      candidates.push({ objective: 9, parameters: { a: 2 } });
      return { a: { status: "ASSESSED" } };
    },
    () => {
      refitCalls += 1;
      return { objectiveValue: 10, converged: true, resolvedParameters: { a: 2 } };
    },
  );
  assert.equal(refitCalls, 1);
  assert.equal(noImprovement.diagnostics.restarts, 0);
  assert.equal(noImprovement.diagnostics.cycles.length, 1);

  let improvingCalls = 0;
  const improved = restartKillProfileFit(
    fit,
    (current, candidates) => {
      if (current.objectiveValue > 5) candidates.push({ objective: current.objectiveValue - 1, parameters: { a: 2 } });
      return { a: { status: "ASSESSED" } };
    },
    () => {
      improvingCalls += 1;
      return { objectiveValue: 5, converged: true, resolvedParameters: { a: 2 } };
    },
    { maxRestarts: 2 }.maxRestarts,
  );
  assert.equal(improvingCalls, 1);
  assert.equal(improved.diagnostics.restarts, 1);
  assert.equal(improved.fit.objectiveValue, 5);
  assert.equal(improved.diagnostics.cycles.length, 2);

  let exhaustedCalls = 0;
  const exhausted = restartKillProfileFit(
    fit,
    (current, candidates) => {
      candidates.push({ objective: 1, parameters: { a: 3 } });
      return { a: { status: "ASSESSED" } };
    },
    (parameters, cycle) => {
      exhaustedCalls += 1;
      return { objectiveValue: 10 - (cycle + 1), converged: true, resolvedParameters: parameters };
    },
    2,
  );
  assert.equal(exhaustedCalls, 2);
  assert.equal(exhausted.diagnostics.restarts, 2);
  assert.equal(exhausted.diagnostics.cycles.length, 3);
});

test("unitGrowthRateIdentifiability reports insufficient and detection-limit groups", () => {
  const modelParameters = {
    psiMaxLog10PerHour: 0.35,
    carryingCapacityLog10CfuPerMl: 9.5,
    drugs: { ciprofloxacin: { psiMinLog10PerHour: -2.5, zMicMgPerL: 0.05, hillKappa: 1.2 } },
  };
  const context = {
    drugId: "ciprofloxacin",
    modelParameters,
    carryingCapacityLog10: 9.5,
    initialLog10PopulationDensity: 6,
    sigmaLog10Residual: 0.1,
  };
  const base = (timeHours, value, censoring = "none", upper = null) => ({
    independentUnitId: "u1",
    role: "training",
    timeHours,
    concentrationMgPerL: 0.05,
    value,
    censoring,
    censoringBounds: censoring === "left" ? { upper } : null,
  });

  const insufficient = unitGrowthRateIdentifiability([
    base(0, 6),
    base(1, 5.5),
    base(2, 2, "left", 2),
  ], context);
  assert.equal(insufficient.status, "NOT_IDENTIFIABLE");
  assert.equal(insufficient.basis, "insufficient_uncensored_observations");
  assert.equal(insufficient.uncensoredPostBaselineObservationCount, 1);
  assert.equal(insufficient.censoredObservationCount, 1);
  assert.equal(insufficient.modelNetGrowthRateLog10PerHour, null);

  const allAtLimit = unitGrowthRateIdentifiability([
    base(0, 6),
    base(1, 2, "left", 2),
    base(2, 2, "left", 2),
    base(3, 2, "left", 2),
  ], context);
  assert.equal(allAtLimit.status, "NOT_IDENTIFIABLE");
  assert.equal(allAtLimit.basis, "all_post_baseline_observations_at_detection_limit");
  assert.equal(allAtLimit.detectionLimitLog10, 2);

  const profiled = unitGrowthRateIdentifiability([
    base(0, 6),
    base(1, 5.6),
    base(2, 5.1),
    base(3, 4.7),
    base(4, 4.2),
  ], context);
  assert.ok(["identified", "lower-unidentified", "upper-unidentified"].includes(profiled.status));
  assert.equal(profiled.exactAtDetectionLimitCount, 0);
  assert.equal(profiled.exactAtLimitCensoredStatus, null);
  assert.equal(typeof profiled.modelNetGrowthRateLog10PerHour, "number");
  assert.equal(typeof profiled.modelWithinUnitSupport95, "boolean");
  assert.ok(profiled.compatibleRange95);

  const exactAtLimit = unitGrowthRateIdentifiability([
    base(0, 6),
    base(1, 5.6),
    base(2, 5.1),
    base(3, 2.0),
    base(4, 2, "left", 2),
  ], context);
  assert.equal(exactAtLimit.exactAtDetectionLimitCount, 1);
  assert.ok(["identified", "lower-unidentified", "upper-unidentified"].includes(exactAtLimit.declaredCensoringStatus));
  assert.ok(exactAtLimit.exactAtLimitCensoredStatus === null
    || ["identified", "lower-unidentified", "upper-unidentified"].includes(exactAtLimit.exactAtLimitCensoredStatus));
});

test("runKillWorkflow validates options and dataset input", async () => {
  await assert.rejects(() => runKillWorkflow(null), (error) => error.code === "INVALID_WORKFLOW_INPUT");
  await assert.rejects(() => runKillWorkflow({}), (error) => error.code === "DATASET_INPUT_REQUIRED");
  await assert.rejects(() => runKillWorkflow({ dataset: syntheticDataset(), seed: -1 }), (error) => error.code === "INVALID_UINT32_SEED");
  await assert.rejects(() => runKillWorkflow({ dataset: syntheticDataset(), seed: 1.5 }), (error) => error.code === "INVALID_UINT32_SEED");
  await assert.rejects(() => runKillWorkflow({ dataset: syntheticDataset(), carryingCapacityLog10CfuPerMl: Number.NaN }), (error) => error.code === "INVALID_WORKFLOW_NUMBER");
  await assert.rejects(() => runKillWorkflow({ datasetJson: "{}" }), (error) => error.code !== undefined);
});

test("runKillWorkflow honors callbacks and settings overrides", async () => {
  const phases = [];
  let checks = 0;
  const result = await runKillWorkflow({
    dataset: syntheticDataset(),
    seed: 424242,
    restarts: 1,
    bootstrapReplicates: 0,
    bootstrapMaxAttemptsMultiplier: 99,
    profileLikelihood: false,
    profileLikelihoodStrains: ["StrainA", 42, null],
    profilePoints: 3,
    applicationVersion: "9.9.9",
    carryingCapacityLog10CfuPerMl: 9.8,
    datasetFormat: "object",
    runtime: { check: async () => { checks += 1; } },
    onProgress: (event) => phases.push(event.phase),
  });
  assert.equal(result.applicationVersion, "9.9.9");
  assert.equal(result.datasetId, "synthetic-kill-curves");
  assert.equal(result.carryingCapacityLog10CfuPerMl, 9.8);
  assert.equal(result.runMetadata.settings.bootstrapMaxAttemptsMultiplier, 20);
  assert.equal(result.runMetadata.settings.profilePoints, 5);
  assert.deepEqual(result.runMetadata.settings.profileLikelihoodStrains, ["StrainA"]);
  assert.equal(result.runMetadata.settings.profileLikelihood, false);
  assert.ok(checks >= 3);
  assert.ok(phases.includes("dataset_import"));
  assert.ok(phases.includes("dataset_qc"));
  assert.ok(phases.includes("dataset_split"));
  assert.ok(phases.includes("fit:StrainA"));
  assert.ok(phases.includes("manifest"));
  assert.ok(result.warnings.some((warning) => warning.includes("Carrying capacity is an educational ceiling")));
});

test("runKillWorkflow covers default settings and oracle fit scope", async () => {
  const defaults = await runKillWorkflow({
    dataset: syntheticDataset(),
    seed: 424242,
    restarts: 1,
    bootstrapReplicates: 0,
    profileLikelihood: false,
  });
  assert.equal(defaults.runMetadata.settings.bootstrapMaxAttemptsMultiplier, 3);
  assert.deepEqual(defaults.runMetadata.settings.profileLikelihoodStrains, []);
  assert.equal(defaults.runMetadata.settings.profilePoints, 5);
  assert.equal(defaults.runMetadata.settings.fitAllRolesForOracle, false);
  assert.equal(defaults.strains.StrainA.fitDataScope, "training_only");

  const oracle = await runKillWorkflow({
    dataset: syntheticDataset(),
    seed: 424242,
    restarts: 1,
    bootstrapReplicates: 0,
    profileLikelihood: false,
    fitAllRolesForOracle: true,
  });
  assert.equal(oracle.runMetadata.settings.fitAllRolesForOracle, true);
  assert.equal(oracle.strains.StrainA.fitDataScope, "all_roles_oracle_in_sample");
  assert.equal(oracle.strains.StrainA.validationMetrics, null);
  assert.equal(oracle.strains.StrainA.predictiveDiagnostics.reason, "oracle_fit_uses_validation_observations");
  assert.ok(oracle.strains.StrainA.oracleMetrics);
});
