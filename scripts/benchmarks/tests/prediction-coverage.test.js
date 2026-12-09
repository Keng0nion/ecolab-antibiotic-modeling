import test from "node:test";
import assert from "node:assert/strict";
import { createRandom } from "../../../src/analysis/random.js";
import {
  ar1Residuals,
  betaReference,
  conformalOrderStatistic,
  gaussian,
  requiredCalibrationUnits,
  requiredTrainingCurves,
  sampleStandardDeviation,
  simulateCalibrationStudy,
  simulateCoverage,
  sortedQuantile,
  wilsonInterval,
} from "../lib/prediction-coverage.js";

test("Wilson interval uses the 95% normal quantile, not an arbitrary z", () => {
  // Exact closed-form values for 8 successes out of 10 with z = 1.959963984540054.
  // This pins the constant used by every reported interval in the coverage studies.
  const interval = wilsonInterval(8, 10);
  assert.ok(Math.abs(interval.lower - 0.49016247153664183) < 1e-12, `lower ${interval.lower}`);
  assert.ok(Math.abs(interval.upper - 0.9433178485456247) < 1e-12, `upper ${interval.upper}`);
  const narrower = wilsonInterval(8, 10, 1);
  assert.ok(narrower.lower > interval.lower);
  assert.ok(narrower.upper < interval.upper);
});

test("conformal order-statistic resolution requires 4, 9 and 19 calibration units", () => {
  assert.equal(requiredCalibrationUnits(0.8), 4);
  assert.equal(requiredCalibrationUnits(0.9), 9);
  assert.equal(requiredCalibrationUnits(0.95), 19);
  assert.equal(requiredCalibrationUnits(0.5), 1);
  assert.throws(() => requiredCalibrationUnits(0), RangeError);
  assert.throws(() => requiredCalibrationUnits(1), RangeError);
});

test("training curves needed at a 40% calibration split are 8, 21 and 46", () => {
  // max(1, ceil(n * 0.4)) >= required: 8 -> 4, 21 -> 9, 46 -> 19. Not required / 0.4.
  assert.equal(requiredTrainingCurves(0.8, 0.4), 8);
  assert.equal(requiredTrainingCurves(0.9, 0.4), 21);
  assert.equal(requiredTrainingCurves(0.95, 0.4), 46);
  assert.equal(Math.max(1, Math.ceil(8 * 0.4)), requiredCalibrationUnits(0.8));
  assert.equal(Math.max(1, Math.ceil(21 * 0.4)), requiredCalibrationUnits(0.9));
  assert.equal(Math.max(1, Math.ceil(46 * 0.4)), requiredCalibrationUnits(0.95));
  assert.throws(() => requiredTrainingCurves(0.8, 0), RangeError);
  assert.throws(() => requiredTrainingCurves(0.8, 1), RangeError);
});

test("conformal order statistic is the ceiling of (n + 1) times the level", () => {
  assert.equal(conformalOrderStatistic(0.8, 4), 4);
  assert.equal(conformalOrderStatistic(0.9, 9), 9);
  assert.equal(conformalOrderStatistic(0.95, 19), 19);
  assert.equal(conformalOrderStatistic(0.8, 19), 16);
  assert.equal(conformalOrderStatistic(0.5, 3), 2);
  assert.throws(() => conformalOrderStatistic(0.9, 4), RangeError);
  assert.throws(() => conformalOrderStatistic(0.8, 0), RangeError);
});

test("Beta reference matches the closed form for Beta(k, 1)", () => {
  const four = betaReference(4, 1);
  assert.equal(four.mean, 0.8);
  assert.ok(Math.abs(four.standardDeviation - Math.sqrt(4 / (25 * 6))) < 1e-15);
  assert.ok(Math.abs(four.standardDeviation - 0.1632993161855452) < 1e-12);
  const nineteen = betaReference(19, 1);
  assert.equal(nineteen.mean, 0.95);
  assert.ok(Math.abs(nineteen.standardDeviation - Math.sqrt(19 / (400 * 21))) < 1e-15);
  // q = 16 out of n = 19 resolves level 0.8, and its reference is Beta(16, 4), not Beta(19, 1).
  assert.equal(conformalOrderStatistic(0.8, 19), 16);
  assert.equal(betaReference(16, 4).mean, 0.8);
  assert.throws(() => betaReference(0, 1), RangeError);
  assert.throws(() => betaReference(1, -1), RangeError);
});

test("Wilson interval brackets the point estimate and stays inside [0, 1]", () => {
  const interval = wilsonInterval(8, 10);
  assert.ok(interval.lower < 0.8 && interval.upper > 0.8);
  assert.ok(interval.lower >= 0 && interval.upper <= 1);
  assert.deepEqual(wilsonInterval(0, 10).lower, 0);
  assert.ok(wilsonInterval(10, 10).upper > 0.999);
  assert.throws(() => wilsonInterval(11, 10), RangeError);
  assert.throws(() => wilsonInterval(1, 0), RangeError);
});

test("sortedQuantile uses nearest rank and rejects empty input", () => {
  const sorted = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10];
  assert.equal(sortedQuantile(sorted, 0), 1);
  assert.equal(sortedQuantile(sorted, 0.05), 1);
  assert.equal(sortedQuantile(sorted, 0.5), 6);
  assert.equal(sortedQuantile(sorted, 1), 10);
  assert.throws(() => sortedQuantile([], 0.5), RangeError);
  assert.throws(() => sortedQuantile(sorted, 1.1), RangeError);
});

test("gaussian draws are deterministic per seed and finite", () => {
  const first = createRandom(42);
  const second = createRandom(42);
  const left = Array.from({ length: 50 }, () => gaussian(first));
  const right = Array.from({ length: 50 }, () => gaussian(second));
  assert.deepEqual(left, right);
  assert.ok(left.every(Number.isFinite));
});

test("AR(1) residuals preserve length, marginal scale and lag-one correlation", () => {
  const rng = createRandom(7);
  const residuals = ar1Residuals(rng, 20_000, 0.01, 0.8);
  assert.equal(residuals.length, 20_000);
  const mean = residuals.reduce((sum, value) => sum + value, 0) / residuals.length;
  const variance = residuals.reduce((sum, value) => sum + (value - mean) ** 2, 0) / (residuals.length - 1);
  assert.ok(Math.abs(mean) < 0.0005);
  assert.ok(Math.abs(Math.sqrt(variance) - 0.01) < 0.0008);
  let covariance = 0;
  for (let index = 1; index < residuals.length; index += 1) covariance += residuals[index] * residuals[index - 1];
  covariance /= residuals.length - 1;
  assert.ok(Math.abs(covariance / variance - 0.8) < 0.05);
  assert.throws(() => ar1Residuals(rng, 10, 0, 0.5), RangeError);
  assert.throws(() => ar1Residuals(rng, 10, 1, 1), RangeError);
});

test("simulateCoverage is deterministic and respects degenerate radii", () => {
  const base = { count: 12, sigma: 0.01, replicates: 500, seed: 11 };
  const first = simulateCoverage({ ...base, radius: 0.02 });
  const second = simulateCoverage({ ...base, radius: 0.02 });
  assert.deepEqual(first, second);
  assert.equal(simulateCoverage({ ...base, radius: 0 }).covered, 0);
  const generous = simulateCoverage({ ...base, sigma: 1e-9, radius: 0.02 });
  assert.equal(generous.covered, generous.replicates);
  assert.equal(generous.pointCoverage, 1);
});

test("AR(1) smoothing lowers the mean maximum residual and does not reduce simultaneous coverage", () => {
  // Positive within-trajectory correlation reduces the effective number of independent
  // time points, so the maximum absolute residual is smaller than the IID case at the
  // same marginal scale. Simultaneous coverage therefore stays at or above the IID value.
  const common = { count: 44, sigma: 0.00483, radius: 0.013, replicates: 4_000 };
  const iid = simulateCoverage({ ...common, seed: 21 });
  const ar1 = simulateCoverage({ ...common, seed: 21, phi: 0.8 });
  assert.ok(ar1.meanMaximumAbsoluteResidual < iid.meanMaximumAbsoluteResidual);
  assert.ok(ar1.coverage >= iid.coverage - 0.02, `AR(1) ${ar1.coverage} vs IID ${iid.coverage}`);
});

test("larger between-curve offsets lower coverage and raise the mean maximum residual", () => {
  const common = { count: 44, sigma: 0.00265, radius: 0.013, replicates: 4_000, seed: 33 };
  const small = simulateCoverage({ ...common, offsetSigma: 0.0023 });
  const large = simulateCoverage({ ...common, offsetSigma: 0.009 });
  assert.ok(large.coverage < small.coverage, `large ${large.coverage} should be below small ${small.coverage}`);
  assert.ok(large.meanMaximumAbsoluteResidual > small.meanMaximumAbsoluteResidual);
  assert.ok(small.coverage > 0.9);
});

test("sample standard deviation uses n − 1 and rejects degenerate input", () => {
  assert.equal(sampleStandardDeviation([2, 4, 4, 4, 5, 5, 7, 9]), Math.sqrt(32 / 7));
  assert.equal(sampleStandardDeviation([1]), null);
  assert.equal(sampleStandardDeviation([1, Number.NaN]), null);
});

test("a fixed radius reports conditional coverage only, and says so", () => {
  const result = simulateCoverage({ count: 20, sigma: 0.01, radius: 0.02, replicates: 200, seed: 5 });
  assert.equal(result.intervalScope, "future_trajectories_only_given_one_realised_radius");
  assert.ok(result.coverageInterval95.lower <= result.coverage);
  assert.ok(result.coverageInterval95.upper >= result.coverage);
});

test("marginal coverage reaches the nominal level at 80%, 90% and 95%", () => {
  // The split-conformal guarantee is q / (n + 1); the acceptance criterion for the study is
  // that the marginal interval contains the nominal level rather than that it exceeds it.
  const cases = [
    { level: 0.8, calibrationUnits: 4 },
    { level: 0.9, calibrationUnits: 9 },
    { level: 0.95, calibrationUnits: 19 },
  ];
  for (const { level, calibrationUnits } of cases) {
    const result = simulateCalibrationStudy({
      count: 44, sigma: 0.004831, level, calibrationUnits,
      replicates: 600, futureReplicates: 50, seed: 7_000 + calibrationUnits,
    });
    assert.equal(result.achievedMarginalLevel, level);
    assert.ok(
      result.marginal.interval95.lower <= level && result.marginal.interval95.upper >= level,
      `level ${level}: marginal ${result.marginal.coverage} interval ${JSON.stringify(result.marginal.interval95)} excludes nominal`,
    );
    assert.ok(Math.abs(result.marginal.coverage - level) < 0.03, `level ${level}: marginal ${result.marginal.coverage}`);
  }
});

test("conditional coverage matches the Beta(q, n + 1 - q) reference", () => {
  // Under iid continuous scores the conditional coverage is exactly Beta(q, n + 1 - q), so its
  // mean and standard deviation are closed-form oracles rather than a preferred result.
  for (const { level, calibrationUnits } of [{ level: 0.8, calibrationUnits: 4 }, { level: 0.95, calibrationUnits: 19 }]) {
    const result = simulateCalibrationStudy({
      count: 44, sigma: 0.004831, level, calibrationUnits,
      replicates: 800, futureReplicates: 50, seed: 8_000 + calibrationUnits,
    });
    assert.equal(result.betaReference.mean, level);
    assert.ok(Math.abs(result.conditional.mean - result.betaReference.mean) < 0.02);
    assert.ok(
      Math.abs(result.conditional.standardDeviation - result.betaReference.standardDeviation) < 0.02,
      `level ${level}: conditional sd ${result.conditional.standardDeviation} vs Beta ${result.betaReference.standardDeviation}`,
    );
  }
});

test("exact level grid and Monte-Carlo relative standard error are reported", () => {
  const cases = [
    { level: 0.8, calibrationUnits: 4, expected: 4 / 5 },
    { level: 0.9, calibrationUnits: 20, expected: 19 / 21 },
    { level: 0.95, calibrationUnits: 20, expected: 20 / 21 },
  ];
  for (const { level, calibrationUnits, expected } of cases) {
    const result = simulateCalibrationStudy({
      count: 44, sigma: 0.004831, level, calibrationUnits,
      replicates: 20, futureReplicates: 200, seed: 9_000 + calibrationUnits,
    });
    assert.equal(result.achievedMarginalLevel, expected);
    assert.equal(result.oneBasedOrderStatistic / (calibrationUnits + 1), expected);
    const grid = result.levelGridExamples.find((entry) => entry.calibrationUnits === calibrationUnits && entry.level === level);
    assert.equal(grid.exactTarget, expected);
    assert.equal(grid.orderStatistic, result.oneBasedOrderStatistic);
    assert.ok(result.marginal.monteCarloStandardError >= 0);
    assert.ok(result.marginal.monteCarloRelativeStandardError > 0);
    assert.ok(result.conditional.monteCarloStandardError >= 0);
    assert.ok(result.conditional.monteCarloRelativeStandardError > 0);
    // The MC error must shrink as the future sample grows, while the Beta spread across
    // calibration draws does not depend on it.
    const more = simulateCalibrationStudy({
      count: 44, sigma: 0.004831, level, calibrationUnits,
      replicates: 20, futureReplicates: 800, seed: 9_000 + calibrationUnits,
    });
    assert.ok(more.conditional.monteCarloStandardError < result.conditional.monteCarloStandardError);
  }
});

test("the pooled-pair interval is narrower than the cluster-robust interval", () => {
  // Regression guard for the reporting defect this study exists to fix: treating every
  // (calibration, future) pair as independent ignores that pairs share a calibration draw.
  const result = simulateCalibrationStudy({
    count: 44, sigma: 0.004831, level: 0.8, calibrationUnits: 4,
    replicates: 600, futureReplicates: 100, seed: 9_001,
  });
  assert.ok(result.marginal.standardErrorRatio > 1, `ratio ${result.marginal.standardErrorRatio}`);
  assert.ok(result.marginal.standardError > 0);
  assert.ok(result.marginal.futureOnlyStandardError > 0);
  assert.ok(result.marginal.interval95.upper - result.marginal.interval95.lower
    > result.marginal.futureOnlyInterval95.upper - result.marginal.futureOnlyInterval95.lower);
  // Widening the future sample cannot shrink the true standard error, but it does shrink the naive one.
  const wider = simulateCalibrationStudy({
    count: 44, sigma: 0.004831, level: 0.8, calibrationUnits: 4,
    replicates: 600, futureReplicates: 400, seed: 9_001,
  });
  assert.ok(wider.marginal.standardErrorRatio > result.marginal.standardErrorRatio);
});

test("breaking exchangeability lowers marginal coverage monotonically", () => {
  const common = {
    count: 44, sigma: 0.004831, level: 0.8, calibrationUnits: 4,
    replicates: 400, futureReplicates: 100, offsetSigma: 0.0023,
  };
  const exchangeable = simulateCalibrationStudy({ ...common, seed: 10_001 });
  const doubled = simulateCalibrationStudy({ ...common, seed: 10_001, futureScale: { offset: 2 } });
  const quadrupled = simulateCalibrationStudy({ ...common, seed: 10_001, futureScale: { offset: 4 } });
  assert.ok(exchangeable.marginal.coverage > doubled.marginal.coverage);
  assert.ok(doubled.marginal.coverage > quadrupled.marginal.coverage);
  assert.ok(exchangeable.marginal.coverage > 0.75);
});

test("a mean curve drives shape scenarios and widens the calibrated radius", () => {
  const times = Array.from({ length: 44 }, (_, index) => (index + 1) / 2);
  // A monotone sigmoid over the observed window, standing in for the fitted mean curve.
  const meanCurve = times.map((timeHours) => ({
    timeHours,
    predicted: 0.08 + 0.7 / (1 + Math.exp(-(timeHours - 8) / 2)),
  }));
  const common = {
    count: 44, sigma: 0.004831, level: 0.8, calibrationUnits: 4,
    replicates: 400, futureReplicates: 100, seed: 11_001, meanCurve,
  };
  const flat = simulateCalibrationStudy({ ...common, slopeSd: 0, timeShiftSd: 0 });
  const sloped = simulateCalibrationStudy({ ...common, slopeSd: 0.12 });
  const shifted = simulateCalibrationStudy({ ...common, timeShiftSd: 0.46 });
  assert.ok(sloped.radius.mean > flat.radius.mean, `slope ${sloped.radius.mean} vs flat ${flat.radius.mean}`);
  assert.ok(shifted.radius.mean > flat.radius.mean, `timing ${shifted.radius.mean} vs flat ${flat.radius.mean}`);
  // Shape variation is still exchangeable, so the marginal level is unchanged.
  for (const result of [flat, sloped, shifted]) {
    assert.ok(result.marginal.interval95.lower <= 0.8 && result.marginal.interval95.upper >= 0.8);
  }
  assert.throws(() => simulateCalibrationStudy({ ...common, meanCurve: null, slopeSd: 0.1, count: 44 }), /./);
});

test("calibration study is deterministic per seed and validates its inputs", () => {
  const base = {
    count: 20, sigma: 0.01, level: 0.8, calibrationUnits: 4,
    replicates: 50, futureReplicates: 10, seed: 12_345,
  };
  assert.deepEqual(simulateCalibrationStudy(base), simulateCalibrationStudy(base));
  assert.notDeepEqual(simulateCalibrationStudy(base), simulateCalibrationStudy({ ...base, seed: 12_346 }));
  assert.throws(() => simulateCalibrationStudy({ ...base, calibrationUnits: 3 }), RangeError);
  assert.throws(() => simulateCalibrationStudy({ ...base, sigma: 0 }), RangeError);
  assert.throws(() => simulateCalibrationStudy({ ...base, level: 1 }), RangeError);
  assert.throws(() => simulateCalibrationStudy({ ...base, replicates: 1 }), RangeError);
  assert.throws(() => simulateCalibrationStudy({ ...base, meanCurve: [{ timeHours: 1, predicted: 1 }] }), RangeError);
  assert.throws(() => simulateCalibrationStudy({ ...base, slopeSd: -1 }), RangeError);
  assert.throws(() => simulateCalibrationStudy({ ...base, futureScale: { offset: -1 } }), RangeError);
});
