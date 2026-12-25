import test from "node:test";
import assert from "node:assert/strict";
import {
  RESEARCH_PRESETS,
  RESEARCH_SECTIONS,
  routeFromHashValue,
  createResearchState,
  setResearchSection,
  normalizeResearchSeed,
  researchPreset,
  researchEvaluationRole,
  researchSensitivityRows,
  isCompletedAnalysis,
  newestCompletedAnalysis,
  captureResearchRun,
  buildResearchWorkflowOptions,
} from "../research/state.js";
import {
  RESEARCH_EXPORT_DISCLOSURES,
  protectCsvFormula,
  csvCell,
  researchExportDisclosures,
  normalizedDatasetToCsv,
  predictionsMetricsToCsv,
  analysisManifestJson,
  researchPackageJson,
  researchResultJson,
  researchMethodsText,
  researchExportAvailability,
  OBSERVATION_HEADERS,
} from "../research/export.js";
import {
  resolveResearchWorkflow,
  researchAnalysisApi,
} from "../research/research-worker.js";

test("state helpers cover routing, presets, seeds and sections", () => {
  assert.equal(routeFromHashValue("#/sandbox"), "sandbox");
  assert.equal(routeFromHashValue("#/research"), "research");
  assert.equal(routeFromHashValue("#/other"), "learn");
  assert.equal(routeFromHashValue(undefined), "learn");

  const state = createResearchState();
  assert.equal(state.activeSection, "data");
  assert.equal(setResearchSection(state, "analysis"), state);
  assert.equal(state.activeSection, "analysis");
  assert.throws(() => setResearchSection(state, "bogus"), RangeError);
  assert.deepEqual(RESEARCH_SECTIONS, ["data", "design", "analysis", "results"]);

  assert.equal(normalizeResearchSeed("42"), 42);
  assert.equal(normalizeResearchSeed(0xffff_ffff), 0xffff_ffff);
  assert.throws(() => normalizeResearchSeed(""), RangeError);
  assert.throws(() => normalizeResearchSeed("abc"), RangeError);
  assert.throws(() => normalizeResearchSeed(-1), RangeError);
  assert.throws(() => normalizeResearchSeed(0x1_0000_0000), RangeError);
  assert.throws(() => normalizeResearchSeed(1.5), RangeError);

  const preset = researchPreset("precision");
  assert.equal(preset.profileLikelihoodPoints, 11);
  assert.equal(preset.profileErrorModel, "both");
  assert.notEqual(preset, RESEARCH_PRESETS.precision);
  assert.throws(() => researchPreset("unknown"), RangeError);
});

test("state helpers cover evaluation roles, sensitivity rows and run capture", () => {
  assert.equal(researchEvaluationRole(null), "validation");
  assert.equal(researchEvaluationRole({ kind: "ecolab-development-research-workflow" }), "development");
  assert.equal(researchEvaluationRole({ validation: { role: "development_comparison" } }), "development");
  assert.equal(researchEvaluationRole({ validation: { role: "validation" } }), "validation");

  assert.deepEqual(researchSensitivityRows(null), []);
  assert.deepEqual(researchSensitivityRows({}), []);
  const rows = researchSensitivityRows({
    analyses: {
      scalarOutput: { name: "psi" },
      sensitivity: {
        local: { byParameter: { a: { outputs: { psi: { derivative: 1 } } }, b: { derivative: 2 } } },
        morris: { byParameter: { a: { outputs: { psi: { muStar: 3 } } } } },
        sobolJansen: { byParameter: { a: { outputs: { psi: { firstOrder: 4 } } } } },
      },
    },
  });
  assert.equal(rows.length, 2);
  assert.deepEqual(rows[0], {
    name: "a",
    local: 1,
    morris: { muStar: 3 },
    sobol: { firstOrder: 4 },
  });
  assert.equal(rows[1].local, 2);
  assert.deepEqual(rows[1].morris, {});

  assert.equal(isCompletedAnalysis(null), false);
  assert.equal(isCompletedAnalysis({ status: "completed" }), false);
  assert.equal(isCompletedAnalysis({ status: "completed", result: {} }), true);
  assert.equal(newestCompletedAnalysis([]), null);
  const newest = newestCompletedAnalysis([
    { status: "completed", result: {}, updatedAt: "2026-01-01" },
    { status: "completed", result: {}, completedAt: "2026-03-01" },
    { status: "failed", result: {}, updatedAt: "2026-12-01" },
  ]);
  assert.equal(newest.completedAt, "2026-03-01");

  assert.throws(() => captureResearchRun({ dataset: {}, seed: 1, preset: "small", applicationVersion: "1" }), TypeError);
  assert.throws(() => captureResearchRun({
    dataset: { contentHash: "a".repeat(64), datasetVersion: "1" },
    seed: 1,
    preset: "small",
    applicationVersion: "1",
    now: () => "not-a-date",
  }), TypeError);
  const captured = captureResearchRun({
    dataset: { contentHash: "abcdef0123456789", datasetVersion: "1.0.0", id: "my dataset/id" },
    seed: "7",
    preset: "small",
    applicationVersion: "6.2.1",
    now: () => new Date("2026-12-25T00:00:00.000Z"),
  });
  assert.equal(captured.seed, 7);
  assert.equal(captured.runId, "research-v2-my-dataset-id-abcdef012345-7-1798156800000");
  assert.equal(Object.isFrozen(captured), true);
  const capturedWithNormalized = captureResearchRun({
    dataset: {
      contentHash: "abcdef0123456789",
      datasetVersion: "1.0.0",
      normalizedDataset: { metadata: { datasetId: "normalized id" } },
    },
    seed: 7,
    preset: "small",
    applicationVersion: "6.2.1",
    now: () => new Date("2026-12-25T00:00:00.000Z"),
  });
  assert.match(capturedWithNormalized.runId, /normalized-id/);

  const options = buildResearchWorkflowOptions({
    run: captured,
    dataset: { sourceText: "raw text", normalizedDataset: { metadata: {} } },
    resolvedModel: { ref: {} },
  });
  assert.equal(options.datasetInput, "raw text");
  assert.equal(options.seed, 7);
  assert.equal(options.optimizer.populationSize, 8);
  const optionsFromNormalized = buildResearchWorkflowOptions({
    run: captured,
    dataset: { normalizedDataset: { metadata: {} } },
    resolvedModel: { ref: {} },
  });
  assert.deepEqual(optionsFromNormalized.datasetInput, { metadata: {} });
});

test("export disclosures and CSV helpers cover locales, metadata and formulas", () => {
  assert.equal(protectCsvFormula("=1+1"), "'=1+1");
  assert.equal(protectCsvFormula("+1"), "'+1");
  assert.equal(protectCsvFormula("-1"), "'-1");
  assert.equal(protectCsvFormula("@x"), "'@x");
  assert.equal(protectCsvFormula("plain"), "plain");
  assert.equal(csvCell(null), "");
  assert.equal(csvCell(undefined), "");
  assert.equal(csvCell(1.5), "1.5");
  assert.equal(csvCell(Number.NaN), "NaN");
  assert.equal(csvCell({ a: 1 }), '"{""a"":1}"');
  assert.equal(csvCell("a,b"), '"a,b"');
  assert.equal(csvCell('a"b'), '"a""b"');
  assert.equal(csvCell("a\nb"), '"a\nb"');

  assert.equal(researchExportDisclosures(null, "fr"), RESEARCH_EXPORT_DISCLOSURES.en);
  const developmentEn = researchExportDisclosures({ kind: "ecolab-development-research-workflow" }, "en");
  assert.match(developmentEn.validation, /previously viewed development curves/);
  const developmentZh = researchExportDisclosures({ validation: { role: "development_comparison" } }, "zh-CN");
  assert.match(developmentZh.validation, /已查看的开发曲线/);
  assert.match(developmentZh.uncertainty, /工程范围分位数/);

  assert.throws(() => normalizedDatasetToCsv(null), TypeError);
  assert.throws(() => normalizedDatasetToCsv({ observations: "x" }), TypeError);

  const dataset = {
    metadata: { sourceIds: ["other-source"], license: "CC-BY-4.0" },
    observations: [{
      observationId: "o1",
      seriesId: "s1",
      independentUnitId: "u1",
      role: "training",
      timeHours: 1,
      drugId: "none",
      concentrationMgPerL: 0,
      measurementType: "od600",
      value: 0.2,
      censoring: "none",
      censoringBounds: null,
      replicate: "r1",
      conditions: { organism: "E. coli" },
    }],
  };
  const csv = normalizedDatasetToCsv(dataset, "en", null);
  assert.match(csv, /# source_ids: "\[""other-source""\]"/);
  assert.match(csv, /# license: CC-BY-4.0/);
  assert.ok(csv.includes(OBSERVATION_HEADERS.join(",")));

  const figshareDataset = {
    metadata: { sourceIds: ["figshare-bw25113-growth-v1"] },
    observations: dataset.observations,
  };
  const standalone = normalizedDatasetToCsv(figshareDataset, "en", null);
  assert.match(standalone, /# validation_limitation: "L4 ineligible: previously viewed development curves/);
  assert.doesNotMatch(standalone, /# license:/);
  const withRun = normalizedDatasetToCsv(figshareDataset, "en", {
    runMetadata: { seed: 5, settings: { a: 1 } },
    status: "FIT_COMPLETED",
  });
  assert.match(withRun, /# application_version: unknown/);
  assert.match(withRun, /# random_seed: 5/);
  assert.match(withRun, /# random_algorithm: \n/);
  assert.match(withRun, /# run_settings_json: "\{""a"":1\}"/);
  assert.match(withRun, /# fit_status: FIT_COMPLETED/);
  const withSeeds = normalizedDatasetToCsv(figshareDataset, "en", {
    applicationVersion: "6.2.1",
    seeds: { algorithm: "xoshiro" },
    runMetadata: {},
  });
  assert.match(withSeeds, /# application_version: 6.2.1/);
  assert.match(withSeeds, /# random_algorithm: xoshiro/);
});

test("predictionsMetricsToCsv covers validation alignment, growth and diagnostics", () => {
  const dataset = {
    metadata: { sourceIds: ["figshare-bw25113-growth-v1"] },
    observations: [
      { observationId: "t1", independentUnitId: "u1", role: "training", timeHours: 1, measurementType: "od600", value: 0.1 },
      { observationId: "v1", independentUnitId: "u2", role: "validation", timeHours: 2, measurementType: "od600", value: 0.2 },
    ],
  };
  assert.throws(() => predictionsMetricsToCsv(dataset, { validation: { predictions: [], residuals: [] } }), /not aligned/);

  const result = {
    validation: {
      predictions: [{ predicted: 0.25 }],
      residuals: [{ residual: -0.05 }],
      metrics: {
        macroRmse: 0.05,
        baselineComparison: { baselineMetrics: { mae: 0.1 } },
      },
    },
    training: { metrics: { rmse: 1, mae: 0.5 } },
    growthComparison: {
      crossValidation: {
        candidates: {
          modelA: { score: 0.1, eligible: true, folds: [{ fit: { finite: true, converged: true } }] },
        },
      },
      trainingFits: { modelA: { metrics: { macroRmse: 0.2 }, converged: true } },
      selection: { selectedModel: "modelA" },
      development: {
        observationRoleUsed: "validation",
        deltaMacroRmseVsBaseline: -0.01,
        selected: {
          status: "ok",
          metrics: { macroRmse: 0.2 },
          predictions: [{ observationId: "v1", independentUnitId: "u2", timeHours: 2, observed: 0.2, predicted: 0.21, residual: -0.01 }],
        },
        baseline: { status: "ok", metrics: { macroRmse: 0.3 }, predictions: [] },
      },
      bootstrap: {
        requestedSamples: 10,
        successfulSamples: 9,
        jointSamplesRetained: 8,
        resamplingUnit: "curve",
        independenceAssumption: "none",
        intervals: {},
        failures: [],
        warnings: [],
      },
      warnings: ["w"],
    },
    researchAssessment: { level: "L2" },
    analyses: {
      scalarOutput: { name: "psi" },
      sensitivity: {
        local: { byParameter: { a: { outputs: { psi: { derivative: 1 } } } } },
        morris: { byParameter: { a: { outputs: { psi: { muStar: 2 } } } }, effectScale: "x", normalization: "y" },
        sobolJansen: {
          byParameter: { a: { outputs: { psi: { firstOrder: 1, totalOrder: 2, firstOrderInterval: [0, 1], totalOrderInterval: [1, 2], precision: 0.1 } } } },
          bootstrap: { replicates: 10 },
        },
      },
    },
    identifiability: {
      objectiveSlices: [{
        parameter: "psiMaxLog10PerHour",
        interpretation: "flat",
        values: [{ value: 1, delta: 0 }],
      }],
    },
  };
  const csv = predictionsMetricsToCsv(dataset, result, "en");
  assert.match(csv, /prediction,validation,v1,u2,2,od600,0.2,0.25,-0.05/);
  assert.match(csv, /growth\.cv\.modelA\.macroRmse/);
  assert.match(csv, /growth\.development\.selected\.status/);
  assert.match(csv, /growth_prediction,development,v1,u2,2,od600,0.2,0.21,-0.01/);
  assert.match(csv, /sobol\.a\.firstOrder/);
  assert.match(csv, /objective_slice\.psiMaxLog10PerHour\.interpretation/);
  assert.match(csv, /researchAssessment\.level/);

  const numericPrediction = predictionsMetricsToCsv(
    { observations: [{ observationId: "v1", independentUnitId: "u2", role: "validation", timeHours: 2, measurementType: "od600", value: 0.2 }] },
    { validation: { predictions: [0.3], residuals: [0.1], metrics: { baselineComparison: { baselineMetrics: { mae: 0.1 } } } } },
  );
  assert.match(numericPrediction, /prediction,validation,v1,u2,2,od600,0.2,0.3,,/);
  assert.match(numericPrediction, /validation\.baseline\.predeclared/);

  const valuePrediction = predictionsMetricsToCsv(
    { observations: [{ observationId: "v1", independentUnitId: "u2", role: "validation", timeHours: 2, measurementType: "od600", value: 0.2 }] },
    { validation: { predictions: [{ value: 0.4 }], residuals: [0.1], metrics: {} } },
  );
  assert.match(valuePrediction, /prediction,validation,v1,u2,2,od600,0.2,0.4,,/);

  const profiles = predictionsMetricsToCsv(
    { observations: [] },
    { validation: { predictions: [], residuals: [], metrics: {} }, identifiability: { profiles: [{ parameter: "p", interpretation: "ok", values: [] }] } },
  );
  assert.match(profiles, /objective_slice\.p\.interpretation/);
});

test("export JSON, methods and availability helpers validate inputs", () => {
  assert.throws(() => analysisManifestJson(null), /No completed Research analysis manifest/);
  assert.throws(() => researchPackageJson(null), /No completed Research package/);
  assert.throws(() => researchResultJson(null), /completed or status-only fit result/);
  assert.throws(() => researchResultJson([]), /completed or status-only fit result/);
  assert.throws(() => researchMethodsText(null), /No completed Research methods summary/);

  assert.equal(analysisManifestJson({ manifest: { a: 1 } }), '{\n  "a": 1\n}');
  assert.equal(researchPackageJson({ researchPackage: { b: 2 } }), '{\n  "b": 2\n}');
  assert.equal(researchResultJson({ status: "x" }), '{\n  "status": "x"\n}');

  const methodsEn = researchMethodsText({ methodsSummaryMarkdown: "## Methods\n" }, "en");
  assert.match(methodsEn, /## Required provenance and limitations/);
  assert.match(methodsEn, /- \*\*source doi\*\*:/);
  const methodsZh = researchMethodsText({ methodsSummaryMarkdown: "## 方法", methodsSummaryMarkdown2: "x" }, "zh-CN");
  assert.match(methodsZh, /## 必须保留的来源与限制/);

  assert.deepEqual(researchExportAvailability(null, null), {
    dataset: false,
    resultJson: false,
    manifest: false,
    package: false,
    predictions: false,
    methods: false,
    svg: false,
  });

  const datasetRecord = {
    normalizedDataset: {
      observations: [
        { role: "training" },
        { role: "validation" },
      ],
    },
    qualityReport: { valid: true },
  };
  const result = {
    kind: "ecolab-research-workflow",
    manifest: {},
    researchPackage: {},
    methodsSummaryMarkdown: "## M",
    validation: { predictions: [1], residuals: [0] },
  };
  const available = researchExportAvailability(datasetRecord, result);
  assert.equal(available.dataset, true);
  assert.equal(available.resultJson, true);
  assert.equal(available.manifest, true);
  assert.equal(available.package, true);
  assert.equal(available.predictions, true);
  assert.equal(available.methods, true);
  assert.equal(available.svg, true);

  const kill = researchExportAvailability(datasetRecord, { ...result, kind: "ecolab-kill-workflow" });
  assert.equal(kill.svg, false);

  const invalidQuality = researchExportAvailability({ ...datasetRecord, qualityReport: { valid: false } }, result);
  assert.equal(invalidQuality.dataset, false);
  assert.equal(invalidQuality.manifest, false);
  assert.equal(invalidQuality.predictions, false);

  const misaligned = researchExportAvailability(datasetRecord, {
    ...result,
    validation: { predictions: [1, 2], residuals: [0] },
  });
  assert.equal(misaligned.predictions, false);
  assert.equal(misaligned.svg, true);
});

test("research worker resolves workflow aliases and rejects missing exports", () => {
  assert.throws(() => resolveResearchWorkflow({}), (error) => error.code === "RESEARCH_WORKFLOW_UNAVAILABLE");
  assert.throws(() => resolveResearchWorkflow(null), (error) => error.code === "RESEARCH_WORKFLOW_UNAVAILABLE");

  const fn = () => "ok";
  assert.equal(resolveResearchWorkflow({ runEcolabResearchWorkflow: fn }), fn);
  assert.equal(resolveResearchWorkflow({ runResearchWorkflow: fn }), fn);
  assert.equal(resolveResearchWorkflow({ runEcolabStage4ResearchWorkflow: fn }), fn);
  assert.equal(resolveResearchWorkflow({ runStage4ResearchWorkflow: fn }), fn);
  assert.equal(resolveResearchWorkflow({ runOd600ResearchWorkflow: fn }), fn);

  const api = researchAnalysisApi({ runResearchWorkflow: fn, other: 1 });
  assert.equal(api.runResearchWorkflow, fn);
  assert.equal(api.other, 1);
  assert.equal(typeof researchAnalysisApi().runResearchWorkflow, "function");
});
