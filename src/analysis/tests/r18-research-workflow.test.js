import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { resolveModelFromRegistries } from "../../model.js";
import {
  EcolabResearchWorkflowError,
  researchWorkflowComputationSettings,
  researchWorkflowConfiguration,
  researchWorkflowRuntime,
  runEcolabStage4ResearchWorkflow,
} from "../research-workflow.js";

const root = new URL("../../../", import.meta.url);

async function readProjectText(relativePath) {
  return readFile(new URL(relativePath, root), "utf8");
}

async function readProjectJson(relativePath) {
  return JSON.parse(await readProjectText(relativePath));
}

async function fixture() {
  const [datasetText, modelRegistry, parameterRegistry, sourceRegistry] = await Promise.all([
    readProjectText("data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json"),
    readProjectJson("data/registry/model-definitions.json"),
    readProjectJson("data/registry/parameter-sets.json"),
    readProjectJson("data/registry/sources.json"),
  ]);
  const resolvedModel = resolveModelFromRegistries({
    modelRegistry,
    parameterRegistry,
    sourceRegistry,
    modelRef: { id: "ecolab.single-population.regoes-logistic", version: "1.0.0" },
    parameterSetRef: { id: "ecolab.bw25113-m9-regoes-transferred", version: "1.0.0" },
  });
  return { datasetText, dataset: JSON.parse(datasetText), resolvedModel };
}

function clone(value) {
  return structuredClone(value);
}

function expectCode(fn, code) {
  assert.throws(fn, (error) => error instanceof EcolabResearchWorkflowError && error.code === code);
}

async function expectRejectCode(promise, code) {
  await assert.rejects(promise, (error) => error instanceof EcolabResearchWorkflowError && error.code === code);
}

test("researchWorkflowRuntime validates callbacks and enforces cancellation", async () => {
  expectCode(() => researchWorkflowRuntime({ runtime: [] }), "INVALID_WORKFLOW_INPUT");
  expectCode(() => researchWorkflowRuntime({ runtime: { checkCancelled: 1 } }), "INVALID_RUNTIME_CALLBACK");
  expectCode(() => researchWorkflowRuntime({ runtime: { yieldControl: "x" } }), "INVALID_RUNTIME_CALLBACK");
  expectCode(() => researchWorkflowRuntime({ runtime: { signal: {} } }), "INVALID_RUNTIME_SIGNAL");
  expectCode(() => researchWorkflowRuntime({ onProgress: 1 }), "INVALID_PROGRESS_CALLBACK");

  const plain = researchWorkflowRuntime();
  plain.check();
  plain.progress({ phase: "x", completed: 0, total: 1 });
  await plain.checkpoint();

  const events = [];
  let yielded = false;
  const runtime = researchWorkflowRuntime({
    runtime: {
      signal: { aborted: false },
      checkCancelled: () => false,
      yieldControl: async () => { yielded = true; },
    },
    onProgress: (event) => events.push(event),
  });
  runtime.progress({ phase: "a", completed: 1, total: 2 });
  await runtime.checkpoint();
  assert.equal(yielded, true);
  assert.deepEqual(events, [{ phase: "a", completed: 1, total: 2 }]);

  const aborted = researchWorkflowRuntime({ runtime: { signal: { aborted: true } } });
  expectCode(() => aborted.check(), "ANALYSIS_CANCELLED");
  const cancelled = researchWorkflowRuntime({ runtime: { checkCancelled: () => true } });
  expectCode(() => cancelled.check(), "ANALYSIS_CANCELLED");

  const signal = { aborted: false };
  const cancelling = researchWorkflowRuntime({
    runtime: { signal },
    onProgress: () => { signal.aborted = true; },
  });
  expectCode(() => cancelling.progress({ phase: "b", completed: 0, total: 1 }), "ANALYSIS_CANCELLED");

  const defaultYield = researchWorkflowRuntime({ runtime: {} });
  await defaultYield.checkpoint();
});

test("researchWorkflowConfiguration returns defaults and validates every option", () => {
  const defaults = researchWorkflowConfiguration({});
  assert.equal(defaults.optimizerRestarts, 1);
  assert.equal(defaults.populationSize, 12);
  assert.equal(defaults.differentialEvolutionMaxEvaluations, 300);
  assert.equal(defaults.nelderMeadMaxEvaluations, 200);
  assert.equal(defaults.scanPointsPerAxis, 5);
  assert.equal(defaults.monteCarloSamples, 128);
  assert.equal(defaults.morrisTrajectories, 8);
  assert.equal(defaults.morrisLevels, 4);
  assert.equal(defaults.sobolSamples, 64);
  assert.equal(defaults.identifiabilityProfilePoints, 5);
  assert.equal(defaults.profileLikelihoodPoints, 5);
  assert.equal(defaults.profileRootRefinement, false);
  assert.equal(defaults.profileRootRefinementMaxIterations, 8);
  assert.equal(defaults.profileRootRefinementRelativeTolerance, 1e-6);
  assert.equal(defaults.profileErrorModel, "iid");
  assert.equal(defaults.sobolBootstrapReplicates, 200);
  assert.equal(defaults.sobolConfidenceLevel, 0.95);
  assert.equal(defaults.sobolPrecisionTolerance, 0.2);
  assert.equal(defaults.returnedMonteCarloSamples, 32);

  const overridden = researchWorkflowConfiguration({
    optimizer: {
      restarts: 2,
      populationSize: 8,
      differentialEvolutionMaxEvaluations: 100,
      nelderMeadMaxEvaluations: 50,
    },
    scanPointsPerAxis: 3,
    monteCarloSamples: 4,
    morrisTrajectories: 1,
    morrisLevels: 5,
    sobolSamples: 2,
    identifiabilityProfilePoints: 3,
    profileLikelihoodPoints: 11,
    profileRootRefinement: true,
    profileRootRefinementMaxIterations: 20,
    profileRootRefinementRelativeTolerance: 0.5,
    profileErrorModel: "both",
    sobolBootstrapReplicates: 0,
    sobolConfidenceLevel: 0.9,
    sobolPrecisionTolerance: 0.1,
    returnedMonteCarloSamples: 1,
  });
  assert.equal(overridden.optimizerRestarts, 2);
  assert.equal(overridden.populationSize, 8);
  assert.equal(overridden.differentialEvolutionMaxEvaluations, 100);
  assert.equal(overridden.nelderMeadMaxEvaluations, 50);
  assert.equal(overridden.profileErrorModel, "both");
  assert.equal(overridden.profileRootRefinement, true);
  assert.equal(overridden.sobolBootstrapReplicates, 0);

  expectCode(() => researchWorkflowConfiguration({ optimizer: [] }), "INVALID_WORKFLOW_INPUT");
  expectCode(() => researchWorkflowConfiguration({ optimizer: { populationSize: 3 } }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ optimizer: { populationSize: 129 } }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ optimizer: { populationSize: 8, differentialEvolutionMaxEvaluations: 7 } }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ optimizer: { restarts: 0 } }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ optimizer: { restarts: 6 } }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ optimizer: { nelderMeadMaxEvaluations: 2 } }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ scanPointsPerAxis: 2 }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ scanPointsPerAxis: 16 }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ monteCarloSamples: 3 }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ morrisTrajectories: 0 }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ morrisLevels: 1 }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ sobolSamples: 1 }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ identifiabilityProfilePoints: 2 }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ profileLikelihoodPoints: 4 }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ profileRootRefinement: "yes" }), "INVALID_WORKFLOW_OPTION");
  expectCode(() => researchWorkflowConfiguration({ profileRootRefinementMaxIterations: 0 }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ profileRootRefinementRelativeTolerance: 0 }), "INVALID_WORKFLOW_OPTION");
  expectCode(() => researchWorkflowConfiguration({ profileRootRefinementRelativeTolerance: 1 }), "INVALID_WORKFLOW_OPTION");
  expectCode(() => researchWorkflowConfiguration({ profileRootRefinementRelativeTolerance: Number.NaN }), "INVALID_WORKFLOW_NUMBER");
  expectCode(() => researchWorkflowConfiguration({ profileErrorModel: "ar1" }), "INVALID_WORKFLOW_OPTION");
  expectCode(() => researchWorkflowConfiguration({ sobolBootstrapReplicates: -1 }), "INVALID_WORKFLOW_LIMIT");
  expectCode(() => researchWorkflowConfiguration({ sobolConfidenceLevel: Number.NaN }), "INVALID_WORKFLOW_NUMBER");
  expectCode(() => researchWorkflowConfiguration({ sobolPrecisionTolerance: Number.POSITIVE_INFINITY }), "INVALID_WORKFLOW_NUMBER");
  expectCode(() => researchWorkflowConfiguration({ returnedMonteCarloSamples: 0 }), "INVALID_WORKFLOW_LIMIT");
});

test("researchWorkflowComputationSettings records fixed rules and morris delta", async () => {
  const { resolvedModel } = await fixture();
  const even = researchWorkflowComputationSettings({ resolvedModel, morrisLevels: 4 });
  assert.equal(even.scalarOutputTimeHours, 10);
  assert.equal(even.morris.delta, 4 / (2 * 3));
  assert.equal(even.profileLikelihood.points, 5);
  assert.equal(even.profileLikelihood.errorModel, "iid");
  assert.equal(even.profileLikelihood.rootRefinement.enabled, false);
  assert.deepEqual(even.training.parameterWhitelist, ["psiMaxLog10PerHour", "initialStates.pooled.log10PopulationDensity"]);
  assert.deepEqual(even.training.drugIds, []);
  assert.equal(even.identifiability.objectiveSlices.points, 5);

  const odd = researchWorkflowComputationSettings({
    resolvedModel,
    morrisLevels: 5,
    profileRootRefinement: true,
    profileErrorModel: "both",
    profileLikelihoodPoints: 7,
    identifiabilityProfilePoints: 4,
  });
  assert.equal(odd.morris.delta, 1 / 4);
  assert.equal(odd.profileLikelihood.points, 7);
  assert.equal(odd.profileLikelihood.errorModel, "both");
  assert.equal(odd.profileLikelihood.rootRefinement.enabled, true);
  assert.equal(odd.identifiability.objectiveSlices.points, 4);

  expectCode(() => researchWorkflowComputationSettings({ resolvedModel: null }), "INVALID_WORKFLOW_INPUT");
});

test("runEcolabStage4ResearchWorkflow validates options, model, seed, sobol and metadata", async () => {
  const { datasetText, resolvedModel } = await fixture();
  const base = { datasetInput: datasetText, resolvedModel, seed: 1 };

  await expectRejectCode(runEcolabStage4ResearchWorkflow(null), "INVALID_WORKFLOW_INPUT");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({ resolvedModel, seed: 1 }), "DATASET_INPUT_REQUIRED");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({ ...base, seed: -1 }), "INVALID_UINT32_SEED");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({ ...base, seed: 1.5 }), "INVALID_UINT32_SEED");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({ ...base, sobolBootstrapReplicates: 1 }), "INVALID_SOBOL_BOOTSTRAP_OPTIONS");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({ ...base, sobolConfidenceLevel: 1 }), "INVALID_SOBOL_BOOTSTRAP_OPTIONS");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({ ...base, sobolPrecisionTolerance: 0 }), "INVALID_SOBOL_BOOTSTRAP_OPTIONS");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({ ...base, developmentComparison: "yes" }), "INVALID_DEVELOPMENT_COMPARISON");

  await expectRejectCode(runEcolabStage4ResearchWorkflow({ ...base, resolvedModel: null }), "INVALID_WORKFLOW_INPUT");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({ ...base, resolvedModel: { ref: null, parameters: {} } }), "INVALID_WORKFLOW_INPUT");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({ ...base, resolvedModel: { ref: {}, parameters: null } }), "INVALID_WORKFLOW_INPUT");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({
    ...base,
    resolvedModel: { ...resolvedModel, ref: { ...resolvedModel.ref, id: "other-model" } },
  }), "UNSUPPORTED_MODEL");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({
    ...base,
    resolvedModel: { ...resolvedModel, ref: { ...resolvedModel.ref, implementationId: "other-impl" } },
  }), "UNSUPPORTED_MODEL_IMPLEMENTATION");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({
    ...base,
    resolvedModel: { ...resolvedModel, parameters: { ...resolvedModel.parameters, psiMaxLog10PerHour: Number.NaN } },
  }), "INVALID_WORKFLOW_NUMBER");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({
    ...base,
    resolvedModel: { ...resolvedModel, parameters: { ...resolvedModel.parameters, carryingCapacityLog10CfuPerMl: 3.1 } },
  }), "INCOMPATIBLE_CARRYING_CAPACITY");

  await expectRejectCode(runEcolabStage4ResearchWorkflow({ ...base, applicationVersion: "4.0.0" }), "INCOMPLETE_REPRODUCIBILITY_METADATA");
  const fullMetadata = {
    applicationVersion: "4.0.0",
    runId: "run-1",
    createdAt: "2026-08-21T12:00:00.000Z",
    datasetVersion: "1.0.0",
    contentHash: "ABC",
  };
  await expectRejectCode(runEcolabStage4ResearchWorkflow({ ...base, ...fullMetadata }), "INVALID_CONTENT_HASH");
  await expectRejectCode(runEcolabStage4ResearchWorkflow({
    ...base,
    ...fullMetadata,
    contentHash: "0".repeat(64),
  }), "CONTENT_HASH_MISMATCH");

  const emptyHash = createHash("sha256").update("{}").digest("hex");
  await assert.rejects(
    runEcolabStage4ResearchWorkflow({
      datasetInput: "{}",
      resolvedModel,
      seed: 1,
      ...fullMetadata,
      contentHash: emptyHash,
    }),
    (error) => error.code === "UNSUPPORTED_SCHEMA_VERSION",
  );
  await assert.rejects(
    runEcolabStage4ResearchWorkflow({
      datasetInput: {},
      resolvedModel,
      seed: 1,
      ...fullMetadata,
      contentHash: "0".repeat(64),
    }),
    (error) => error.code === "UNSUPPORTED_SCHEMA_VERSION",
  );
  await assert.rejects(
    runEcolabStage4ResearchWorkflow({ ...base, datasetFormat: "xml" }),
    (error) => error.code === "INVALID_IMPORT_FORMAT",
  );
});

test("runEcolabStage4ResearchWorkflow rejects datasets outside the Stage 4 contract", async () => {
  const { dataset, resolvedModel } = await fixture();
  const run = (mutate) => {
    const copy = clone(dataset);
    mutate(copy);
    return runEcolabStage4ResearchWorkflow({ datasetInput: copy, resolvedModel, seed: 1 });
  };

  await expectRejectCode(run((d) => { d.metadata.datasetId = "other-dataset"; }), "UNSUPPORTED_DATASET");
  await expectRejectCode(run((d) => { d.observations = []; }), "EMPTY_DATASET");
  await expectRejectCode(run((d) => { delete d.metadata.conditions.organism; }), "MISSING_REQUIRED_CONDITION");
  await expectRejectCode(run((d) => { delete d.metadata.conditions.plateFormat; }), "MISSING_REQUIRED_CONDITION");
  await expectRejectCode(run((d) => { delete d.metadata.conditions.plateReader; }), "MISSING_REQUIRED_CONDITION");
  await expectRejectCode(run((d) => { delete d.metadata.conditions.rawOdBlankCorrection; }), "MISSING_REQUIRED_CONDITION");
  await expectRejectCode(run((d) => { d.metadata.conditions.treatment = "treated"; }), "TREATMENT_NOT_SUPPORTED");
  await expectRejectCode(run((d) => { d.metadata.conditions.antibioticExposure = true; }), "ANTIBIOTIC_EXPOSURE_NOT_SUPPORTED");
  await expectRejectCode(run((d) => { d.metadata.conditions.rawOdBlankCorrection = "blanked"; }), "RAW_OD_SEMANTICS_REQUIRED");

  await expectRejectCode(run((d) => { d.observations[0].measurementType = "log10_cfu_per_ml"; }), "NON_OD600_OBSERVATION");
  await expectRejectCode(run((d) => { d.observations[0].drugId = "ciprofloxacin"; }), "DRUG_EXPOSURE_NOT_SUPPORTED");
  await expectRejectCode(run((d) => { d.observations[0].concentrationMgPerL = 0.1; }), "DRUG_EXPOSURE_NOT_SUPPORTED");
  await expectRejectCode(run((d) => {
    d.observations[0].censoring = "left";
    d.observations[0].censoringBounds = { upper: 0.1 };
  }), "CENSORING_NOT_SUPPORTED");
  await expectRejectCode(run((d) => { d.observations[0].role = "development"; }), "INCOMPLETE_TRAINING_VALIDATION_ROLES");
  await expectRejectCode(run((d) => { d.observations[0].timeHours = 0; }), "SOURCE_T0_FORBIDDEN");
  await expectRejectCode(run((d) => { d.observations[0].value = -0.1; }), "INVALID_OD600_VALUE");

  await expectRejectCode(run((d) => { d.observations[0].conditions.treatment = "treated"; }), "TREATMENT_NOT_SUPPORTED");
  await expectRejectCode(run((d) => { d.observations[0].conditions.antibioticExposure = true; }), "ANTIBIOTIC_EXPOSURE_NOT_SUPPORTED");

  await expectRejectCode(run((d) => {
    const unitId = d.observations[0].independentUnitId;
    const row = d.observations.find((o) => o.independentUnitId === unitId && o.timeHours === 1);
    row.role = row.role === "training" ? "validation" : "training";
  }), "INDEPENDENT_UNIT_ROLE_LEAKAGE");
  await expectRejectCode(run((d) => {
    const unitId = d.observations[0].independentUnitId;
    const row = clone(d.observations.find((o) => o.independentUnitId === unitId && o.timeHours === 1));
    row.observationId = `${row.observationId}|dup`;
    d.observations.push(row);
  }), "DUPLICATE_UNIT_TIME");
  await expectRejectCode(run((d) => {
    d.observations = d.observations.filter((o) => o.timeHours !== 10);
  }), "PREDECLARED_OUTPUT_TIME_MISSING");
  await expectRejectCode(run((d) => {
    const unitId = d.observations[0].independentUnitId;
    d.observations = d.observations.filter((o) => !(o.independentUnitId === unitId && o.timeHours === 1));
  }), "INCOMPLETE_INDEPENDENT_UNIT_TRAJECTORY");
  await expectRejectCode(run((d) => {
    for (const observation of d.observations) observation.role = "training";
  }), "INCOMPLETE_TRAINING_VALIDATION_ROLES");
  await expectRejectCode(run((d) => {
    const unitId = d.observations[0].independentUnitId;
    const row = d.observations.find((o) => o.independentUnitId === unitId && o.timeHours === 1);
    row.observationId = d.observations.find((o) => o.independentUnitId !== unitId).observationId;
  }), "DATASET_QUALITY_FAILED");
});
