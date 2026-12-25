import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/benchmarks/parameter-precision.js");

const LOADER_SOURCE = `export async function load(url, context, nextLoad) {
  if (url.endsWith("/src/analysis/research-workflow.js")) {
    return {
      format: "module",
      shortCircuit: true,
      source: "export async function runEcolabStage4ResearchWorkflow() { return JSON.parse(process.env.R31_PRECISION_RESULT); }",
    };
  }
  return nextLoad(url, context);
}
`;

function run(result, directory, name) {
  const output = join(directory, `${name}.json`);
  const runResult = spawnSync(process.execPath, [
    "--experimental-loader", join(directory, "loader.mjs"),
    scriptPath, "--json-out", output,
  ], {
    cwd: rootPath,
    encoding: "utf8",
    timeout: 120_000,
    env: { ...process.env, R31_PRECISION_RESULT: JSON.stringify(result) },
  });
  assert.equal(runResult.status, 0, runResult.stderr);
  return readFile(output, "utf8");
}

test("r31 parameter-precision: minimal and detailed workflow results cover nullish fallbacks and interval summaries", async (t) => {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-r31-precision-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  await writeFile(join(directory, "loader.mjs"), LOADER_SOURCE);
  const minimal = {
    training: {
      status: "stub",
      converged: true,
      fitDiagnostics: {
        identifiability: { rank: 1, conditionNumber: 1 },
        profileLikelihood: { status: "stub", reason: "stub", pointCount: 0 },
      },
    },
  };
  const detailed = {
    training: {
      status: "stub",
      converged: true,
      fittedBiologicalParameters: { b: 2 },
      fitDiagnostics: {
        identifiability: { rank: 1, conditionNumber: 1 },
        profileLikelihood: {
          status: "stub",
          reason: "stub",
          pointCount: 0,
          parameters: {
            a: {},
            b: { status: "ok", profileCompatibleRange95: { lower: 1, upper: 2 } },
          },
        },
      },
    },
  };
  const first = JSON.parse(await run(minimal, directory, "minimal"));
  const second = JSON.parse(await run(detailed, directory, "detailed"));
  assert.equal(first.kind, "ecolab.parameter-precision");
  assert.equal(first.schemaVersion, "1.0.0");
  assert.equal(first.budgets.length, 3);
  assert.equal(first.profileResolution.length, 5);
  assert.equal(first.fittedResidualDependence, null);
  for (const entry of [...first.budgets, ...first.profileResolution]) {
    assert.equal(entry.evaluationCount, null);
    assert.equal(entry.terminationReason, null);
    assert.equal(entry.estimates.psiMaxLog10PerHour, null);
    assert.equal(entry.estimates.initialLog10PopulationDensity, null);
    assert.equal(entry.localGeometry.parameterCount, null);
    assert.equal(entry.localGeometry.correlation, null);
    assert.equal(entry.profileRefitEvaluationCount, null);
    assert.deepEqual(entry.rootRefinement, { enabled: false });
    assert.equal(entry.ar1ProfileStatus, null);
    assert.equal(entry.ar1Intervals95, null);
    assert.equal(entry.residualDependence, null);
    assert.deepEqual(entry.profileIntervals95, {});
  }
  assert.equal(second.profileResolution[0].profileIntervals95.b.relativeHalfWidth, 0.25);
  assert.equal(second.profileResolution[0].profileIntervals95.b.lower, 1);
  assert.equal(second.profileResolution[0].profileIntervals95.b.upper, 2);
  assert.equal(second.profileResolution[0].profileIntervals95.b.status, "ok");
  assert.equal(second.profileResolution[0].profileIntervals95.a.relativeHalfWidth, null);
  assert.equal(second.profileResolution[0].profileIntervals95.a.status, null);
  assert.equal(second.profileResolution[0].profileIntervals95.a.lower, null);
  assert.equal(second.profileResolution[0].profileIntervals95.a.upper, null);
});
