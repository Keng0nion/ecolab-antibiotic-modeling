import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { resolveModelFromRegistries } from "../../model.js";
import {
  buildResearchPackage,
  createAnalysisManifest,
} from "../analysis-manifest.js";
import { canonicalJson, sha256HexFallback } from "../fingerprint.js";
import {
  inspectResearchPackage,
  replayResearchPackage,
} from "../research-replay.js";
import { runEcolabResearchWorkflow } from "../research-upgrade.js";

const root = new URL("../../../", import.meta.url);
const HEX = "a".repeat(64);
const CONDITIONS = {
  organism: "Escherichia coli",
  strain: "BW25113",
  medium: "M9",
  temperatureC: 37,
  treatment: "untreated",
  antibioticExposure: false,
  plateFormat: "96-well",
  plateReader: "synthetic",
  rawOdBlankCorrection: "raw unblanked OD600",
};

const [modelRegistry, parameterRegistry, sourceRegistry] = await Promise.all([
  readFile(new URL("data/registry/model-definitions.json", root), "utf8").then(JSON.parse),
  readFile(new URL("data/registry/parameter-sets.json", root), "utf8").then(JSON.parse),
  readFile(new URL("data/registry/sources.json", root), "utf8").then(JSON.parse),
]);
const resolvedModel = resolveModelFromRegistries({
  modelRegistry,
  parameterRegistry,
  sourceRegistry,
  modelRef: { id: "ecolab.single-population.regoes-logistic", version: "1.0.0" },
  parameterSetRef: { id: "ecolab.bw25113-m9-regoes-transferred", version: "1.0.0" },
});

function legacyManifest(overrides = {}) {
  return createAnalysisManifest({
    runId: "run-1",
    createdAt: "2026-09-07T12:00:00.000Z",
    applicationVersion: "6.2.1",
    model: {
      id: "ecolab.single-population.regoes-logistic",
      version: "1.0.0",
      implementationId: "regoes-logistic-piecewise-analytic-v1",
    },
    baseParameterSet: { id: "base", version: "1.0.0" },
    resolvedParameters: {},
    parameterOverrides: [],
    dataset: { id: "ds", version: "1.0.0", normalizedDatasetFingerprint: HEX, license: "CC0" },
    splitFingerprint: HEX,
    planId: "plan",
    analysisKind: "kind",
    planFingerprint: HEX,
    seed: 1,
    algorithmName: "alg",
    bounds: {},
    stopping: {},
    convergence: true,
    ...overrides,
  });
}

function makeDataset(trainingCount = 3, validationCount = 1, times = [1, 2, 10]) {
  const observations = [];
  const ids = [
    ...Array.from({ length: trainingCount }, (_, index) => [`t${index}`, "training"]),
    ...Array.from({ length: validationCount }, (_, index) => [`v${index}`, "validation"]),
  ];
  for (const [id, role] of ids) {
    for (const timeHours of times) {
      observations.push({
        observationId: `${id}:${timeHours}`,
        seriesId: `s:${id}`,
        independentUnitId: id,
        role,
        timeHours,
        drugId: "none",
        concentrationMgPerL: 0,
        measurementType: "od600",
        value: 0.05 + 0.5 / (1 + Math.exp(-1.2 * (timeHours - 4))),
        censoring: "none",
        censoringBounds: null,
        replicate: `r:${id}`,
        conditions: {},
      });
    }
  }
  return {
    schemaVersion: "1.0.0",
    kind: "observation-dataset",
    metadata: {
      datasetId: "figshare-bw25113-growth-v1",
      title: "Synthetic tiny",
      sourceIds: [],
      license: "CC0-1.0",
      conditions: CONDITIONS,
    },
    observations,
  };
}

function tinyOptions(dataset, overrides = {}) {
  const datasetInput = typeof dataset === "string" ? dataset : JSON.stringify(dataset);
  return {
    datasetInput,
    contentHash: sha256HexFallback(datasetInput),
    resolvedModel,
    runId: "tiny-run",
    createdAt: "2026-09-07T12:00:00.000Z",
    datasetVersion: "1.0.0",
    seed: 9127,
    optimizer: {
      restarts: 1,
      populationSize: 4,
      differentialEvolutionMaxEvaluations: 4,
      nelderMeadMaxEvaluations: 4,
    },
    scanPointsPerAxis: 3,
    monteCarloSamples: 4,
    morrisTrajectories: 1,
    sobolSamples: 4,
    sobolBootstrapReplicates: 0,
    sobolBootstrapSeed: 73,
    sobolConfidenceLevel: 0.8,
    sobolPrecisionTolerance: 0.15,
    identifiabilityProfilePoints: 3,
    growthComparison: {
      optimizer: {
        restarts: 1,
        populationSize: 4,
        differentialEvolutionMaxEvaluations: 4,
        nelderMeadMaxEvaluations: 4,
      },
      bootstrap: { samples: 0, intervalLevel: 0.8 },
    },
    runtime: { yieldControl: async () => {} },
    ...overrides,
  };
}

async function expectRejectCode(promise, code, path) {
  await assert.rejects(promise, (error) => error.code === code && (path === undefined || error.path === path));
}

function contentFor(pkg, id) {
  if (id === "analysis-manifest") return pkg.contents.analysisManifest;
  if (id === "methods-summary") return pkg.contents.methodsSummaryMarkdown;
  return pkg.contents.artifacts[id];
}

function rehash(pkg, id) {
  const content = contentFor(pkg, id);
  const text = typeof content === "string" ? content : canonicalJson(content);
  const entry = pkg.artifactInventory.find((item) => item.artifactId === id);
  entry.sha256 = sha256HexFallback(text);
  entry.byteLength = new TextEncoder().encode(text).length;
}

test("research replay inspects legacy packages: calendar dates, arrays, replay status and associations", () => {
  for (const createdAt of ["2024-02-29T12:00:00.000Z", "2000-02-29T12:00:00.000Z"]) {
    const result = inspectResearchPackage(buildResearchPackage({ manifest: legacyManifest({ createdAt }) }));
    assert.equal(result.status, "inspect_only");
    assert.ok(result.reasons.some((reason) => reason.code === "MISSING_REPLAY_INPUT"));
  }
  for (const createdAt of ["2023-02-29T12:00:00.000Z", "1900-02-29T12:00:00.000Z"]) {
    assert.throws(
      () => inspectResearchPackage(buildResearchPackage({ manifest: legacyManifest({ createdAt }) })),
      (error) => error.code === "RESEARCH_PACKAGE_SCHEMA" && error.path === "$.createdAt",
    );
  }

  const sparse = new Array(2);
  sparse[0] = 1;
  sparse.extra = 2;
  assert.throws(
    () => inspectResearchPackage(sparse),
    (error) => error.code === "RESEARCH_PACKAGE_UNSAFE" && error.path === "$[extra]" && error.message.includes("Non-index array property"),
  );

  const rich = buildResearchPackage({
    manifest: legacyManifest({
      parameterOverrides: [{ name: "psiMaxLog10PerHour", value: 0.3, origin: { source: "fit", run: 1 } }],
      sourceArtifactSha256: HEX,
      algorithmSettings: { note: "x" },
    }),
  });
  const richResult = inspectResearchPackage(rich);
  assert.equal(richResult.status, "inspect_only");
  assert.equal(typeof rich.contents.analysisManifest.parameterOverrides[0].origin, "object");
  assert.equal(rich.contents.analysisManifest.dataset.sourceArtifactSha256, HEX);
  assert.deepEqual(rich.contents.analysisManifest.algorithm.settings, { note: "x" });

  const statuses = [
    [{ selfContained: true }, "self_contained"],
    [{ dependencies: [{ id: "dep", kind: "software_implementation", requirement: "exact" }] }, "requires_declared_dependencies"],
    [{}, "replay_requirements_incomplete"],
  ];
  for (const [replay, status] of statuses) {
    const pkg = buildResearchPackage({ manifest: legacyManifest(), replay });
    assert.equal(pkg.replay.status, status);
    assert.equal(inspectResearchPackage(pkg).status, "inspect_only");
  }

  const invalidArtifact = buildResearchPackage({
    manifest: legacyManifest(),
    artifacts: [{
      artifactId: "normalized-observation-dataset",
      role: "normalized_dataset",
      path: "normalized-observation-dataset.json",
      mediaType: "application/json",
      content: {},
    }],
  });
  assert.throws(
    () => inspectResearchPackage(invalidArtifact),
    (error) => error.code === "RESEARCH_PACKAGE_INTEGRITY" && error.path === "$.contents.artifacts.normalized-observation-dataset",
  );

  const modelMismatch = inspectResearchPackage(buildResearchPackage({
    manifest: legacyManifest({ model: { id: "other", version: "1.0.0", implementationId: "other-impl" } }),
  }));
  assert.equal(modelMismatch.status, "inspect_only");
  assert.ok(modelMismatch.reasons.some((reason) => reason.code === "UNSUPPORTED_MODEL_IMPLEMENTATION"));
});

test("research replay validates v2 packages: limits, folds, dataset identity and replay mismatches", async () => {
  const result = await runEcolabResearchWorkflow(tinyOptions(makeDataset(3, 1)));
  const pkg = structuredClone(result.researchPackage);
  assert.equal(inspectResearchPackage(pkg).status, "replayable");

  const limited = structuredClone(pkg);
  const limitedInput = limited.contents.artifacts["research-replay-input"];
  limitedInput.options.growthComparison.optimizer = {
    restarts: 5,
    populationSize: 4,
    differentialEvolutionMaxEvaluations: 10000,
    nelderMeadMaxEvaluations: 10000,
    tolerance: 1e-7,
    objectiveTolerance: 1e-12,
  };
  limitedInput.options.growthComparison.bootstrap = { samples: 2000, intervalLevel: 0.8 };
  rehash(limited, "research-replay-input");
  assert.throws(
    () => inspectResearchPackage(limited),
    (error) => error.code === "RESEARCH_PACKAGE_LIMIT" && error.path === "$.contents.artifacts.research-replay-input.options.growthComparison",
  );

  const unsorted = structuredClone(pkg);
  const unsortedInput = unsorted.contents.artifacts["research-replay-input"];
  const reversed = [...unsortedInput.options.growthComparison.crossValidation.folds].reverse();
  unsortedInput.options.growthComparison.crossValidation.folds = reversed;
  unsorted.contents.analysisManifest.algorithm.settings.growthComparison.crossValidation.folds = reversed;
  rehash(unsorted, "research-replay-input");
  rehash(unsorted, "analysis-manifest");
  assert.throws(
    () => inspectResearchPackage(unsorted),
    (error) => error.code === "RESEARCH_PACKAGE_INTEGRITY" && error.path === "$.contents.artifacts.research-replay-input.options.growthComparison.crossValidation.folds",
  );

  const renamed = structuredClone(pkg);
  const manifest = renamed.contents.analysisManifest;
  const dataset = renamed.contents.artifacts["normalized-observation-dataset"];
  dataset.metadata.datasetId = "other-dataset";
  rehash(renamed, "normalized-observation-dataset");
  const datasetFingerprint = sha256HexFallback(canonicalJson(dataset));
  const replayInput = renamed.contents.artifacts["research-replay-input"];
  const newInput = replayInput.options.datasetInput.replaceAll("figshare-bw25113-growth-v1", "other-dataset");
  replayInput.options.datasetInput = newInput;
  replayInput.options.contentHash = sha256HexFallback(newInput);
  rehash(renamed, "research-replay-input");
  manifest.dataset.id = "other-dataset";
  manifest.dataset.normalizedDatasetFingerprint = datasetFingerprint;
  manifest.dataset.fingerprint = datasetFingerprint;
  manifest.dataset.hash = datasetFingerprint;
  manifest.dataset.sourceArtifactSha256 = replayInput.options.contentHash;
  const split = renamed.contents.artifacts["dataset-split"];
  split.sourceDatasetId = "other-dataset";
  split.sourceDatasetFingerprint = datasetFingerprint;
  const { splitFingerprint: _oldSplit, ...splitBody } = split;
  split.splitFingerprint = sha256HexFallback(canonicalJson(splitBody));
  manifest.splitFingerprint = split.splitFingerprint;
  const plan = renamed.contents.artifacts["locked-analysis-plan"];
  plan.datasetFingerprint = datasetFingerprint;
  plan.splitFingerprint = split.splitFingerprint;
  const { planFingerprint: _oldPlan, ...planBody } = plan;
  plan.planFingerprint = sha256HexFallback(canonicalJson(planBody));
  manifest.plan.fingerprint = plan.planFingerprint;
  rehash(renamed, "dataset-split");
  rehash(renamed, "locked-analysis-plan");
  rehash(renamed, "analysis-manifest");
  const renamedResult = inspectResearchPackage(renamed);
  assert.equal(renamedResult.status, "inspect_only");
  assert.ok(renamedResult.reasons.some((reason) => reason.code === "UNSUPPORTED_DATASET"));

  const truncated = structuredClone(pkg);
  const scientific = truncated.contents.artifacts["scientific-result"];
  const lastIndex = scientific.warnings.length - 1;
  scientific.warnings.pop();
  rehash(truncated, "scientific-result");
  const replayed = await replayResearchPackage(truncated, {
    runtime: { yieldControl: async () => {} },
    absoluteTolerance: 1e10,
    relativeTolerance: 1e10,
  });
  assert.equal(replayed.matched, false);
  assert.ok(replayed.comparison.mismatchPaths.includes("$.warnings.length"));
  assert.ok(replayed.comparison.mismatchPaths.includes(`$.warnings[${lastIndex}]`));
  assert.ok(replayed.comparison.mismatchCount >= 2);
});

test("research upgrade validates top-level input, bounds, folds, versions, formats and dataset size", async () => {
  for (const input of [null, [], new Date()]) {
    await expectRejectCode(runEcolabResearchWorkflow(input), "INVALID_WORKFLOW_INPUT", "options");
  }
  await expectRejectCode(runEcolabResearchWorkflow(tinyOptions(makeDataset(3, 1), { seed: 1.5 })), "INVALID_WORKFLOW_INTEGER", "seed");

  await expectRejectCode(runEcolabResearchWorkflow(tinyOptions(makeDataset(3, 1), {
    growthComparison: {
      bounds: { baselineOd: [0, 0.3], amplitudeOd: [0, 1], ratePerHour: [0.001, 4], timingHours: [0, 30] },
    },
  })), "INVALID_BOUNDS", "growthComparison.bounds.amplitudeOd");

  await expectRejectCode(runEcolabResearchWorkflow(tinyOptions(makeDataset(2, 1), {
    growthComparison: {
      ...tinyOptions(makeDataset(2, 1)).growthComparison,
      crossValidation: { folds: [["t0"], ["t1"], ["t0"]] },
    },
  })), "INVALID_FOLDS");

  await expectRejectCode(runEcolabResearchWorkflow(tinyOptions(makeDataset(3, 1), { datasetVersion: "1.0" })), "INVALID_DATASET_VERSION", "datasetVersion");
  await expectRejectCode(runEcolabResearchWorkflow(tinyOptions(makeDataset(3, 1), { datasetFormat: "object" })), "INVALID_IMPORT_FORMAT", "datasetFormat");
  await expectRejectCode(runEcolabResearchWorkflow(tinyOptions(makeDataset(3, 1), {
    growthComparison: {
      optimizer: {
        restarts: 5,
        populationSize: 4,
        differentialEvolutionMaxEvaluations: 10000,
        nelderMeadMaxEvaluations: 10000,
      },
      bootstrap: { samples: 2000, intervalLevel: 0.8 },
    },
  })), "EVALUATION_LIMIT", "growthComparison");

  const times = Array.from({ length: 3334 }, (_, index) => (index === 0 ? 10 : index / 1000 + 0.001));
  const big = makeDataset(2, 1, times);
  assert.equal(big.observations.length, 10002);
  await expectRejectCode(runEcolabResearchWorkflow(tinyOptions(big)), "GROWTH_DATASET_LIMIT", "datasetInput");
});

test("research upgrade covers status-only results, unsorted folds, defaults, aliases and object input", async () => {
  const statusOnly = await runEcolabResearchWorkflow(tinyOptions(makeDataset(2, 1)));
  assert.equal(statusOnly.growthComparison, null);
  assert.equal("researchPackage" in statusOnly, false);
  assert.equal(statusOnly.researchAssessment.completed, true);
  assert.equal(statusOnly.researchAssessment.converged, false);
  assert.equal(statusOnly.researchAssessment.identified, false);
  assert.equal(statusOnly.researchAssessment.precisionAssessed, false);
  assert.equal(statusOnly.researchAssessment.status, "NOT_IDENTIFIABLE");
  assert.equal(statusOnly.researchAssessment.validationEvidence, "not_computed");
  assert.equal(statusOnly.researchAssessment.untouched, false);
  assert.equal(statusOnly.researchAssessment.eligibleForL4, false);

  const unsorted = await runEcolabResearchWorkflow(tinyOptions(makeDataset(3, 1), {
    growthComparison: {
      ...tinyOptions(makeDataset(3, 1)).growthComparison,
      crossValidation: { folds: [["t2"], ["t0"], ["t1"]] },
    },
  }));
  assert.ok(unsorted.growthComparison);
  assert.equal(unsorted.growthComparison.trajectoryPrediction.reason, "insufficient_independent_fit_trajectories");
  assert.ok(unsorted.warnings.some((warning) => warning.code === "OD_TRAJECTORY_CALIBRATION_INSUFFICIENT_FIT_UNITS"));

  const { optimizer: _optimizer, ...withoutOptimizer } = tinyOptions(makeDataset(3, 1));
  const defaults = await runEcolabResearchWorkflow(withoutOptimizer);
  assert.deepEqual(defaults.researchPackage.contents.artifacts["research-replay-input"].options.optimizer, {
    restarts: 1,
    populationSize: 12,
    differentialEvolutionMaxEvaluations: 300,
    nelderMeadMaxEvaluations: 200,
  });
  assert.ok(defaults.warnings.some((warning) => warning.code === "LOW_LEGACY_OPTIMIZER_BUDGET"));
  assert.ok(defaults.warnings.some((warning) => warning.code === "LEGACY_OPTIMIZER_STAGE_NOT_CONVERGED"));

  const alias = await runEcolabResearchWorkflow({
    ...withoutOptimizer,
    optimizerRestarts: 1,
    populationSize: 4,
    differentialEvolutionMaxEvaluations: 4,
    nelderMeadMaxEvaluations: 4,
  });
  assert.deepEqual(alias.researchPackage.contents.artifacts["research-replay-input"].options.optimizer, {
    restarts: 1,
    populationSize: 4,
    differentialEvolutionMaxEvaluations: 4,
    nelderMeadMaxEvaluations: 4,
  });

  const dataset = makeDataset(3, 1);
  const objectInput = await runEcolabResearchWorkflow(tinyOptions(dataset, {
    datasetInput: dataset,
    datasetFormat: "object",
    contentHash: undefined,
  }));
  const replayInput = objectInput.researchPackage.contents.artifacts["research-replay-input"];
  assert.equal(replayInput.options.datasetFormat, "json");
  assert.equal(replayInput.options.contentHash, sha256HexFallback(canonicalJson(dataset)));
  assert.equal(objectInput.researchAssessment.completed, true);
});

test("research upgrade covers Sobol imprecision and optimizer stage convergence", async () => {
  const imprecise = await runEcolabResearchWorkflow(tinyOptions(makeDataset(3, 1), { sobolBootstrapReplicates: 2 }));
  assert.ok(imprecise.warnings.some((warning) => warning.code === "SOBOL_IMPRECISE"));
  assert.equal(imprecise.researchAssessment.precision.sobolImprecise, true);
  const outputs = Object.values(imprecise.analyses.sensitivity.sobolJansen.byParameter)
    .flatMap((entry) => Object.values(entry.outputs));
  assert.ok(outputs.length > 0);
  assert.ok(outputs.every((output) => output.precision.assessed === true));
  assert.ok(outputs.some((output) => output.precision.issues.includes("LOW_BOOTSTRAP_TAIL_COUNT")));

  const staged = await runEcolabResearchWorkflow(tinyOptions(makeDataset(3, 1), {
    optimizer: {
      restarts: 1,
      populationSize: 8,
      differentialEvolutionMaxEvaluations: 10000,
      nelderMeadMaxEvaluations: 4,
    },
  }));
  const run = staged.training.optimization.restarts[0];
  assert.equal(run.differentialEvolution.converged, true);
  assert.equal(run.differentialEvolution.terminationReason, "converged_spread");
  assert.equal(run.nelderMead.converged, false);
  assert.ok(staged.warnings.some((warning) => warning.code === "LEGACY_OPTIMIZER_STAGE_NOT_CONVERGED"));
  assert.ok(staged.warnings.some((warning) => warning.code === "LOW_LEGACY_OPTIMIZER_BUDGET"));
});
