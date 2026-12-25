import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { MemoryProjectRepository } from "../persistence.js";
import {
  buildCompletedAnalysisRecord,
  createResearchController,
  selectRestorableResearch,
} from "../research/controller.js";
import {
  TEST_HASH,
  createCatalogFixture,
  createDatasetRecord,
  createNormalizedDataset,
  createQualityReport,
  createResearchResult,
} from "./research-test-fixtures.js";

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
  const focusRequests = [];
  let renderCount = 0;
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
  const controller = createResearchController({
    app,
    catalog,
    repository,
    applicationVersion: "6.2.1",
    downloadText(text, name, type) { downloads.push({ text, name, type }); },
    t(key, params = {}) {
      return Object.entries(params).reduce(
        (text, [name, value]) => text.replaceAll(`{${name}}`, String(value)),
        key,
      );
    },
    getLocale: () => "en",
    requestRender() { renderCount += 1; },
    requestFocus(key) { focusRequests.push(key); },
    setStatus(status) { statuses.push(status); },
    taskClientFactory() { return taskClient; },
    fetchImpl: options.fetchImpl,
    hashImpl: options.hashImpl,
    now: options.now ?? (() => new Date("2026-08-21T12:00:00.000Z")),
  });
  return {
    controller,
    repository,
    app,
    statuses,
    downloads,
    focusRequests,
    taskCalls,
    get renderCount() { return renderCount; },
  };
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

test("importFile handles csv, json, auto and failure paths", async () => {
  const csvTask = deferredHandle();
  const harness = createHarness({ queuedRuns: [csvTask] });
  await harness.controller.initialize();
  harness.controller.state.csvMetadata = { datasetId: "d1", title: "T", license: "CC-BY-4.0" };
  await harness.controller.handleChange({ name: "research-dataset-file", files: [] });
  assert.equal(harness.taskCalls.length, 0);

  const csvFile = {
    name: "data.csv",
    type: "text/csv",
    size: 10,
    text: async () => "csv text",
  };
  const pending = harness.controller.handleChange({ name: "research-dataset-file", files: [csvFile] });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(harness.taskCalls[0].kind, "dataset.parse");
  assert.equal(harness.taskCalls[0].payload.options.format, "csv");
  assert.deepEqual(harness.taskCalls[0].payload.options.datasetMetadata, { datasetId: "d1", title: "T", license: "CC-BY-4.0" });
  csvTask.resolve(importedFixture());
  await pending;
  assert.equal(harness.controller.state.lastImport.format, "csv");
  assert.equal(harness.controller.state.selectedDataset.sourceFormat, "csv");
  assert.ok(harness.statuses.some((status) => status.key === "research.status.imported"));

  const jsonTask = deferredHandle();
  const jsonHarness = createHarness({ queuedRuns: [jsonTask] });
  await jsonHarness.controller.initialize();
  const jsonFile = { name: "data.json", type: "application/json", size: 10, text: async () => "{}" };
  const jsonPending = jsonHarness.controller.handleChange({ name: "research-dataset-file", files: [jsonFile] });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(jsonHarness.taskCalls[0].payload.options.format, "json");
  jsonTask.resolve(importedFixture({ format: "json" }));
  await jsonPending;
  assert.equal(jsonHarness.controller.state.selectedDataset.sourceFormat, "json");

  const autoTask = deferredHandle();
  const autoHarness = createHarness({ queuedRuns: [autoTask] });
  await autoHarness.controller.initialize();
  const autoFile = { name: "data.txt", size: 10, text: async () => "x" };
  const autoPending = autoHarness.controller.handleChange({ name: "research-dataset-file", files: [autoFile] });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(autoHarness.taskCalls[0].payload.options.format, "auto");
  autoTask.resolve(importedFixture({ format: "auto" }));
  await autoPending;

  const invalidTask = deferredHandle();
  const invalidHarness = createHarness({ queuedRuns: [invalidTask] });
  await invalidHarness.controller.initialize();
  const invalidFile = { name: "data.csv", type: "text/csv", size: 10, text: async () => "x" };
  invalidHarness.controller.state.csvMetadata = { datasetId: "d1", title: "T", license: "CC-BY-4.0" };
  const invalidPending = invalidHarness.controller.handleChange({ name: "research-dataset-file", files: [invalidFile] });
  await new Promise((resolve) => setImmediate(resolve));
  invalidTask.resolve(importedFixture({ qualityReport: createQualityReport({ valid: false }) }));
  await invalidPending;
  assert.equal(invalidHarness.controller.state.selectedDataset.qualityReport.valid, false);
  assert.ok(invalidHarness.statuses.some((status) => status.key === "research.status.qcFailed"));

  const errorTask = deferredHandle();
  const errorHarness = createHarness({ queuedRuns: [errorTask] });
  await errorHarness.controller.initialize();
  errorHarness.controller.state.csvMetadata = { datasetId: "d1", title: "T", license: "CC-BY-4.0" };
  const errorPending = errorHarness.controller.handleChange({ name: "research-dataset-file", files: [invalidFile] });
  await new Promise((resolve) => setImmediate(resolve));
  errorTask.reject("string failure");
  await errorPending;
  assert.equal(errorHarness.controller.state.datasetError, "string failure");
  assert.ok(errorHarness.statuses.some((status) => status.key === "research.status.datasetError"));
});

test("loadBundled persists a verified bundled dataset and reports fetch failures", async () => {
  const bundledText = await readFile(new URL("../../../data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json", import.meta.url), "utf8");
  const bundledDataset = JSON.parse(bundledText);
  const parseTask = deferredHandle();
  const harness = createHarness({
    queuedRuns: [parseTask],
    fetchImpl: async () => ({ ok: true, text: async () => bundledText }),
    hashImpl: async () => TEST_HASH,
  });
  await harness.controller.initialize();
  const pending = harness.controller.handleClick("research-load-bundled", { dataset: {} });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(harness.taskCalls[0].kind, "dataset.parse");
  parseTask.resolve(importedFixture({ format: "json", dataset: bundledDataset }));
  await pending;
  assert.equal(harness.controller.state.selectedDataset.sourceKind, "bundled");
  assert.ok(harness.statuses.some((status) => status.key === "research.status.datasetReady"));

  const failing = createHarness({
    fetchImpl: async () => { throw "fetch failed"; },
  });
  await failing.controller.initialize();
  await failing.controller.handleClick("research-load-bundled", { dataset: {} });
  assert.equal(failing.controller.state.datasetError, "fetch failed");
  assert.ok(failing.statuses.some((status) => status.key === "research.status.datasetError"));
});

test("progress updates ignore cancellation and handle missing fractions", async () => {
  const workflow = deferredHandle();
  const harness = createHarness({ queuedRuns: [workflow] });
  await harness.controller.initialize();
  const dataset = await harness.repository.saveDataset(createDatasetRecord({ revision: 0 }));
  harness.controller.state.datasets = [dataset];
  harness.controller.state.selectedDataset = dataset;
  await harness.controller.handleClick("research-run", { dataset: {} });
  const onProgress = harness.taskCalls[0].runOptions.onProgress;

  harness.controller.state.cancelling = true;
  onProgress({ phase: "x", completed: 1, total: 2, fraction: 0.5 });
  assert.equal(harness.controller.state.progress.phase, "research_workflow");
  harness.controller.state.cancelling = false;

  onProgress({ phase: "", completed: 0, total: 0 });
  assert.equal(harness.controller.state.progress.phase, "idle");
  assert.equal(harness.controller.state.progress.fraction, 0);

  onProgress({ phase: "training:fit", completed: 1, total: 0 });
  assert.equal(harness.controller.state.progress.phase, "training_fit");
  assert.equal(harness.controller.state.progress.fraction, 0);

  workflow.resolve(createResearchResult());
  await workflow.handle.promise;
  await new Promise((resolve) => setImmediate(resolve));
});

test("runAnalysis covers kill workflow, unavailable datasets, cancellation and disposal", async () => {
  const killTask = deferredHandle();
  const killHarness = createHarness({ queuedRuns: [killTask] });
  await killHarness.controller.initialize();
  const killDataset = createDatasetRecord({
    id: "kill-dataset",
    killEligible: true,
    workflowEligible: false,
    sourceFormat: "csv",
  });
  killHarness.controller.state.selectedDataset = killDataset;
  await killHarness.controller.handleClick("research-run", { dataset: {} });
  assert.equal(killHarness.taskCalls[0].kind, "analysis.kill-workflow");
  assert.equal(killHarness.taskCalls[0].payload.options.restarts, 6);
  assert.equal(killHarness.taskCalls[0].payload.options.bootstrapReplicates, 500);
  killTask.resolve({ status: "FIT_COMPLETED" });
  await killTask.handle.promise;
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(killHarness.controller.state.killResult.status, "FIT_COMPLETED");
  assert.equal(killHarness.controller.state.result, null);
  assert.ok(killHarness.statuses.some((status) => status.key === "research.status.completed"));

  const killErrorTask = deferredHandle();
  const killErrorHarness = createHarness({ queuedRuns: [killErrorTask] });
  await killErrorHarness.controller.initialize();
  killErrorHarness.controller.state.selectedDataset = killDataset;
  await killErrorHarness.controller.handleClick("research-run", { dataset: {} });
  killErrorTask.reject("kill failed");
  await killErrorTask.handle.promise.catch(() => {});
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(killErrorHarness.controller.state.analysisError, "kill failed");

  const killCancelTask = deferredHandle();
  const killCancelHarness = createHarness({ queuedRuns: [killCancelTask] });
  await killCancelHarness.controller.initialize();
  killCancelHarness.controller.state.selectedDataset = killDataset;
  await killCancelHarness.controller.handleClick("research-run", { dataset: {} });
  killCancelHarness.controller.state.cancelling = true;
  killCancelTask.reject(Object.assign(new Error("cancelled"), { code: "ANALYSIS_CANCELLED" }));
  await killCancelTask.handle.promise.catch(() => {});
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(killCancelHarness.controller.state.progress.phase, "cancelled");

  const unavailable = createHarness();
  await unavailable.controller.initialize();
  unavailable.controller.state.selectedDataset = createDatasetRecord({ workflowEligible: false, killEligible: false });
  await unavailable.controller.handleClick("research-run", { dataset: {} });
  assert.equal(unavailable.taskCalls.length, 0);
  assert.equal(unavailable.controller.state.analysisError, "research.analysis.disabledReason");

  const cancelErrorTask = deferredHandle();
  const cancelErrorHarness = createHarness({ queuedRuns: [cancelErrorTask] });
  await cancelErrorHarness.controller.initialize();
  const dataset = await cancelErrorHarness.repository.saveDataset(createDatasetRecord({ revision: 0 }));
  cancelErrorHarness.controller.state.datasets = [dataset];
  cancelErrorHarness.controller.state.selectedDataset = dataset;
  await cancelErrorHarness.controller.handleClick("research-run", { dataset: {} });
  cancelErrorTask.reject(Object.assign(new Error("cancelled"), { code: "ANALYSIS_CANCELLED" }));
  await cancelErrorTask.handle.promise.catch(() => {});
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(cancelErrorHarness.controller.state.progress.phase, "cancelled");
  assert.equal(cancelErrorHarness.controller.state.analysisError, null);

  const disposedTask = deferredHandle();
  const disposedHarness = createHarness({ queuedRuns: [disposedTask] });
  await disposedHarness.controller.initialize();
  const disposedDataset = await disposedHarness.repository.saveDataset(createDatasetRecord({ revision: 0 }));
  disposedHarness.controller.state.datasets = [disposedDataset];
  disposedHarness.controller.state.selectedDataset = disposedDataset;
  await disposedHarness.controller.handleClick("research-run", { dataset: {} });
  disposedHarness.controller.dispose();
  await disposedTask.handle.promise.catch(() => {});
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(disposedHarness.controller.state.running, false);
});

test("cancelAnalysis handles idle and non-cancellable tasks", async () => {
  const harness = createHarness();
  await harness.controller.initialize();
  assert.equal(harness.controller.cancelAnalysis(), false);

  const handle = {
    promise: new Promise(() => {}),
    cancel() { return false; },
  };
  const queued = { handle };
  const runningHarness = createHarness({ queuedRuns: [queued] });
  await runningHarness.controller.initialize();
  const dataset = await runningHarness.repository.saveDataset(createDatasetRecord({ revision: 0 }));
  runningHarness.controller.state.datasets = [dataset];
  runningHarness.controller.state.selectedDataset = dataset;
  await runningHarness.controller.handleClick("research-run", { dataset: {} });
  assert.equal(runningHarness.controller.cancelAnalysis(), false);
  assert.equal(runningHarness.controller.state.cancelling, false);
});

test("selection, save and restore handle missing and persisted records", async () => {
  const harness = createHarness();
  await harness.controller.initialize();
  await assert.rejects(() => harness.controller.handleClick("research-select-dataset", { dataset: { id: "missing" } }), /savedNotFound/);
  await assert.rejects(() => harness.controller.handleClick("research-select-analysis", { dataset: { id: "missing" } }), /notComplete/);

  const dataset = await harness.repository.saveDataset(createDatasetRecord({ revision: 0 }));
  const failedAnalysis = await harness.repository.saveAnalysis({
    id: "failed-run",
    revision: 0,
    updatedAt: "2026-08-21T10:00:00.000Z",
    status: "failed",
    datasetRef: { id: dataset.id, revision: dataset.revision, contentHash: dataset.contentHash },
    result: null,
  });
  await assert.rejects(
    () => harness.controller.handleClick("research-select-analysis", { dataset: { id: failedAnalysis.id } }),
    /notComplete/,
  );

  const orphan = await harness.repository.saveAnalysis({
    id: "orphan-run",
    revision: 0,
    updatedAt: "2026-08-21T10:00:00.000Z",
    status: "completed",
    datasetRef: { id: "missing-dataset", revision: 0, contentHash: "x" },
    result: createResearchResult(),
  });
  await assert.rejects(
    () => harness.controller.handleClick("research-select-analysis", { dataset: { id: orphan.id } }),
    /datasetUnavailable/,
  );

  await harness.controller.save();
  assert.ok(harness.statuses.some((status) => status.key === "research.status.nothingToSave"));

  const run = {
    runId: "run-save",
    createdAt: "2026-08-21T12:00:00.000Z",
    applicationVersion: "6.2.1",
    seed: 1,
    preset: "small",
  };
  const record = buildCompletedAnalysisRecord({
    run,
    datasetRecord: dataset,
    result: createResearchResult(),
    completedAt: "2026-08-21T12:05:00.000Z",
  });
  harness.controller.state.selectedDataset = dataset;
  harness.controller.state.selectedAnalysis = record;
  harness.controller.state.analyses = [];
  await harness.controller.save();
  assert.ok((await harness.repository.listAnalyses()).some((analysis) => analysis.id === "run-save"));
  assert.equal(harness.controller.state.selectedAnalysis.id, "run-save");
  await harness.controller.save();
  assert.equal(harness.controller.state.selectedAnalysis.id, "run-save");

  const emptyRestore = createHarness();
  await emptyRestore.controller.initialize();
  await emptyRestore.controller.handleClick("restore", { dataset: {} });
  assert.ok(emptyRestore.statuses.some((status) => status.key === "research.status.noSaved"));

  const restoreHarness = createHarness();
  await restoreHarness.controller.initialize();
  const savedDataset = await restoreHarness.repository.saveDataset(createDatasetRecord({ revision: 0 }));
  await restoreHarness.repository.saveAnalysis(buildCompletedAnalysisRecord({
    run,
    datasetRecord: savedDataset,
    result: createResearchResult(),
    completedAt: "2026-08-21T12:05:00.000Z",
  }));
  await restoreHarness.controller.handleClick("restore", { dataset: {} });
  assert.equal(restoreHarness.controller.state.selectedDataset.id, savedDataset.id);
  assert.equal(restoreHarness.controller.state.selectedAnalysis.id, "run-save");
  assert.ok(restoreHarness.statuses.some((status) => status.key === "research.status.restored"));

  const refreshHarness = createHarness();
  await refreshHarness.controller.initialize();
  refreshHarness.controller.state.selectedDataset = { id: "stale", revision: 0, contentHash: "x" };
  refreshHarness.controller.state.selectedAnalysis = { id: "stale-analysis", status: "completed", result: {} };
  await refreshHarness.controller.refreshRecords();
  assert.equal(refreshHarness.controller.state.selectedDataset.id, "stale");
  assert.equal(refreshHarness.controller.state.selectedAnalysis, null);
  assert.equal(refreshHarness.controller.state.result, null);
});

test("exportResearch covers every kind, unknown kinds and slug fallback", async () => {
  const harness = createHarness();
  await harness.controller.initialize();
  const dataset = createDatasetRecord({ title: "!!!" });
  const resultWithoutRunId = { ...createResearchResult(), reproducibility: undefined };
  harness.controller.state.selectedDataset = dataset;
  harness.controller.state.result = resultWithoutRunId;
  harness.controller.state.selectedValidationUnit = "validation-unit";

  assert.equal(await harness.controller.handleClick("research-export-dataset", { dataset: {} }), true);
  assert.equal(harness.downloads[0].name, "research.normalized-dataset.csv");

  harness.controller.state.result = { ...createResearchResult(), reproducibility: { runId: "run-1" } };
  assert.equal(await harness.controller.handleClick("research-export-result", { dataset: {} }), true);
  assert.equal(harness.downloads[1].name, "run-1.fit-result.json");

  harness.controller.state.selectedDataset = createDatasetRecord({ title: "My Title" });
  harness.controller.state.result = null;
  harness.controller.state.killResult = { status: "FIT_COMPLETED" };
  assert.equal(await harness.controller.handleClick("research-export-result", { dataset: {} }), true);
  assert.equal(harness.downloads[2].name, "my-title.fit-result.json");
  harness.controller.state.killResult = null;

  harness.controller.state.selectedDataset = dataset;
  harness.controller.state.result = resultWithoutRunId;
  assert.equal(await harness.controller.handleClick("research-export-svg", { dataset: {} }), true);
  assert.equal(harness.downloads[3].name, "research.research-dashboard.svg");

  assert.equal(await harness.controller.handleClick("research-export-unknown", { dataset: {} }), false);
  harness.controller.state.selectedDataset = null;
  harness.controller.state.result = null;
  await assert.rejects(() => harness.controller.handleClick("research-export-dataset", { dataset: {} }), /noDataset/);
  await assert.rejects(() => harness.controller.handleClick("research-export-result", { dataset: {} }), /noResult/);
});

test("handleClick, handleChange, afterRender and dispose cover remaining branches", async () => {
  const harness = createHarness();
  await harness.controller.initialize();
  assert.equal(await harness.controller.handleClick("unknown-action", { dataset: {} }), false);
  assert.equal(await harness.controller.handleClick("research-section", { dataset: { section: "design" } }), true);
  assert.equal(harness.controller.state.activeSection, "design");
  assert.equal(await harness.controller.handleClick("save", { dataset: {} }), true);
  assert.equal(await harness.controller.handleClick("restore", { dataset: {} }), true);

  harness.controller.state.running = true;
  assert.equal(await harness.controller.handleClick("research-load-bundled", { dataset: {} }), true);
  assert.equal(harness.taskCalls.length, 0);
  harness.controller.state.running = false;

  assert.equal(await harness.controller.handleChange({ name: "research-seed", value: "42" }), true);
  assert.equal(harness.controller.state.seed, 42);
  assert.equal(await harness.controller.handleChange({ name: "research-preset", value: "standard" }), true);
  assert.equal(harness.controller.state.preset, "standard");
  assert.equal(await harness.controller.handleChange({ name: "research-csv-id", value: "id" }), true);
  assert.equal(await harness.controller.handleChange({ name: "research-csv-title", value: "title" }), true);
  assert.equal(await harness.controller.handleChange({ name: "research-csv-license", value: "license" }), true);
  assert.deepEqual(harness.controller.state.csvMetadata, { datasetId: "id", title: "title", license: "license" });
  assert.equal(await harness.controller.handleChange({ name: "research-package-file", files: [] }), true);
  assert.equal(await harness.controller.handleChange({ name: "research-validation-unit", value: "unit-x" }), true);
  assert.equal(harness.controller.state.selectedValidationUnit, "unit-x");
  assert.equal(await harness.controller.handleChange({ name: "unknown-input" }), false);

  const chartNode = { innerHTML: "" };
  harness.app.nodes.set("#research-chart-dashboard", chartNode);
  harness.controller.state.activeSection = "results";
  harness.controller.state.selectedDataset = createDatasetRecord();
  harness.controller.state.result = createResearchResult();
  harness.controller.state.selectedValidationUnit = "validation-unit";
  harness.controller.afterRender();
  assert.match(chartNode.innerHTML, /<figure/);

  harness.controller.state.activeSection = "data";
  const before = chartNode.innerHTML;
  harness.controller.afterRender();
  assert.equal(chartNode.innerHTML, before);

  harness.controller.dispose();
  assert.equal(harness.controller.state.running, false);
});
