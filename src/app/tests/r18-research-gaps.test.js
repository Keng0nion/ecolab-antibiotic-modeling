import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { MemoryProjectRepository } from "../persistence.js";
import { createResearchController } from "../research/controller.js";
import { createResearchState } from "../research/state.js";
import { renderResearchWorkspace } from "../research/view.js";
import { alignedValidationRows, renderResearchCharts, serializeResearchDashboard } from "../research/charts.js";
import { xlsxToCsv } from "../research/xlsx-import.js";
import { resolveResearchWorkflow, researchAnalysisApi } from "../research/research-worker.js";
import {
  TEST_HASH,
  createCatalogFixture,
  createDatasetRecord,
  createNormalizedDataset,
  createQualityReport,
  createResearchResult,
} from "./research-test-fixtures.js";
import { buildXlsx, workbookEntries } from "./xlsx-fixture.js";

function t(key, params = {}) {
  return Object.entries(params).reduce(
    (text, [name, value]) => text.replaceAll(`{${name}}`, String(value)),
    key,
  );
}

function render(state, { catalog = createCatalogFixture(), sourceRecord } = {}) {
  return renderResearchWorkspace({
    state,
    catalog,
    registryRecord: catalog.datasetRegistry.records[0],
    sourceRecord: sourceRecord ?? catalog.sourceRegistry.records[0],
    t,
    locale: "en",
  });
}

function createAppStub() {
  return {
    nodes: new Map(),
    querySelector(selector) {
      return this.nodes.get(selector) ?? null;
    },
  };
}

function deferredHandle() {
  let resolve;
  let reject;
  const promise = new Promise((resolvePromise, rejectPromise) => {
    resolve = resolvePromise;
    reject = rejectPromise;
  });
  const handle = {
    promise,
    cancelCalls: 0,
    cancel() {
      this.cancelCalls += 1;
      const error = new Error("cancelled");
      error.code = "TASK_CANCELLED";
      reject(error);
      return true;
    },
  };
  return { handle, resolve, reject };
}

function createHarness(options = {}) {
  const catalog = createCatalogFixture();
  const repository = options.repository ?? new MemoryProjectRepository();
  const app = createAppStub();
  const statuses = [];
  const downloads = [];
  const queuedRuns = options.queuedRuns ?? [];
  const taskCalls = [];
  const taskClient = {
    run(kind, payload, runOptions = {}) {
      taskCalls.push({ kind, payload, runOptions });
      const queued = queuedRuns.shift();
      if (!queued) throw new Error(`No queued task for ${kind}`);
      return queued.handle;
    },
    close() {},
  };
  const controllerOptions = {
    app,
    catalog,
    repository,
    applicationVersion: "6.2.1",
    downloadText(text, name, type) { downloads.push({ text, name, type }); },
    t,
    getLocale: () => "en",
    requestRender() {},
    requestFocus() {},
    setStatus(status) { statuses.push(status); },
    fetchImpl: options.fetchImpl,
    hashImpl: options.hashImpl,
    now: () => new Date("2026-08-21T12:00:00.000Z"),
  };
  if (!options.defaultTaskClient) controllerOptions.taskClientFactory = () => taskClient;
  const controller = createResearchController(controllerOptions);
  return { controller, repository, app, statuses, downloads, taskCalls };
}

function importedFixture(overrides = {}) {
  return {
    schemaVersion: "1.0.0",
    kind: "observation-dataset-import-result",
    format: "csv",
    dataset: createNormalizedDataset(),
    qualityReport: createQualityReport(),
    warnings: [],
    stats: { bytes: 10, rowCount: 4, columnCount: 13 },
    ...overrides,
  };
}

test("view gaps: source fallbacks, unknown targets, kill readiness and result edges", () => {
  const state = createResearchState();
  state.selectedDataset = createDatasetRecord({
    qualityReport: createQualityReport({
      errors: [{ severity: "error", code: "E1", message: "bad cell", path: "observations[0].value" }],
    }),
  });
  const html = render(state, { sourceRecord: {} });
  assert.match(html, /href="about:blank"/);
  assert.match(html, /10\.6084\/m9\.figshare\.28342064\.v1/);
  assert.match(html, /10\.1038\/s41597-025-05356-3/);
  assert.match(html, /Aida, Honoka; Ying, Bei-Wen \(2025\)/);
  assert.match(html, /<small>observations\[0\]\.value<\/small>/);

  const unknownCatalog = createCatalogFixture();
  delete unknownCatalog.resolvedModel.parameterSet;
  const unknownHtml = render(createResearchState(), { catalog: unknownCatalog });
  assert.match(unknownHtml, /research\.condition\.unknownValue/);

  const killState = createResearchState();
  killState.selectedDataset = createDatasetRecord({
    killEligible: true,
    workflowEligible: false,
    normalizedDataset: {
      ...createNormalizedDataset(),
      metadata: { datasetId: "kill", title: "Kill", license: "CC0" },
      observations: [
        ...Array.from({ length: 7 }, (_, index) => ({
          observationId: `t${index}`,
          independentUnitId: "unit-a",
          role: "training",
          timeHours: index + 1,
          value: 5,
          censoring: "none",
          censoringBounds: null,
          conditions: {},
        })),
        {
          observationId: "v1",
          independentUnitId: "unit-b",
          role: "validation",
          timeHours: 1,
          value: 5,
          censoring: "none",
          censoringBounds: null,
          conditions: {},
        },
      ],
    },
  });
  const killHtml = render(killState);
  assert.match(killHtml, /7 \/ 7/);
  assert.match(killHtml, /research\.kill\.readiness\.fitReady/);
  assert.match(killHtml, /unknown/);

  const killResultState = createResearchState();
  killResultState.activeSection = "analysis";
  killResultState.killResult = {
    status: "FIT_COMPLETED",
    runMetadata: {},
    strains: {
      S: {
        status: "NOT_IDENTIFIABLE",
        fittedParameters: {},
        standardErrors: {},
        confidenceIntervals95: { zMicMgPerL: [0.04, 0.06] },
        validationMetrics: {
          temporalResidualDiagnostics: {
            trajectories: [{ exactObservationCount: 1, leftCensoredObservationCount: 0, spearmanRho: 0.5, status: "low", highMagnitudeTrend: false }],
          },
        },
        fitDiagnostics: {},
        unitGrowthRateIdentifiability: {
          criterion: 42,
          units: [
            { independentUnitId: "u1", concentrationMgPerL: 0.1, status: "lower-unidentified", oneSided95Bound: null, postBaselineObservationCount: 1, censoredObservationCount: 0, exactAtDetectionLimitCount: 0 },
            { independentUnitId: "u2", concentrationMgPerL: 0.2, status: "lower-unidentified", oneSided95Bound: -1.5, postBaselineObservationCount: 1, censoredObservationCount: 0, exactAtDetectionLimitCount: 0 },
          ],
        },
      },
      T: { status: "NOT_IDENTIFIABLE", fittedParameters: {}, standardErrors: {}, validationMetrics: {}, fitDiagnostics: {}, unitGrowthRateIdentifiability: {} },
    },
  };
  const killResultHtml = render(killResultState);
  assert.match(killResultHtml, /\[0\.04, 0\.06\]/);
  assert.match(killResultHtml, /-1\.5/);
  assert.match(killResultHtml, /<td>—<\/td>/);
  assert.doesNotMatch(killResultHtml, /NaN/);

  const noStrains = createResearchState();
  noStrains.activeSection = "analysis";
  noStrains.killResult = { status: "FIT_COMPLETED" };
  const noStrainsHtml = render(noStrains);
  assert.match(noStrainsHtml, /research\.kill\.resultHeading/);
  assert.doesNotMatch(noStrainsHtml, /research\.kill\.unitHeading/);

  const failedState = createResearchState();
  failedState.activeSection = "analysis";
  failedState.selectedDataset = createDatasetRecord();
  failedState.analyses = [
    { id: "failed", status: "failed", result: null, completedAt: "2026-08-21T00:00:00Z" },
    { id: "done-no-result", status: "completed", result: null, datasetRef: { id: "d", revision: 0 } },
  ];
  const failedHtml = render(failedState);
  assert.match(failedHtml, /research\.analysis\.status\.failed/);
  assert.match(failedHtml, /research-chip-danger/);
  assert.match(failedHtml, /<td>— · r—<\/td>/);
  assert.match(failedHtml, /done-no-result[^>]*disabled/);

  const packageState = createResearchState();
  packageState.activeSection = "analysis";
  packageState.packageOperation = "inspect";
  packageState.packageCancelling = false;
  packageState.replayPreview = { replayable: false, status: "inspect_only", reasons: [], result: createResearchResult() };
  const packageHtml = render(packageState);
  assert.match(packageHtml, /research\.results\.trainingRole/);
  assert.match(packageHtml, /data-action="research-package-cancel" >/);
  assert.match(packageHtml, /data-action="research-package-replay" disabled/);

  packageState.packageOperation = null;
  packageState.busy = true;
  assert.match(render(packageState), /data-action="research-run" disabled/);
  packageState.busy = false;
  packageState.running = true;
  packageState.cancelling = false;
  assert.match(render(packageState), /data-action="research-cancel" >/);
});

test("view gaps: growth, result summary and warning fallbacks", () => {
  const base = createResearchResult();
  const growthState = createResearchState();
  growthState.activeSection = "results";
  growthState.selectedDataset = createDatasetRecord();
  growthState.result = {
    ...base,
    growthComparison: {
      selection: { selectedModel: "m", sourceRole: "training", metric: "macroRmse", selectedScore: 0.1, frozenBeforeDevelopment: true, tieOrder: ["m", "b"], tieTolerance: 1e-10 },
      crossValidation: { candidates: { m: { score: 0.1, eligible: true } } },
      development: { selected: { status: "ok", metrics: {} }, baseline: { status: "ok", metrics: {} } },
    },
  };
  const growthHtml = render(growthState);
  assert.match(growthHtml, /m → b/);
  assert.doesNotMatch(growthHtml, /NaN/);

  const noCvState = createResearchState();
  noCvState.activeSection = "results";
  noCvState.selectedDataset = createDatasetRecord();
  noCvState.result = {
    ...base,
    growthComparison: {
      selection: { selectedModel: "m" },
      development: { selected: { status: "ok", metrics: {} }, baseline: { status: "ok", metrics: {} } },
    },
  };
  const noCvHtml = render(noCvState);
  assert.match(noCvHtml, /research\.growth\.cv/);
  assert.doesNotMatch(noCvHtml, /NaN/);

  const summaryState = createResearchState();
  summaryState.activeSection = "results";
  summaryState.selectedDataset = createDatasetRecord();
  summaryState.result = {
    ...base,
    status: "FIT_NOT_CONVERGED",
    reproducibility: undefined,
    training: { ...base.training, fitDiagnostics: { sigmaAtLowerBound: true }, residualSummary: undefined },
    validation: { ...base.validation, metrics: undefined, independentUnits: undefined },
    identifiability: undefined,
    capability: { level: "L2", gates: [{ passed: true, code: "OK", message: "ok" }], warnings: undefined },
    warnings: undefined,
    dataset: {},
  };
  const summaryHtml = render(summaryState);
  assert.match(summaryHtml, /research\.results\.fitStatus\.FIT_NOT_CONVERGED/);
  assert.match(summaryHtml, /<dd>true<\/dd>/);
  assert.match(summaryHtml, /—\/—/);
  assert.doesNotMatch(summaryHtml, /NaN/);
  assert.doesNotMatch(summaryHtml, /research\.results\.slices/);
  assert.doesNotMatch(summaryHtml, /undefined/);

  const trainingStatusState = createResearchState();
  trainingStatusState.activeSection = "results";
  trainingStatusState.result = { ...base, training: { ...base.training, status: "TRAINING_STATUS" } };
  assert.match(render(trainingStatusState), /research\.results\.fitStatus\.TRAINING_STATUS/);

  for (const psi of [0, undefined]) {
    const doublingState = createResearchState();
    doublingState.activeSection = "results";
    doublingState.result = {
      ...base,
      training: {
        ...base.training,
        fittedBiologicalParameters: psi === undefined ? {} : { ...base.training.fittedBiologicalParameters, psiMaxLog10PerHour: psi },
      },
    };
    const doublingHtml = render(doublingState);
    assert.match(doublingHtml, /<dd>— min<\/dd>/);
    assert.doesNotMatch(doublingHtml, /NaN/);
  }

  const slicesState = createResearchState();
  slicesState.activeSection = "results";
  slicesState.selectedDataset = createDatasetRecord();
  slicesState.selectedAnalysis = { id: "saved-run-id" };
  slicesState.result = {
    ...base,
    reproducibility: undefined,
    validation: undefined,
    identifiability: { objectiveSlices: [{ parameter: "p", interpretation: "flat" }] },
  };
  const slicesHtml = render(slicesState);
  assert.match(slicesHtml, /research\.results\.runLabel/);
  assert.match(slicesHtml, /research\.results\.slices/);
  assert.match(slicesHtml, /<tbody><\/tbody>/);
  assert.doesNotMatch(slicesHtml, /NaN/);

  const calibrationCases = [
    { dataset: createNormalizedDataset({ observations: [{ independentUnitId: "Curve00026|Round01_0026", conditions: { medium: { conditionId: "Cond00003" } } }] }), expect: /research\.growth\.predictionCalibrationYes/ },
    { dataset: null, expect: /research\.growth\.predictionCalibrationUnknown/ },
    { dataset: createNormalizedDataset({ observations: [{ independentUnitId: "Curve00026|Round01_0026", conditions: { medium: { foo: "bar" } } }] }), expect: /research\.growth\.predictionCalibrationUnknown/ },
  ];
  for (const testCase of calibrationCases) {
    const calibrationState = createResearchState();
    calibrationState.activeSection = "results";
    calibrationState.selectedDataset = testCase.dataset;
    calibrationState.result = {
      ...base,
      growthComparison: {
        selection: { selectedModel: "m" },
        crossValidation: { candidates: { m: { score: 0.1, eligible: true, folds: [] } } },
        trainingFits: {},
        development: { selected: { status: "ok", metrics: {} }, baseline: { status: "ok", metrics: {} } },
        bootstrap: { intervals: {}, warnings: [] },
        trajectoryPrediction: {
          status: "available",
          fit: { model: "m", trainingIndependentUnitIds: ["Curve00025|Round01_0025"] },
          calibration: { calibrationIndependentUnitIds: ["Curve00026|Round01_0026"] },
        },
        warnings: [],
      },
    };
    const calibrationHtml = render(calibrationState);
    assert.match(calibrationHtml, testCase.expect);
    assert.doesNotMatch(calibrationHtml, /NaN/);
  }
});

test("controller gaps: render, default TaskClient, bundled QC failure and format detection", async () => {
  const harness = createHarness();
  await harness.controller.initialize();
  assert.match(harness.controller.render(), /id="main-content"/);
  harness.controller.state.activeSection = "design";
  assert.match(harness.controller.render(), /research-design-section/);

  const defaultHarness = createHarness({ defaultTaskClient: true });
  await defaultHarness.controller.initialize();
  defaultHarness.controller.state.csvMetadata = { datasetId: "d1", title: "T", license: "CC0" };
  await defaultHarness.controller.handleChange({
    name: "research-dataset-file",
    files: [{ name: "data.csv", type: "text/csv", size: 10, text: async () => "x" }],
  });
  assert.match(defaultHarness.controller.state.datasetError, /Browser Worker support is unavailable/);
  assert.equal(defaultHarness.taskCalls.length, 0);

  const bundledText = await readFile(new URL("../../../data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json", import.meta.url), "utf8");
  const bundledDataset = JSON.parse(bundledText);
  const parseTask = deferredHandle();
  const bundledHarness = createHarness({
    queuedRuns: [parseTask],
    fetchImpl: async () => ({ ok: true, text: async () => bundledText }),
    hashImpl: async () => TEST_HASH,
  });
  await bundledHarness.controller.initialize();
  const pending = bundledHarness.controller.handleClick("research-load-bundled", { dataset: {} });
  await new Promise((resolve) => setImmediate(resolve));
  parseTask.resolve(importedFixture({ format: "json", dataset: bundledDataset, qualityReport: createQualityReport({ valid: false }) }));
  await pending;
  assert.equal(bundledHarness.controller.state.selectedDataset.qualityReport.valid, false);
  assert.ok(bundledHarness.statuses.some((status) => status.key === "research.status.datasetQcOnly" && status.tone === "warning"));
  assert.equal((await bundledHarness.repository.listDatasets()).length, 0);

  const formatCases = [
    { file: { size: 10, text: async () => "x" }, format: "auto" },
    { file: { name: "data", type: "text/csv", size: 10, text: async () => "x" }, format: "csv" },
    { file: { name: "data", type: "application/json", size: 10, text: async () => "x" }, format: "json" },
  ];
  for (const testCase of formatCases) {
    const task = deferredHandle();
    const formatHarness = createHarness({ queuedRuns: [task] });
    await formatHarness.controller.initialize();
    formatHarness.controller.state.csvMetadata = { datasetId: "d1", title: "T", license: "CC0" };
    const formatPending = formatHarness.controller.handleChange({ name: "research-dataset-file", files: [testCase.file] });
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(formatHarness.taskCalls[0].payload.options.format, testCase.format);
    task.resolve(importedFixture({ format: testCase.format }));
    await formatPending;
  }
});

test("controller gaps: xlsx warnings, package progress, guards, kill cancel and save revisions", async () => {
  const sheetXml = `<worksheet><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>observationId</t></is></c></row></sheetData></worksheet>`;
  for (const variant of [
    { entries: (() => { const entries = workbookEntries({ sheetXml }); entries.delete("xl/workbook.xml"); return entries; })(), pattern: /from worksheet 1 \(1 worksheet present\)/ },
    { entries: workbookEntries({ sheetXml, sheetNames: ["One", "Two"], extraSheets: { two: sheetXml } }), pattern: /from worksheet "One" \(2 worksheets present\)/ },
  ]) {
    const bytes = buildXlsx(variant.entries);
    const task = deferredHandle();
    const harness = createHarness({ queuedRuns: [task] });
    await harness.controller.initialize();
    harness.controller.state.csvMetadata = { datasetId: "xlsx-import", title: "Excel", license: "CC0" };
    const pending = harness.controller.handleChange({
      name: "research-dataset-file",
      files: [{ name: "data.xlsx", size: bytes.byteLength, arrayBuffer: async () => bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) }],
    });
    await new Promise((resolve) => setImmediate(resolve));
    const imported = importedFixture();
    delete imported.warnings;
    task.resolve(imported);
    await pending;
    assert.equal(harness.controller.state.selectedDataset.importWarnings.length, 1);
    assert.match(harness.controller.state.selectedDataset.importWarnings[0].message, variant.pattern);
  }

  const inspection = deferredHandle();
  const packageHarness = createHarness({ queuedRuns: [inspection] });
  await packageHarness.controller.initialize();
  const progressNode = { value: 0 };
  const phaseNode = { textContent: "" };
  packageHarness.app.nodes.set("#research-package-progress", progressNode);
  packageHarness.app.nodes.set("#research-package-phase", phaseNode);
  const packagePending = packageHarness.controller.handleChange({
    name: "research-package-file",
    files: [{ name: "package.json", size: 2, text: async () => "{}" }],
  });
  await new Promise((resolve) => setImmediate(resolve));
  const onPackageProgress = packageHarness.taskCalls[0].runOptions.onProgress;
  onPackageProgress({ phase: "package:read", completed: 1, total: 2 });
  assert.equal(progressNode.value, 0.5);
  assert.equal(phaseNode.textContent, "research.progress.package_read");
  onPackageProgress({ phase: "package:read", fraction: 0.25 });
  assert.equal(progressNode.value, 0.25);
  onPackageProgress({ phase: "package:read", completed: 0, total: 0 });
  assert.equal(progressNode.value, 0);
  packageHarness.controller.state.packageCancelling = true;
  onPackageProgress({ phase: "package:read", fraction: 0.9 });
  assert.equal(progressNode.value, 0);
  packageHarness.controller.state.packageCancelling = false;
  inspection.resolve({ status: "inspect_only", reasons: [] });
  await packagePending;
  onPackageProgress({ phase: "package:read", fraction: 0.9 });
  assert.equal(progressNode.value, 0);

  const workflow = deferredHandle();
  const progressHarness = createHarness({ queuedRuns: [workflow] });
  await progressHarness.controller.initialize();
  const dataset = await progressHarness.repository.saveDataset(createDatasetRecord({ revision: 0 }));
  progressHarness.controller.state.datasets = [dataset];
  progressHarness.controller.state.selectedDataset = dataset;
  await progressHarness.controller.handleClick("research-run", { dataset: {} });
  progressHarness.taskCalls[0].runOptions.onProgress({ phase: "fit", completed: 1, total: 4 });
  assert.equal(progressHarness.controller.state.progress.fraction, 0.25);
  assert.equal(progressHarness.controller.state.progress.phase, "fit");
  workflow.resolve(createResearchResult());
  await workflow.handle.promise;
  await new Promise((resolve) => setImmediate(resolve));

  const guardHarness = createHarness();
  await guardHarness.controller.initialize();
  const guardDataset = await guardHarness.repository.saveDataset(createDatasetRecord({ revision: 0 }));
  guardHarness.controller.state.datasets = [guardDataset];
  guardHarness.controller.state.selectedDataset = guardDataset;
  for (const mutate of [
    () => { guardHarness.controller.state.running = true; },
    () => { guardHarness.controller.state.running = false; guardHarness.controller.state.busy = true; },
    () => { guardHarness.controller.state.busy = false; guardHarness.controller.state.packageOperation = "inspect"; },
  ]) {
    mutate();
    await guardHarness.controller.handleClick("research-run", { dataset: {} });
  }
  guardHarness.controller.state.packageOperation = null;
  guardHarness.controller.dispose();
  await guardHarness.controller.handleClick("research-run", { dataset: {} });
  assert.equal(guardHarness.taskCalls.length, 0);

  const invalidKill = createHarness();
  await invalidKill.controller.initialize();
  invalidKill.controller.state.selectedDataset = createDatasetRecord({
    killEligible: true,
    workflowEligible: false,
    qualityReport: createQualityReport({ valid: false }),
  });
  await invalidKill.controller.handleClick("research-run", { dataset: {} });
  assert.equal(invalidKill.taskCalls.length, 0);
  assert.equal(invalidKill.controller.state.analysisError, "research.kill.disabledReason");

  const lateTask = deferredHandle();
  lateTask.handle.cancel = function cancel() { this.cancelCalls += 1; return true; };
  const lateHarness = createHarness({ queuedRuns: [lateTask] });
  await lateHarness.controller.initialize();
  lateHarness.controller.state.selectedDataset = createDatasetRecord({ killEligible: true, workflowEligible: false });
  await lateHarness.controller.handleClick("research-run", { dataset: {} });
  assert.equal(lateHarness.controller.cancelAnalysis(), true);
  lateTask.resolve({ status: "FIT_COMPLETED" });
  await lateTask.handle.promise;
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(lateHarness.controller.state.running, false);
  assert.equal(lateHarness.controller.state.cancelling, false);
  assert.equal(lateHarness.controller.state.killResult, null);
  assert.equal(lateHarness.controller.state.progress.phase, "cancelled");

  const disposeTask = deferredHandle();
  const disposeHarness = createHarness({ queuedRuns: [disposeTask] });
  await disposeHarness.controller.initialize();
  disposeHarness.controller.state.selectedDataset = createDatasetRecord({ killEligible: true, workflowEligible: false });
  await disposeHarness.controller.handleClick("research-run", { dataset: {} });
  disposeHarness.controller.dispose();
  await disposeTask.handle.promise.catch(() => {});
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(disposeHarness.controller.state.running, false);
  assert.equal(disposeHarness.controller.state.progress.phase, "cancelled");
  assert.equal(disposeHarness.controller.state.analysisError, null);

  const importTask = deferredHandle();
  const importHarness = createHarness({ queuedRuns: [importTask] });
  await importHarness.controller.initialize();
  importHarness.controller.state.csvMetadata = { datasetId: "d1", title: "T", license: "CC0" };
  const importPending = importHarness.controller.handleChange({
    name: "research-dataset-file",
    files: [{ name: "data.csv", size: 10, text: async () => "x" }],
  });
  await new Promise((resolve) => setImmediate(resolve));
  importHarness.controller.dispose();
  assert.equal(importTask.handle.cancelCalls, 1);
  await importPending;

  const sourceTextTask = deferredHandle();
  const sourceTextHarness = createHarness({ queuedRuns: [sourceTextTask] });
  await sourceTextHarness.controller.initialize();
  sourceTextHarness.controller.state.selectedDataset = createDatasetRecord({
    killEligible: true,
    workflowEligible: false,
    normalizedDataset: undefined,
    sourceText: "raw kill text",
  });
  await sourceTextHarness.controller.handleClick("research-run", { dataset: {} });
  assert.equal(sourceTextHarness.taskCalls[0].payload.options.datasetInput, "raw kill text");
  sourceTextTask.resolve({ status: "FIT_COMPLETED" });
  await sourceTextTask.handle.promise;
  await new Promise((resolve) => setImmediate(resolve));

  const chartNode = { innerHTML: "" };
  const afterHarness = createHarness();
  await afterHarness.controller.initialize();
  afterHarness.app.nodes.set("#research-chart-dashboard", chartNode);
  afterHarness.controller.state.activeSection = "results";
  afterHarness.controller.state.result = createResearchResult();
  afterHarness.controller.state.selectedDataset = null;
  afterHarness.controller.afterRender();
  assert.equal(chartNode.innerHTML, "");
  afterHarness.controller.state.result = null;
  afterHarness.controller.state.selectedDataset = createDatasetRecord();
  afterHarness.controller.afterRender();
  assert.equal(chartNode.innerHTML, "");

  const baseRepository = new MemoryProjectRepository();
  const wrappedRepository = {
    ...baseRepository,
    listDatasets: (...args) => baseRepository.listDatasets(...args),
    listAnalyses: (...args) => baseRepository.listAnalyses(...args),
    loadDataset: (...args) => baseRepository.loadDataset(...args),
    loadAnalysis: (...args) => baseRepository.loadAnalysis(...args),
    saveAnalysis: (...args) => baseRepository.saveAnalysis(...args),
    async saveDataset(record) {
      const saved = await baseRepository.saveDataset(record);
      return { ...saved, updatedAt: undefined };
    },
  };
  const revisionHarness = createHarness({ repository: wrappedRepository });
  await revisionHarness.controller.initialize();
  revisionHarness.controller.state.datasets = [{ id: "other", updatedAt: undefined }];
  revisionHarness.controller.state.selectedDataset = createDatasetRecord({ revision: undefined, qualityReport: createQualityReport({ valid: true }) });
  await revisionHarness.controller.save();
  assert.equal(revisionHarness.controller.state.selectedDataset.revision, 1);
  assert.ok(revisionHarness.statuses.some((status) => status.key === "research.status.saved"));

  const sameHarness = createHarness();
  await sameHarness.controller.initialize();
  sameHarness.controller.state.datasets = [createDatasetRecord({ id: "same", revision: 5, contentHash: "old" })];
  sameHarness.controller.state.selectedDataset = createDatasetRecord({ id: "same", revision: 0, contentHash: TEST_HASH, qualityReport: createQualityReport({ valid: true }) });
  await sameHarness.controller.save();
  assert.equal(sameHarness.controller.state.selectedDataset.revision, 6);

  const freshHarness = createHarness();
  await freshHarness.controller.initialize();
  freshHarness.controller.state.datasets = [];
  freshHarness.controller.state.selectedDataset = createDatasetRecord({ revision: 2, qualityReport: createQualityReport({ valid: true }) });
  await freshHarness.controller.save();
  assert.equal(freshHarness.controller.state.selectedDataset.revision, 3);
});

test("xlsx gaps: EOCD scanning, truncation, missing references, shared strings and row limits", async () => {
  await assert.rejects(xlsxToCsv(new Uint8Array(32), { inflateRaw: null }), (error) => error.code === "XLSX_NOT_ZIP");

  const sheetXml = `<worksheet><sheetData><row r="1"><c r="A1"><v>1</v></c></row></sheetData></worksheet>`;
  const base = buildXlsx(workbookEntries({ sheetXml }));
  const view = new DataView(base.buffer, base.byteOffset, base.byteLength);
  const end = base.byteLength - 22;
  const start = view.getUint32(end + 16, true);
  const badLocal = new Uint8Array(base);
  new DataView(badLocal.buffer).setUint32(start + 42, badLocal.byteLength - 2, true);
  await assert.rejects(xlsxToCsv(badLocal, { inflateRaw: null }), (error) => error.code === "XLSX_TRUNCATED");

  const badCentral = new Uint8Array(base);
  const centralView = new DataView(badCentral.buffer);
  centralView.setUint32(end + 12, 0, true);
  centralView.setUint32(end + 16, badCentral.byteLength, true);
  await assert.rejects(xlsxToCsv(badCentral, { inflateRaw: null }), (error) => error.code === "XLSX_TRUNCATED");

  const noReference = await xlsxToCsv(buildXlsx(workbookEntries({
    sheetXml: '<worksheet><sheetData><row r="1"><c><v>1</v></c><c r="B1"><v>2</v></c></row></sheetData></worksheet>',
  })), { inflateRaw: null });
  assert.equal(noReference.csv, ",2");

  const withComment = new Uint8Array(base.byteLength + 4);
  withComment.set(base);
  new DataView(withComment.buffer).setUint16(base.byteLength - 22 + 20, 2, true);
  await assert.rejects(xlsxToCsv(withComment, { inflateRaw: null }), (error) => error.code === "XLSX_NOT_ZIP");

  const shared = await xlsxToCsv(buildXlsx(workbookEntries({
    sheetXml: '<worksheet><sheetData><row r="1"><c r="A1" t="s"><v>99</v></c><c r="B1" t="s"><v>x</v></c></row></sheetData></worksheet>',
    sharedStrings: ["only"],
  })), { inflateRaw: null });
  assert.equal(shared.csv, ",");

  await assert.rejects(xlsxToCsv(buildXlsx(workbookEntries({
    sheetXml: '<worksheet><sheetData><row r="100001"><c r="A100001"><v>1</v></c></row></sheetData></worksheet>',
  })), { inflateRaw: null }), (error) => error.code === "XLSX_TOO_WIDE");
});

test("charts gaps: extent fallback, precision fallback, exponent format, empty selection and height", () => {
  assert.deepEqual(alignedValidationRows({}, {}), []);
  assert.deepEqual(alignedValidationRows({ observations: undefined }, { validation: undefined }), []);

  const container = { innerHTML: "" };
  renderResearchCharts(container, {
    dataset: { observations: [{ role: "validation", independentUnitId: "u", timeHours: undefined, value: undefined }] },
    result: {
      validation: { predictions: [], residuals: [] },
      analyses: {
        scalarOutput: { name: "psi" },
        sensitivity: {
          local: { byParameter: { a: { outputs: { psi: { derivative: 1 } } } } },
          morris: { byParameter: {} },
          sobolJansen: { byParameter: { a: { outputs: { psi: { firstOrder: 0.5, totalOrder: 0.7, precision: {} } } } } },
        },
      },
    },
    selectedValidationUnit: "u",
    locale: "en",
  });
  assert.equal((container.innerHTML.match(/<figure/g) ?? []).length, 5);
  assert.match(container.innerHTML, /<text y="18" text-anchor="middle">0\.25<\/text>/);
  assert.match(container.innerHTML, /research-observed-point/);
  assert.match(container.innerHTML, /assessed=—; imprecise=—; valid=—; invalid=—/);

  const base = createResearchResult();
  const exponent = serializeResearchDashboard({
    dataset: createNormalizedDataset(),
    result: {
      ...base,
      analyses: {
        ...base.analyses,
        parameterScan: {
          results: [{ status: "ok", parameters: { psiMaxLog10PerHour: 0.2, "initialStates.pooled.log10PopulationDensity": 5.8 }, value: 0.0001 }],
        },
      },
    },
    selectedValidationUnit: "validation-unit",
    locale: "en",
  });
  assert.match(exponent, /1\.00e-4/);

  const emptySelection = { innerHTML: "" };
  renderResearchCharts(emptySelection, { dataset: createNormalizedDataset(), result: createResearchResult(), locale: "en" });
  assert.match(emptySelection.innerHTML, /research-overlay-empty-title/);
  assert.match(emptySelection.innerHTML, /research-residuals-empty-title/);

  const tall = serializeResearchDashboard({
    dataset: createNormalizedDataset(),
    result: {
      ...base,
      analyses: {
        ...base.analyses,
        sensitivity: {
          ...base.analyses.sensitivity,
          sobolJansen: {
            ...base.analyses.sensitivity.sobolJansen,
            byParameter: { a: { outputs: { predictedOdAt10Hours: { firstOrder: 0.5, totalOrder: 0.7, precision: { issues: ["A", "B", "C"] } } } } },
          },
        },
      },
    },
    selectedValidationUnit: "validation-unit",
    locale: "en",
  });
  assert.match(tall, /height="1929\.75"/);
  const normal = serializeResearchDashboard({
    dataset: createNormalizedDataset(),
    result: createResearchResult(),
    selectedValidationUnit: "validation-unit",
    locale: "en",
  });
  assert.match(normal, /height="1626\.3000000000002"/);
});

test("worker gaps: non-function alias, default api and undefined inputs", () => {
  assert.throws(
    () => resolveResearchWorkflow({ runEcolabResearchWorkflow: "not-a-function", runResearchWorkflow: () => "ok" }),
    (error) => error.code === "RESEARCH_WORKFLOW_UNAVAILABLE",
  );
  assert.throws(() => resolveResearchWorkflow(undefined), (error) => error.code === "RESEARCH_WORKFLOW_UNAVAILABLE");
  assert.throws(() => resolveResearchWorkflow(42), (error) => error.code === "RESEARCH_WORKFLOW_UNAVAILABLE");
  assert.throws(() => resolveResearchWorkflow({ runEcolabResearchWorkflow: null }), (error) => error.code === "RESEARCH_WORKFLOW_UNAVAILABLE");

  const api = researchAnalysisApi();
  assert.equal(typeof api.runResearchWorkflow, "function");
  assert.equal(typeof api.runEcolabResearchWorkflow, "function");
  const fn = () => "ok";
  const custom = researchAnalysisApi({ runResearchWorkflow: fn, other: 1 });
  assert.equal(custom.runResearchWorkflow, fn);
  assert.equal(custom.other, 1);
});
