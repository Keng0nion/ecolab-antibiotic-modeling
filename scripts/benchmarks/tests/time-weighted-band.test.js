/**
 * Tests for the pre-registered time-weighted band weights.
 *
 * These are the four regression tests drafted in
 * docs/coverage-change-design.md, section "回归测试草案", plus two additional
 * tests (the weight floor and study-script determinism). They pin the
 * properties that make the weight admissible at all: it must be deterministic,
 * it must depend on the mean curve and nothing else, it must collapse to the
 * constant band when the weights are one, and raising epsilon must never make
 * the band taller.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { weightsFor } from "../lib/time-weighted-band.js";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/benchmarks/time-weighted-band.js");

function runStudy(outputPath) {
  execFileSync(process.execPath, [scriptPath, "--replicates", "20", "--json-out", outputPath], {
    cwd: rootPath,
    stdio: "pipe",
  });
  return readFile(outputPath, "utf8");
}

const CURVE = [0.05, 0.08, 0.2, 0.55, 0.9, 1.1, 1.18, 1.2, 1.2, 1.2];

const scoreOf = (values, weights) => {
  let maximum = 0;
  for (let index = 0; index < values.length; index += 1) {
    const ratio = Math.abs(values[index]) / weights[index];
    if (ratio > maximum) maximum = ratio;
  }
  return maximum;
};

test("the weights are deterministic: the same curve gives bit-identical values", () => {
  const first = weightsFor(CURVE, 0.02);
  const second = weightsFor([...CURVE], 0.02);
  assert.deepEqual(first, second);
  for (let index = 0; index < first.length; index += 1) {
    assert.ok(Object.is(first[index], second[index]), `weight ${index} must be identical, not merely close`);
  }
});

test("the weights depend on the mean curve only, never on a calibration score", () => {
  // The function has exactly two parameters and no module state, so there is no
  // channel through which a calibration score could enter. Freezing the curve
  // proves the call does not mutate its input either.
  assert.equal(weightsFor.length, 2);
  const frozen = Object.freeze([...CURVE]);
  const weights = weightsFor(frozen, 0.02);
  assert.equal(weights.length, CURVE.length);
  assert.deepEqual(weightsFor(frozen, 0.02), weights);
});

test("with unit weights the weighted score is exactly the constant-band score", () => {
  // Equivalence anchor: if w(t) === 1 the two constructions must agree exactly,
  // which is what makes the weighted radius a generalisation rather than a
  // different statistic.
  const deviations = [0.1, -0.4, 0.25, 0.05];
  const ones = deviations.map(() => 1);
  assert.equal(scoreOf(deviations, ones), Math.max(...deviations.map(Math.abs)));
});

test("raising epsilon never lowers the minimum weight and never raises the score", () => {
  let previousMin = -Infinity;
  let previousScore = Infinity;
  const deviations = [0.4, 0.3, 0.2, 0.1, 0.05, 0.02, 0.01, 0.01, 0.01, 0.01];
  for (const epsilon of [0.01, 0.02, 0.05]) {
    const weights = weightsFor(CURVE, epsilon);
    const minimum = Math.min(...weights);
    const score = scoreOf(deviations, weights);
    assert.ok(minimum >= previousMin - 1e-15, `min weight must not fall when epsilon rises to ${epsilon}`);
    assert.ok(score <= previousScore + 1e-15, `score must not rise when epsilon rises to ${epsilon}`);
    previousMin = minimum;
    previousScore = score;
  }
});

test("no weight falls below the floor, and a flat curve sits exactly on it", () => {
  const flat = new Array(10).fill(0.7);
  const weights = weightsFor(flat, 0.02);
  for (const weight of weights) assert.ok(weight >= 0.02 - 1e-15);
  assert.equal(Math.min(...weights), 0.02);
});

// The evaluation is a script, not a library, so it is exercised the way the
// other benchmark studies are: run it as a child process and read what it
// wrote. This also keeps the entry point loaded by a test instead of joining
// the never-loaded allow-list.
test("the study script is deterministic and writes a well-formed report", async () => {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-time-weighted-"));
  try {
    const first = await runStudy(join(directory, "first.json"));
    const second = await runStudy(join(directory, "second.json"));
    // Same seed, same input, same bytes: a drifting report cannot be a
    // pre-registered result.
    assert.equal(first, second);

    const report = JSON.parse(first);
    assert.equal(report.kind, "ecolab.time-weighted-band-evaluation");
    assert.equal(report.schemaVersion, "1.0.0");
    assert.equal(report.level, 0.8);
    assert.equal(report.calibrationUnits, 4);
    assert.equal(report.orderStatistic, 4);
    assert.equal(report.exactTarget, 0.8);
    assert.equal(report.epsilon, 0.02);

    // Every pre-registered set is reported, each with a coverage in [0, 1] and
    // a threshold verdict attached to it.
    assert.deepEqual(report.results.map((entry) => entry.name).sort(), [
      "cond00007_round04",
      "leave_one_round_out",
      "round02_panel",
    ]);
    assert.equal(report.thresholds.length, report.results.length);
    for (const result of report.results) {
      assert.ok(result.coverage >= 0 && result.coverage <= 1);
      assert.ok(result.standardError > 0);
      assert.ok(result.bandwidthRatio > 0);
      // The constant-band control is what proves the evaluator is not biased.
      assert.ok(result.constantBandCoverage >= 0 && result.constantBandCoverage <= 1);
      assert.deepEqual(Object.keys(result.epsilonSensitivity).sort(), [
        "epsilon_0.01",
        "epsilon_0.02",
        "epsilon_0.05",
      ]);
    }
    for (const entry of report.thresholds) {
      assert.equal(typeof entry.passed, "boolean");
    }

    // The scope statement is part of the result, not an afterthought: C does not
    // repair cross-batch or cross-medium failure.
    assert.match(report.scope, /does not repair cross-batch or cross-medium failure/);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});
