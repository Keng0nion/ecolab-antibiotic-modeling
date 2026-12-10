/**
 * Tests for scripts/benchmarks/parameter-precision.js.
 *
 * This script produced data/derived/parameter-precision.json, whose design
 * effects and effective sample sizes are quoted wherever the project argues
 * that 48 curves are not 48 independent observations. Nothing loaded the script
 * before, so the artifact could have drifted from the code that claims to have
 * produced it and only a hand re-run would have noticed.
 *
 * The budget is fixed inside the script (three scan points per axis, four
 * Monte Carlo draws), so a run is reproducible and the artifact is compared
 * byte for byte. That is the point of the test: the committed JSON must be
 * exactly what this commit's code produces.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/benchmarks/parameter-precision.js");
const artifactPath = resolve(rootPath, "data/derived/parameter-precision.json");

let cached;
async function run() {
  cached ??= (async () => {
    const directory = await mkdtemp(resolve(tmpdir(), "ecolab-parameter-precision-"));
    try {
      const jsonPath = resolve(directory, "parameter-precision.json");
      execFileSync(process.execPath, [scriptPath, "--json-out", jsonPath], {
        cwd: rootPath,
        stdio: "pipe",
        maxBuffer: 8 * 1024 * 1024,
      });
      const text = await readFile(jsonPath, "utf8");
      return { text, artifact: JSON.parse(text) };
    } finally {
      await rm(directory, { recursive: true, force: true });
    }
  })();
  return cached;
}

test("the artifact is the parameter-precision probe for the bundled dataset", async () => {
  const { artifact } = await run();
  const packageJson = JSON.parse(await readFile(resolve(rootPath, "package.json"), "utf8"));
  assert.equal(artifact.kind, "ecolab.parameter-precision");
  assert.equal(artifact.schemaVersion, "1.0.0");
  assert.equal(artifact.generatedFrom.applicationVersion, packageJson.version);
  assert.equal(artifact.generatedFrom.seed, 1582041777);
  assert.equal(artifact.generatedFrom.createdAt, "2026-11-26T00:00:00.000Z");
  assert.equal(artifact.dataset.path, "data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json");
  assert.ok(artifact.dataset.trainingCurves > 0);
  assert.ok(artifact.dataset.timePoints > 0);
});

test("the residual structure is internally consistent", async () => {
  const { artifact } = await run();
  const { residualStructure, fittedResidualDependence, dataset } = artifact;
  assert.ok(residualStructure.lagOneAutocorrelation >= 0 && residualStructure.lagOneAutocorrelation <= 1);
  assert.ok(residualStructure.betweenCurveSd >= 0);
  assert.ok(residualStructure.withinCurveSd > 0);
  assert.ok(residualStructure.betweenCurveIcc >= 0 && residualStructure.betweenCurveIcc <= 1);
  // A design effect below one would mean clustering shrinks variance, which no
  // positive intraclass correlation can do.
  assert.ok(residualStructure.designEffect >= 1);
  assert.ok(residualStructure.effectiveSampleSize <= dataset.trainingCurves * dataset.timePoints);
  assert.ok(residualStructure.effectiveSampleSize > 0);
  assert.equal(fittedResidualDependence.curveCount, dataset.trainingCurves);
  assert.ok(fittedResidualDependence.phi > 0 && fittedResidualDependence.phi < 1);
  assert.ok(fittedResidualDependence.designEffect >= 1);
  assert.ok(fittedResidualDependence.effectiveSampleSize <= fittedResidualDependence.curveCount * fittedResidualDependence.observationsPerCurve);
  assert.ok(fittedResidualDependence.lagOneDesignEffect >= 1);
});

test("the interpretation strings are present and non-empty", async () => {
  const { artifact } = await run();
  assert.ok(Array.isArray(artifact.interpretation));
  assert.ok(artifact.interpretation.length >= 3);
  for (const line of artifact.interpretation) {
    assert.equal(typeof line, "string");
    assert.ok(line.trim().length > 20, line);
  }
});

test("the committed artifact is exactly what this code produces", async () => {
  const { text } = await run();
  const committed = await readFile(artifactPath, "utf8");
  assert.equal(text, committed, "re-run `node scripts/benchmarks/parameter-precision.js` and commit the result, or revert the change that moved it");
});

test("an unknown option is refused", async () => {
  let failure = null;
  try {
    execFileSync(process.execPath, [scriptPath, "--unknown", "1"], { cwd: rootPath, stdio: "pipe" });
  } catch (error) {
    failure = error;
  }
  assert.ok(failure, "an unknown option must be refused");
  assert.match(String(failure.stderr), /Unknown option: --unknown/u);
});
