import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/benchmarks/external-model-test.js");

const LOADER_SOURCE = `export async function load(url, context, nextLoad) {
  if (url.endsWith("/src/analysis/growth-comparison.js")) {
    return {
      format: "module",
      shortCircuit: true,
      source: "export async function runGrowthModelComparison() { return JSON.parse(process.env.R31_EXT_RESULT); }",
    };
  }
  return nextLoad(url, context);
}
`;

function run(args, extra = [], env = {}) {
  return spawnSync(process.execPath, [...extra, scriptPath, ...args], {
    cwd: rootPath,
    encoding: "utf8",
    timeout: 180_000,
    env: { ...process.env, ...env },
  });
}

test("r31 external-model-test: full run reports five external folds and twelve same-laboratory conditions", async (t) => {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-r31-external-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const output = join(directory, "external.json");
  const result = run(["--json-out", output]);
  assert.equal(result.status, 0, result.stderr);
  const report = JSON.parse(await readFile(output, "utf8"));
  const packageJson = JSON.parse(await readFile(resolve(rootPath, "package.json"), "utf8"));
  assert.equal(report.kind, "ecolab.external-model-test");
  assert.equal(report.schemaVersion, "1.0.0");
  assert.equal(report.generatedFrom.applicationVersion, packageJson.version);
  assert.equal(report.generatedFrom.preset, "small");
  assert.equal(report.generatedFrom.seed, 3817);
  assert.equal(report.externalLaboratory.folds.length, 5);
  for (const fold of report.externalLaboratory.folds) {
    assert.equal(fold.band.available, false);
    assert.equal(fold.bandCoverage, null);
    assert.ok(fold.selectedModel === null || typeof fold.selectedModel === "string");
  }
  assert.equal(report.sameLaboratoryNewConditions.conditions.length, 12);
  const coverage = report.sameLaboratoryNewConditions.bandCoverage;
  assert.equal(coverage.conditionsWithBand, 12);
  assert.ok(coverage.curves > 0);
  assert.ok(coverage.covered >= 0 && coverage.covered <= coverage.curves);
  assert.ok(coverage.coverage >= 0 && coverage.coverage <= 1);
  assert.equal(coverage.perCondition.length, 12);
  for (const entry of coverage.perCondition) {
    assert.ok(entry.curves > 0);
    assert.ok(entry.covered >= 0 && entry.covered <= entry.curves);
    assert.ok(Number.isFinite(entry.radius));
  }
});

test("r31 external-model-test: minimal and partial workflow results cover fallbacks and partial prediction maps", async (t) => {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-r31-external-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const loader = join(directory, "loader.mjs");
  await writeFile(loader, LOADER_SOURCE);
  const minimal = {};
  const warningOnly = { warnings: [{}] };
  const partial = {
    trajectoryPrediction: {
      bands: {
        "0.8": {
          status: "available",
          radius: 0.1,
          predictions: [{ timeHours: 0, predicted: 0.1 }, { timeHours: 0.5, predicted: 0.2 }],
        },
      },
      calibration: { calibrationUnitCount: 2 },
    },
    warnings: [{ code: "STUB" }],
    selection: { selectedModel: "stub-model", selectedScore: 1 },
    development: {
      selected: { metrics: { macroRmse: 1 } },
      baseline: { metrics: { macroRmse: 2 } },
      deltaMacroRmseVsBaseline: -1,
    },
    crossValidation: { candidates: { stub: { score: 1 } } },
    trainingFits: { stub: { converged: true, finite: true, status: "ok" } },
  };
  const cases = [
    ["minimal", minimal],
    ["warning-only", warningOnly],
    ["partial", partial],
  ];
  for (const [name, result] of cases) {
    const output = join(directory, `${name}.json`);
    const runResult = run(["--json-out", output], ["--experimental-loader", loader], {
      R31_EXT_RESULT: JSON.stringify(result),
    });
    assert.equal(runResult.status, 0, runResult.stderr);
    const report = JSON.parse(await readFile(output, "utf8"));
    if (name === "minimal") {
      assert.equal(report.externalLaboratory.folds[0].band.available, false);
      assert.equal(report.externalLaboratory.folds[0].band.status, "missing");
      assert.equal(report.externalLaboratory.folds[0].selectedModel, null);
      assert.equal(report.externalLaboratory.folds[0].selectedScore, null);
      assert.deepEqual(report.externalLaboratory.folds[0].crossValidation, {});
      assert.deepEqual(report.externalLaboratory.folds[0].trainingFits, {});
      assert.deepEqual(report.externalLaboratory.folds[0].warningCodes, []);
      assert.equal(report.sameLaboratoryNewConditions.bandCoverage.coverage, null);
      assert.equal(report.sameLaboratoryNewConditions.bandCoverage.curves, 0);
      assert.equal(report.sameLaboratoryNewConditions.bandCoverage.covered, 0);
      assert.equal(report.sameLaboratoryNewConditions.bandCoverage.perCondition[0].radius, null);
      assert.equal(report.sameLaboratoryNewConditions.bandCoverage.perCondition[0].curves, 0);
      assert.equal(report.sameLaboratoryNewConditions.bandCoverage.perCondition[0].covered, 0);
    } else if (name === "warning-only") {
      assert.deepEqual(report.externalLaboratory.folds[0].warningCodes, ["[object Object]"]);
    } else {
      assert.equal(report.externalLaboratory.folds[0].band.available, true);
      assert.equal(report.externalLaboratory.folds[0].band.radius, 0.1);
      assert.equal(report.externalLaboratory.folds[0].band.calibrationUnitCount, 2);
      assert.equal(report.externalLaboratory.folds[0].selectedModel, "stub-model");
      assert.equal(report.externalLaboratory.folds[0].selectedScore, 1);
      assert.equal(report.externalLaboratory.folds[0].development.selectedMacroRmse, 1);
      assert.equal(report.externalLaboratory.folds[0].development.baselineMacroRmse, 2);
      assert.equal(report.externalLaboratory.folds[0].development.deltaMacroRmseVsBaseline, -1);
      assert.deepEqual(report.externalLaboratory.folds[0].crossValidation, { stub: 1 });
      assert.deepEqual(report.externalLaboratory.folds[0].trainingFits, { stub: { converged: true, finite: true, status: "ok" } });
      assert.deepEqual(report.externalLaboratory.folds[0].warningCodes, ["STUB"]);
      assert.ok(report.externalLaboratory.folds[0].bandCoverage.curves > 0);
      assert.ok(report.sameLaboratoryNewConditions.bandCoverage.curves > 0);
      assert.equal(report.sameLaboratoryNewConditions.bandCoverage.conditionsWithBand, 12);
      assert.equal(report.sameLaboratoryNewConditions.bandCoverage.perCondition[0].radius, 0.1);
    }
  }
});
