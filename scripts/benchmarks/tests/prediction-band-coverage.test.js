/**
 * Tests for scripts/benchmarks/prediction-band-coverage.js.
 *
 * The numbers in data/derived/prediction-band-coverage.json are quoted in
 * docs/prediction-band-coverage.md, but the library it calls
 * (scripts/benchmarks/lib/prediction-coverage.js) already has its own unit
 * tests. What was never tested is the script around them: that it reads the
 * dataset it claims to read, that it derives the calibration counts from the
 * level instead of carrying stale constants, that it labels the two coverage
 * blocks as different questions, and that two runs with the same seed agree
 * byte for byte.
 *
 * The Monte Carlo budget here is deliberately tiny. These are contract tests,
 * not a re-run of the study; the published numbers come from
 * `npm run benchmark:coverage` at its default budget.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { requiredCalibrationUnits, requiredTrainingCurves } from "../lib/prediction-coverage.js";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/benchmarks/prediction-band-coverage.js");
const ARGS = ["--replicates", "20", "--calibration-replicates", "10", "--future-replicates", "10"];

const outputs = [];

async function runStudy(extraArgs = []) {
  const directory = await mkdtemp(resolve(tmpdir(), "ecolab-prediction-band-"));
  outputs.push(directory);
  const jsonPath = resolve(directory, "coverage.json");
  execFileSync(process.execPath, [scriptPath, ...ARGS, "--json-out", jsonPath, ...extraArgs], {
    cwd: rootPath,
    stdio: "pipe",
    maxBuffer: 8 * 1024 * 1024,
  });
  return { jsonPath, text: await readFile(jsonPath, "utf8") };
}

test.after(async () => {
  await Promise.all(outputs.map((directory) => rm(directory, { recursive: true, force: true })));
});

let cached;
async function study() {
  cached ??= runStudy().then(async ({ text }) => ({ text, artifact: JSON.parse(text) }));
  return cached;
}

test("the artifact identifies itself, its dataset and its implementation", async () => {
  const { artifact } = await study();
  const packageJson = JSON.parse(await readFile(resolve(rootPath, "package.json"), "utf8"));
  assert.equal(artifact.kind, "ecolab.prediction-band-coverage");
  assert.equal(artifact.schemaVersion, "2.0.0");
  assert.equal(artifact.applicationVersion, packageJson.version);
  assert.equal(artifact.analysisImplementationId, "ecolab-research-development-v2");
  assert.equal(artifact.dataset.id, "figshare-bw25113-growth-v1");
  assert.equal(artifact.dataset.version, "1.0.0");
  assert.equal(artifact.dataset.path, "data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json");
  assert.equal(artifact.preset, "small");
  assert.equal(artifact.rootSeed, 123456789);
  // The dataset hash must be the hash of the file the script just read.
  const datasetText = await readFile(resolve(rootPath, artifact.dataset.path), "utf8");
  assert.equal(artifact.dataset.normalizedJsonArtifactSha256, createHash("sha256").update(datasetText).digest("hex"));
});

test("the calibration counts are derived from the level, not carried as constants", async () => {
  const { artifact } = await study();
  for (const level of [0.8, 0.9, 0.95]) {
    const key = String(level);
    assert.equal(artifact.calibrationUnits.required[key], requiredCalibrationUnits(level), key);
    assert.equal(
      artifact.calibrationUnits.requiredTrainingCurvesAtFortyPercentCalibration[key],
      requiredTrainingCurves(level, 0.4),
      key,
    );
  }
  // The sweep re-derives the same grid at a second calibration count, so the
  // two blocks must agree wherever they overlap.
  for (const entry of artifact.calibrationStudy.calibrationCountSweep) {
    assert.equal(entry.oneBasedOrderStatistic, Math.ceil((entry.calibrationUnits + 1) * entry.level));
  }
});

test("the two coverage blocks are labelled as different questions", async () => {
  const { artifact } = await study();
  // The single most quotable error this artifact could invite is treating the
  // fixed-radius coverage as if it were the calibration-study coverage.
  assert.equal(artifact.coverageSemantics.fixedRadiusScenarios, "conditional_on_one_realised_radius");
  assert.equal(artifact.coverageSemantics.calibrationStudyScenarios, "marginal_over_calibration_and_future");
  for (const scenario of artifact.fixedRadiusScenarios) {
    assert.equal(scenario.intervalScope, "future_trajectories_only_given_one_realised_radius");
  }
});

test("every reported proportion is a proportion of a positive replicate count", async () => {
  const { artifact } = await study();
  const fixed = artifact.fixedRadiusScenarios;
  assert.ok(fixed.length >= 5);
  assert.equal(new Set(fixed.map(({ name }) => name)).size, fixed.length, "scenario names must be distinct");
  for (const scenario of fixed) {
    assert.ok(scenario.replicates > 0, scenario.name);
    assert.ok(scenario.covered >= 0 && scenario.covered <= scenario.replicates, scenario.name);
    assert.ok(scenario.coverage >= 0 && scenario.coverage <= 1, scenario.name);
    assert.ok(scenario.pointCoverage >= 0 && scenario.pointCoverage <= 1, scenario.name);
    const { lower, upper } = scenario.coverageInterval95;
    // The bound is computed in floating point and can sit one ulp below a
    // coverage of exactly 1, so the comparison carries a tolerance rather than
    // pretending the interval is exact arithmetic.
    const tolerance = 1e-9;
    assert.ok(lower <= scenario.coverage + tolerance && scenario.coverage <= upper + tolerance, scenario.name);
    assert.ok(Number.isFinite(scenario.meanMaximumAbsoluteResidual), scenario.name);
  }
  const marginal = artifact.calibrationStudy.scenarios;
  assert.ok(marginal.length >= 5);
  assert.equal(new Set(marginal.map(({ name }) => name)).size, marginal.length);
  for (const scenario of marginal) {
    assert.ok(scenario.calibrationUnits > 0, scenario.name);
    assert.ok(scenario.level > 0 && scenario.level < 1, scenario.name);
    assert.ok(Number.isFinite(scenario.achievedMarginalLevel), scenario.name);
  }
});

test("the band is the conformal maximum-absolute-trajectory residual, not a normal interval", async () => {
  const { artifact } = await study();
  assert.equal(artifact.band.method, "split_conformal_max_absolute_trajectory_residual");
  assert.equal(artifact.band.model, "training_mean");
  assert.equal(artifact.band.level, 0.8);
  assert.equal(artifact.band.calibrationUnitCount, 4);
  assert.ok(artifact.band.radius > 0);
  assert.ok(artifact.band.predictionTimeCount > 0);
  // The radius is an order statistic of the calibration residuals, so it is a
  // property of the data and not of the Monte Carlo budget. That makes it
  // directly comparable with the published artifact, which is what docs/
  // prediction-band-coverage.md quotes: a disagreement here means the committed
  // numbers and the committed dataset have drifted apart.
  const published = JSON.parse(await readFile(resolve(rootPath, "data/derived/prediction-band-coverage.json"), "utf8"));
  assert.deepEqual(artifact.band, published.band);
  assert.deepEqual(artifact.residualScales, published.residualScales);
  assert.deepEqual(artifact.calibrationUnits, published.calibrationUnits);
});

test("the same seed reproduces the artifact byte for byte", async () => {
  const { text } = await study();
  const again = await runStudy();
  assert.equal(text, again.text);
  assert.ok(text.length > 0);
});

test("bad budgets and unknown options are refused before any work is done", async () => {
  const rejections = [
    ["--replicates", "0"],
    ["--replicates", "2.5"],
    ["--calibration-replicates", "1"],
    ["--future-replicates", "0"],
    ["--not-an-option", "1"],
  ];
  const expected = [
    /--replicates must be a positive integer/u,
    /--replicates must be a positive integer/u,
    /--calibration-replicates must be an integer of at least two/u,
    /--future-replicates must be a positive integer/u,
    /Unknown option: --not-an-option/u,
  ];
  for (const [index, args] of rejections.entries()) {
    let failure = null;
    try {
      execFileSync(process.execPath, [scriptPath, ...args], { cwd: rootPath, stdio: "pipe" });
    } catch (error) {
      failure = error;
    }
    assert.ok(failure, `${args.join(" ")} must be refused`);
    assert.match(String(failure.stderr), expected[index], args.join(" "));
  }
});
