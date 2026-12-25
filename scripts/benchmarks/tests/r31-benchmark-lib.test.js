import test from "node:test";
import assert from "node:assert/strict";
import { requiredCalibrationUnits, requiredTrainingCurves, simulateCalibrationStudy, simulateCoverage } from "../lib/prediction-coverage.js";
import { weightsFor } from "../lib/time-weighted-band.js";

test("r31 prediction-coverage: zero marginal coverage yields null relative standard errors", () => {
  const result = simulateCalibrationStudy({
    count: 1,
    level: 0.8,
    calibrationUnits: 4,
    replicates: 2,
    futureReplicates: 1,
    seed: 8,
    sigma: 0.01,
    futureScale: { offset: 1e6 },
  });
  assert.equal(result.marginal.covered, 0);
  assert.equal(result.marginal.total, 2);
  assert.equal(result.marginal.coverage, 0);
  assert.equal(result.marginal.monteCarloRelativeStandardError, null);
  assert.equal(result.conditional.mean, 0);
  assert.equal(result.conditional.monteCarloRelativeStandardError, null);
  assert.equal(result.conditional.probabilityAtOrBelowThreshold, 1);
  assert.equal(result.marginal.standardErrorRatio, 0);
  assert.ok(result.radius.mean > 0);
});

test("r31 prediction-coverage: invalid study parameters are rejected before simulation", () => {
  assert.throws(() => requiredCalibrationUnits(0), /level must be in \(0, 1\)\./);
  assert.throws(() => requiredCalibrationUnits(1), /level must be in \(0, 1\)\./);
  assert.throws(() => requiredTrainingCurves(0.8, 0), /calibrationFraction must be in \(0, 1\)\./);
  assert.throws(() => requiredTrainingCurves(0.8, 1), /calibrationFraction must be in \(0, 1\)\./);
  const base = { count: 2, sigma: 0.1, radius: 0.1, replicates: 2, seed: 1 };
  assert.throws(() => simulateCoverage({ ...base, count: 0 }), /count must be a positive integer\./);
  assert.throws(() => simulateCoverage({ ...base, sigma: 0 }), /sigma must be positive\./);
  assert.throws(() => simulateCoverage({ ...base, radius: -1 }), /radius must be non-negative\./);
  assert.throws(() => simulateCoverage({ ...base, replicates: 0 }), /replicates must be a positive integer\./);
  assert.throws(() => simulateCoverage({ ...base, offsetSigma: -1 }), /offsetSigma must be non-negative\./);
  const study = { count: 2, level: 0.8, calibrationUnits: 4, replicates: 2, futureReplicates: 1, seed: 1, sigma: 0.1 };
  assert.throws(() => simulateCalibrationStudy({ ...study, count: 0 }), /count must be a positive integer\./);
  assert.throws(() => simulateCalibrationStudy({ ...study, sigma: 0 }), /sigma must be positive\./);
  assert.throws(() => simulateCalibrationStudy({ ...study, replicates: 1 }), /replicates must be an integer of at least two\./);
  assert.throws(() => simulateCalibrationStudy({ ...study, futureReplicates: 0 }), /futureReplicates must be a positive integer\./);
  assert.throws(() => simulateCalibrationStudy({ ...study, offsetSigma: -1 }), /offsetSigma must be non-negative\./);
  assert.throws(() => simulateCalibrationStudy({ ...study, slopeSd: -1 }), /slopeSd must be non-negative\./);
  assert.throws(() => simulateCalibrationStudy({ ...study, timeShiftSd: -1 }), /timeShiftSd must be non-negative\./);
  assert.throws(() => simulateCalibrationStudy({ ...study, futureScale: [] }), /futureScale must be an object\./);
  assert.throws(() => simulateCalibrationStudy({ ...study, futureScale: { offset: -1 } }), /futureScale\.offset must be non-negative\./);
});

test("r31 time-weighted-band weights: invalid curves and epsilon are rejected", () => {
  assert.throws(() => weightsFor([1], 0.02), /meanCurve must supply at least two points\./);
  assert.throws(() => weightsFor("not-an-array", 0.02), /meanCurve must supply at least two points\./);
  assert.throws(() => weightsFor([0, 1], 0), /epsilon must be in \(0, 1\)\./);
  assert.throws(() => weightsFor([0, 1], 1), /epsilon must be in \(0, 1\)\./);
  assert.throws(() => weightsFor([0, 1], Number.NaN), /epsilon must be in \(0, 1\)\./);
});
