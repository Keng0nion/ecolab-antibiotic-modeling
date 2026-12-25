import test from "node:test";
import assert from "node:assert/strict";
import { createResearchState } from "../research/state.js";
import { licenseDisclosure, renderResearchWorkspace } from "../research/view.js";
import {
  createCatalogFixture,
  createDatasetRecord,
  createNormalizedDataset,
  createQualityReport,
  createResearchResult,
} from "./research-test-fixtures.js";

function t(key, params = {}) {
  return Object.entries(params).reduce(
    (text, [name, value]) => text.replaceAll(`{${name}}`, String(value)),
    key,
  );
}

function render(state, catalogOverrides = {}) {
  const catalog = createCatalogFixture();
  Object.assign(catalog.resolvedModel, catalogOverrides.resolvedModel ?? {});
  return renderResearchWorkspace({
    state,
    catalog,
    registryRecord: catalog.datasetRegistry.records[0],
    sourceRecord: catalog.sourceRegistry.records[0],
    t,
    locale: "en",
  });
}

test("licenseDisclosure covers verified, unverified and unknown states", () => {
  assert.equal(licenseDisclosure({
    registryRecord: { licenseEvidence: { sourceLicenseVerified: true } },
    sourceRecord: { license: { status: "verified", spdx: "CC-BY-4.0" } },
    t,
  }), "CC-BY-4.0");
  assert.equal(licenseDisclosure({
    registryRecord: { licenseEvidence: { sourceLicenseVerified: true } },
    sourceRecord: { license: { status: "verified", spdx: "MIT" } },
    t,
  }), "MIT");
  assert.equal(licenseDisclosure({
    registryRecord: { licenseStatus: "unverified" },
    sourceRecord: {},
    t,
  }), t("research.data.licenseUnverified"));
  assert.equal(licenseDisclosure({ registryRecord: {}, sourceRecord: {}, t }), t("research.data.licenseUnknown"));
});

test("data section covers URL fallbacks, statuses, issues and saved datasets", () => {
  const state = createResearchState();
  state.datasetError = "import failed";
  state.datasets = [
    createDatasetRecord({
      id: "saved-1",
      updatedAt: "not-a-date",
      normalizedDataset: undefined,
      qualityReport: createQualityReport({ valid: false }),
    }),
    createDatasetRecord({
      id: "saved-2",
      killEligible: true,
      workflowEligible: false,
      qualityReport: createQualityReport({ valid: true }),
    }),
    createDatasetRecord({
      id: "saved-3",
      killEligible: false,
      workflowEligible: false,
      qualityReport: createQualityReport({ valid: true }),
    }),
  ];
  state.selectedDataset = createDatasetRecord({
    workflowEligible: false,
    workflowIneligibilityReasons: undefined,
    importWarnings: undefined,
    qualityReport: createQualityReport({
      valid: true,
      warnings: undefined,
      errors: [{ severity: "error", message: "plain issue" }, "string issue"],
    }),
  });
  const html = render(state);
  assert.match(html, /import failed/);
  assert.match(html, /saved-1/);
  assert.match(html, /saved-2/);
  assert.match(html, /saved-3/);
  assert.match(html, /research\.data\.qcFailed/);
  assert.match(html, /research\.data\.killReady/);
  assert.match(html, /research\.data\.qcOnly/);
  assert.match(html, /research\.data\.workflowDisabled/);
  assert.match(html, /plain issue/);
  assert.match(html, /string issue/);
  assert.match(html, /NOTE/);
  assert.doesNotMatch(html, /NaN/);

  const invalidUrlState = createResearchState();
  const catalog = createCatalogFixture();
  catalog.sourceRegistry.records[0].url = "not a url";
  const invalidUrlHtml = renderResearchWorkspace({
    state: invalidUrlState,
    catalog,
    registryRecord: catalog.datasetRegistry.records[0],
    sourceRecord: catalog.sourceRegistry.records[0],
    t,
    locale: "en",
  });
  assert.match(invalidUrlHtml, /href="about:blank"/);

  const ftpCatalog = createCatalogFixture();
  ftpCatalog.sourceRegistry.records[0].url = "ftp://example.org/data";
  const ftpHtml = renderResearchWorkspace({
    state: createResearchState(),
    catalog: ftpCatalog,
    registryRecord: ftpCatalog.datasetRegistry.records[0],
    sourceRecord: ftpCatalog.sourceRegistry.records[0],
    t,
    locale: "en",
  });
  assert.match(ftpHtml, /href="about:blank"/);
});

test("kill readiness and selected dataset panels cover missing metadata and censoring", () => {
  const state = createResearchState();
  const observations = [
    ...Array.from({ length: 6 }, (_, index) => ({
      observationId: `t${index}`,
      independentUnitId: "unit-a",
      role: "training",
      timeHours: index,
      value: 5 - index * 0.5,
      censoring: "none",
      censoringBounds: null,
      conditions: {},
    })),
    {
      observationId: "v1",
      independentUnitId: "unit-b",
      role: "validation",
      timeHours: 0,
      value: 5,
      censoring: "none",
      censoringBounds: null,
      conditions: {},
    },
    {
      observationId: "v2",
      independentUnitId: "unit-b",
      role: "validation",
      timeHours: 1,
      value: 2,
      censoring: "left",
      censoringBounds: { upper: 2 },
      conditions: {},
    },
  ];
  state.selectedDataset = createDatasetRecord({
    killEligible: true,
    workflowEligible: false,
    normalizedDataset: {
      ...createNormalizedDataset(),
      metadata: { ...createNormalizedDataset().metadata, conditions: { strain: "BW25113" } },
      observations,
    },
  });
  const html = render(state);
  assert.match(html, /research\.kill\.readiness\.statusOnly/);
  assert.match(html, /research\.kill\.readiness\.groupReady/);
  assert.match(html, /BW25113/);
  assert.doesNotMatch(html, /NaN/);
});

test("design section covers teaching-only parameter sets and preset selection", () => {
  const state = createResearchState();
  state.activeSection = "design";
  state.preset = "standard";
  const standard = render(state, { resolvedModel: { researchFitEligible: false } });
  assert.match(standard, /research\.design\.parameterSetTeachingOnly/);
  assert.match(standard, /value="standard" selected/);
  state.preset = "precision";
  const precision = render(state);
  assert.match(precision, /value="precision" selected/);
});

test("analysis section covers kill mode, errors, cancelling and package previews", () => {
  const state = createResearchState();
  state.activeSection = "analysis";
  state.analysisError = "analysis failed";
  state.cancelling = true;
  state.progress = { phase: "training_fit", completed: 1, total: 2, fraction: 0.5 };
  state.selectedDataset = createDatasetRecord({ killEligible: true, workflowEligible: false });
  state.killResult = {
    status: "FIT_COMPLETED",
    runMetadata: { seed: 1 },
    strains: {
      StrainA: {
        status: "FIT_COMPLETED",
        drugId: "ciprofloxacin",
        fittedParameters: { psiMaxLog10PerHour: 0.3, psiMinLog10PerHour: -2, zMicMgPerL: 0.05, hillKappa: 1.2, initialLog10PopulationDensity: 6, sigmaLog10Residual: 0.1 },
        standardErrors: { psiMaxLog10PerHour: 0.01, psiMinLog10PerHour: null, zMicMgPerL: 0.002, hillKappa: 0.1, initialLog10PopulationDensity: 0.05, sigmaLog10Residual: 0.01 },
        confidenceIntervals95: { psiMaxLog10PerHour: [0.28, 0.32], psiMinLog10PerHour: [null, null] },
        trainingMetrics: { rmseLog10: 0.05 },
        validationMetrics: {
          rmseLog10: 0.06,
          censoredPredictionHitRate: 0.5,
          temporalResidualDiagnostics: {
            minimumExactPointCount: 3,
            strongCorrelationThreshold: 0.8,
            evaluatedTrajectoryCount: 2,
            highMagnitudeTrendTrajectoryCount: 1,
            trajectories: [
              { independentUnitId: "u1", exactObservationCount: 4, leftCensoredObservationCount: 1, spearmanRho: 0.9, status: "high", highMagnitudeTrend: true },
              { independentUnitId: "u2", spearmanRho: Number.NaN, status: "low", highMagnitudeTrend: false },
            ],
          },
        },
        fitDiagnostics: {
          convergence: { status: "CONVERGED" },
          profileLikelihood: { status: "ASSESSED" },
          sigmaAtLowerBound: true,
          boundary: { parametersAtBound: [{ parameter: "psiMaxLog10PerHour", side: "upper", value: 1, bound: 1 }] },
        },
        incompleteUnits: [{ independentUnitId: "u3", missingTimes: [2, 3] }],
        unitGrowthRateIdentifiability: {
          criterion: "criterion text",
          units: [
            { independentUnitId: "u1", concentrationMgPerL: 0.05, status: "identified", modelNetGrowthRateLog10PerHour: 0.2, oneSided95Bound: null, postBaselineObservationCount: 3, censoredObservationCount: 1, exactAtDetectionLimitCount: 0 },
            { independentUnitId: "u2", concentrationMgPerL: 0.1, status: "lower-unidentified", relation: "≤", modelNetGrowthRateLog10PerHour: 0.1, oneSided95Bound: -1.5, postBaselineObservationCount: 0, censoredObservationCount: 0, exactAtDetectionLimitCount: 0 },
          ],
        },
      },
      StrainB: {
        status: "NOT_IDENTIFIABLE",
        fittedParameters: {},
        standardErrors: {},
        validationMetrics: {},
        fitDiagnostics: {},
        unitGrowthRateIdentifiability: { criterion: "", units: [] },
      },
    },
  };
  state.packageError = "package error";
  state.packageCancelling = true;
  state.packageProgress = { phase: "package_read", fraction: 0.5 };
  state.replayPreview = {
    status: "replayable",
    replayable: true,
    researchPackage: { packageId: "pkg-1", contents: { analysisManifest: { runId: "r1" } } },
    reasons: [{ severity: "warning", code: "W", message: "warn" }],
    comparison: { matched: true },
    result: {
      ...createResearchResult(),
      growthComparison: {
        selection: { selectedModel: "modelA" },
        development: { selected: { status: "ok", metrics: { macroRmse: 0.1 } } },
      },
    },
  };
  const html = render(state);
  assert.match(html, /analysis failed/);
  assert.match(html, /research\.kill\.engineNote/);
  assert.match(html, /research\.kill\.fitStatus\.FIT_COMPLETED/);
  assert.match(html, /research\.kill\.fitStatus\.NOT_IDENTIFIABLE/);
  assert.match(html, /research\.kill\.temporalTrendTableHeading/);
  assert.match(html, /research\.kill\.incompleteUnit/);
  assert.match(html, /criterion text/);
  assert.match(html, /research\.kill\.unitSummary/);
  assert.match(html, /package error/);
  assert.match(html, /pkg-1/);
  assert.match(html, /research\.package\.report/);
  assert.match(html, /modelA/);
  assert.doesNotMatch(html, /NaN/);

  const emptyKill = createResearchState();
  emptyKill.activeSection = "analysis";
  emptyKill.killResult = {
    status: "NOT_IDENTIFIABLE",
    strains: {
      StrainC: {
        status: "NOT_IDENTIFIABLE",
        fittedParameters: {},
        standardErrors: {},
        validationMetrics: { censoredPredictionHitRate: null },
        fitDiagnostics: { sigmaAtLowerBound: false },
        unitGrowthRateIdentifiability: {
          units: [{ independentUnitId: "u1", concentrationMgPerL: 0.05, status: "identified", postBaselineObservationCount: 2, censoredObservationCount: 0, exactAtDetectionLimitCount: 0 }],
        },
      },
    },
  };
  const emptyKillHtml = render(emptyKill);
  assert.match(emptyKillHtml, /research\.kill\.temporalTrendNoteDefault/);
  assert.match(emptyKillHtml, /research\.kill\.unitAllIdentified/);
  assert.match(emptyKillHtml, /research\.results\.noBoundaryParameters/);
  assert.doesNotMatch(emptyKillHtml, /NaN/);
});

test("results section covers status-only, development and rich diagnostic branches", () => {
  const empty = createResearchState();
  empty.activeSection = "results";
  assert.match(render(empty), /research\.results\.empty/);

  const statusOnly = createResearchState();
  statusOnly.activeSection = "results";
  statusOnly.result = { status: "NOT_IDENTIFIABLE", training: {} };
  const statusOnlyHtml = render(statusOnly);
  assert.match(statusOnlyHtml, /research\.results\.statusOnly/);
  assert.match(statusOnlyHtml, /research\.results\.fitStatus\.NOT_IDENTIFIABLE/);
  assert.match(statusOnlyHtml, /unknown/);

  const statusOnlyWithDiagnostics = createResearchState();
  statusOnlyWithDiagnostics.activeSection = "results";
  statusOnlyWithDiagnostics.result = {
    status: "NOT_IDENTIFIABLE",
    runMetadata: { runId: "run-x", seed: 5, applicationVersion: "6.2.1", settings: {} },
    dataset: { exactTrainingObservationCount: 3 },
    training: { fitDiagnostics: { identifiability: { requiredExactObservationCount: 7 }, profileLikelihood: { status: "NOT_ASSESSED" } } },
  };
  const statusOnlyDiagnosticsHtml = render(statusOnlyWithDiagnostics);
  assert.match(statusOnlyDiagnosticsHtml, /research\.results\.runLabel/);
  assert.match(statusOnlyDiagnosticsHtml, /<dd>5<\/dd>/);

  const base = createResearchResult();
  const rich = createResearchState();
  rich.activeSection = "results";
  rich.selectedDataset = createDatasetRecord({
    importWarnings: [{ severity: "warning", code: "IMPORT_WARNING", message: "import warning" }],
    qualityReport: createQualityReport({ warnings: [{ severity: "warning", code: "QC_WARNING", message: "qc warning" }] }),
  });
  rich.result = {
    ...base,
    kind: "ecolab-development-research-workflow",
    training: {
      ...base.training,
      fitDiagnostics: {
        profileLikelihood: { status: "ASSESSED" },
        sigmaAtLowerBound: false,
        boundary: { parametersAtBound: [{ parameter: "psiMaxLog10PerHour", side: "upper", value: 1, bound: 1 }] },
      },
    },
    validation: {
      ...base.validation,
      l4IneligibilityReason: undefined,
      metrics: { ...base.validation.metrics, baselineComparison: undefined },
    },
    identifiability: { ...base.identifiability, correlations: [] },
    capability: { level: "L2", gates: [{ passed: false, code: "GATE", message: "gate message" }], warnings: [{ severity: "warning", code: "CAP", message: "cap warning" }] },
    warnings: [{ severity: "warning", code: "RESULT", message: "result warning" }],
    dataset: {
      importWarnings: [{ severity: "warning", code: "D_IMPORT", message: "dataset import warning" }],
      quality: { warnings: [{ severity: "warning", code: "D_QC", message: "dataset qc warning" }] },
    },
    analyses: {
      ...base.analyses,
      parameterScan: { warnings: [{ severity: "warning", code: "SCAN", message: "scan warning" }] },
      monteCarlo: { warnings: [{ severity: "warning", code: "MC", message: "mc warning" }] },
      sensitivity: {
        local: { byParameter: { psiMaxLog10PerHour: { derivative: 0.8 } } },
        morris: { byParameter: { psiMaxLog10PerHour: { muStar: 0.7 } }, warnings: [{ severity: "warning", code: "MORRIS", message: "morris warning" }] },
        sobolJansen: { byParameter: { psiMaxLog10PerHour: { firstOrder: 0.6, totalOrder: 0.7, firstOrderInterval: [0.5, 0.7], totalOrderInterval: [0.6, 0.8] } }, warnings: [{ severity: "warning", code: "SOBOL", message: "sobol warning" }] },
      },
    },
    growthComparison: {
      selection: { selectedModel: "modelA" },
      crossValidation: { candidates: { modelA: { score: 0.1, eligible: true, folds: [{ fit: { finite: true, converged: true } }] } } },
      trainingFits: { modelA: { metrics: { macroRmse: 0.2 }, converged: true } },
      development: {
        observationRoleUsed: "validation",
        deltaMacroRmseVsBaseline: -0.01,
        selected: { status: "ok", metrics: { macroRmse: 0.2 }, predictions: [{ observationId: "v1", independentUnitId: "u2", timeHours: 2, observed: 0.2, predicted: 0.21, residual: -0.01 }] },
        baseline: { status: "ok", metrics: { macroRmse: 0.3 }, predictions: [] },
      },
      bootstrap: { requestedSamples: 10, successfulSamples: 9, jointSamplesRetained: 8, resamplingUnit: "curve", independenceAssumption: "none", intervals: {}, failures: [], warnings: [{ severity: "warning", code: "BOOT", message: "boot warning" }] },
      warnings: [{ severity: "warning", code: "GROWTH", message: "growth warning" }],
      trajectoryPrediction: {
        status: "available",
        fit: { model: "modelA", trainingIndependentUnitIds: ["Curve00025|Round01_0025"] },
        calibration: { calibrationIndependentUnitIds: ["Curve00026|Round01_0026"] },
        bands: { 0.95: { status: "available", radius: 0.1, predictions: [0.1, 0.2] } },
      },
    },
    identifiability: {
      ...base.identifiability,
      correlations: [],
      objectiveSlices: [{ parameter: "psiMaxLog10PerHour", interpretation: "flat", values: [{ parameterValue: 0.2, objectiveValue: 1, status: "ok" }] }],
    },
  };
  const richHtml = render(rich);
  for (const text of [
    "import warning",
    "qc warning",
    "gate message",
    "cap warning",
    "result warning",
    "dataset import warning",
    "dataset qc warning",
    "scan warning",
    "mc warning",
    "morris warning",
    "sobol warning",
    "growth warning",
    "boot warning",
    "research.development.label",
    "research.results.slices",
    "research.growth.prediction",
  ]) {
    assert.ok(richHtml.includes(text), `expected ${text}`);
  }
  assert.doesNotMatch(richHtml, /NaN/);

  const validationOnly = createResearchState();
  validationOnly.activeSection = "results";
  validationOnly.result = {
    ...createResearchResult(),
    identifiability: { ...base.identifiability, correlations: undefined, objectiveSlices: undefined, profiles: [{ parameter: "p", interpretation: "ok", values: [] }] },
    analyses: {
      ...base.analyses,
      sensitivity: {
        local: { byParameter: { a: { derivative: 1 } } },
        morris: { byParameter: { a: { muStar: 2 } } },
        sobolJansen: { byParameter: { a: { firstOrder: 1, totalOrder: 2, firstOrderInterval: "x", totalOrderInterval: null } } },
      },
    },
    growthComparison: undefined,
  };
  const validationHtml = render(validationOnly);
  assert.match(validationHtml, /research\.results\.historical/);
  assert.match(validationHtml, /research\.results\.validationBoundary/);
  assert.match(validationHtml, /research\.results\.slices/);
  assert.doesNotMatch(validationHtml, /NaN/);

  const noSensitivity = createResearchState();
  noSensitivity.activeSection = "results";
  noSensitivity.result = {
    ...createResearchResult(),
    analyses: { ...base.analyses, sensitivity: { local: { byParameter: {} }, morris: { byParameter: {} }, sobolJansen: { byParameter: {} } } },
    identifiability: { ...base.identifiability, objectiveSlices: [], profiles: [] },
    capability: undefined,
    reproducibility: undefined,
  };
  const noSensitivityHtml = render(noSensitivity);
  assert.doesNotMatch(noSensitivityHtml, /research\.results\.sobol/);
  assert.match(noSensitivityHtml, /L3/);
  assert.doesNotMatch(noSensitivityHtml, /research\.results\.slices/);
});

test("growth trajectory prediction covers calibration source variants", () => {
  const cases = [
    {
      name: "same round and single medium",
      prediction: {
        status: "available",
        fit: { model: "m", trainingIndependentUnitIds: ["Curve00025|Round01_0025"] },
        calibration: { calibrationIndependentUnitIds: ["Curve00026|Round01_0026"] },
        bands: {},
      },
      observations: [
        { independentUnitId: "Curve00026|Round01_0026", conditions: { medium: { conditionId: "Cond00003" } } },
      ],
      expect: [/research\.growth\.predictionCalibrationYes/],
    },
    {
      name: "different rounds and medium name",
      prediction: {
        status: "available",
        fit: { model: "m", trainingIndependentUnitIds: ["Curve00025|Round01_0025"] },
        calibration: { calibrationIndependentUnitIds: ["Curve00026|Round02_0026"] },
        bands: {},
      },
      observations: [
        { independentUnitId: "Curve00026|Round02_0026", conditions: { medium: { name: "M9" } } },
      ],
      expect: [/research\.growth\.predictionCalibrationNo/],
    },
    {
      name: "missing round and medium label",
      prediction: {
        status: "available",
        fit: { model: "m", trainingIndependentUnitIds: ["unit-a"] },
        calibration: { calibrationIndependentUnitIds: ["unit-b"] },
        bands: {},
      },
      observations: [
        { independentUnitId: "unit-b", conditions: { medium: { label: "LB" } } },
      ],
      expect: [/research\.growth\.predictionCalibrationUnknown/],
    },
    {
      name: "string medium and multiple media",
      prediction: {
        status: "available",
        fit: { model: "m", trainingIndependentUnitIds: ["Curve00025|Round01_0025"] },
        calibration: { calibrationIndependentUnitIds: ["Curve00026|Round01_0026", "Curve00027|Round01_0027"] },
        bands: {},
      },
      observations: [
        { independentUnitId: "Curve00026|Round01_0026", conditions: { medium: "M9" } },
        { independentUnitId: "Curve00027|Round01_0027", conditions: { medium: "LB" } },
      ],
      expect: [/research\.growth\.predictionCalibrationNo/],
    },
    {
      name: "missing medium metadata",
      prediction: {
        status: "available",
        fit: { model: "m", trainingIndependentUnitIds: ["Curve00025|Round01_0025"] },
        calibration: { calibrationIndependentUnitIds: ["Curve00026|Round01_0026"] },
        bands: {},
      },
      observations: [
        { independentUnitId: "Curve00026|Round01_0026", conditions: {} },
      ],
      expect: [/research\.growth\.predictionCalibrationUnknown/],
    },
    {
      name: "missing status and bands",
      prediction: {
        fit: {},
        calibration: {},
        bands: { 0.8: { status: "unavailable" } },
      },
      observations: [],
      expect: [/research\.growth\.predictionStatus\.unavailable/],
    },
  ];
  for (const testCase of cases) {
    const state = createResearchState();
    state.activeSection = "results";
    state.result = {
      ...createResearchResult(),
      growthComparison: {
        selection: { selectedModel: "m" },
        crossValidation: { candidates: { m: { score: 0.1, eligible: true, folds: [] } } },
        trainingFits: {},
        development: { selected: { status: "ok", metrics: {} }, baseline: { status: "ok", metrics: {} } },
        bootstrap: { intervals: {}, warnings: [] },
        trajectoryPrediction: testCase.prediction,
        warnings: [],
      },
    };
    state.selectedDataset = createDatasetRecord({
      normalizedDataset: { ...createNormalizedDataset(), observations: testCase.observations },
    });
    const html = render(state);
    for (const pattern of testCase.expect) {
      assert.match(html, pattern, testCase.name);
    }
    assert.doesNotMatch(html, /NaN/, testCase.name);
  }
});

test("result status chips cover every status branch", () => {
  const statuses = [
    ["NOT_IDENTIFIABLE", /research\.results\.fitStatus\.NOT_IDENTIFIABLE/],
    ["FIT_NOT_CONVERGED", /research\.results\.fitStatus\.FIT_NOT_CONVERGED/],
    ["FIT_COMPLETED", /research\.results\.capability/],
    [undefined, /research\.results\.capability/],
    ["CUSTOM_STATUS", /CUSTOM_STATUS/],
  ];
  for (const [status, pattern] of statuses) {
    const state = createResearchState();
    state.activeSection = "results";
    state.result = { ...createResearchResult(), status };
    assert.match(render(state), pattern);
  }
});
