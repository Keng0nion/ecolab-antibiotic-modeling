import test from "node:test";
import assert from "node:assert/strict";
import { createRandom } from "../../src/analysis/random.js";
import { parseCsv } from "../benchmarks/lib/csv.js";
import { weightsFor } from "../benchmarks/lib/time-weighted-band.js";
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
} from "../benchmarks/lib/prediction-coverage.js";

function mulberry32(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let value = state;
    value = Math.imul(value ^ (value >>> 15), value | 1);
    value ^= value + Math.imul(value ^ (value >>> 7), value | 61);
    return ((value ^ (value >>> 14)) >>> 0) / 0x1_0000_0000;
  };
}

test("csv: empty, blank and all-empty rows collapse to no rows", () => {
  assert.deepEqual(parseCsv(""), []);
  assert.deepEqual(parseCsv("\n\n"), []);
  assert.deepEqual(parseCsv(",,\n"), []);
  assert.deepEqual(parseCsv('""'), []);
  assert.deepEqual(parseCsv("a,,c\n\n1,2,3\n"), [["a", "", "c"], ["1", "2", "3"]]);
});

test("csv: quoted newline/comma, trailing comma and CR handling", () => {
  assert.deepEqual(parseCsv('"a\nb",c\n'), [["a\nb", "c"]]);
  assert.deepEqual(parseCsv("a,b,\n"), [["a", "b", ""]]);
  assert.deepEqual(parseCsv("a,b\rc,d"), [["a", "bc", "d"]]);
  assert.deepEqual(parseCsv('a"b,c'), [["ab,c"]]);
});

test("weightsFor: rejects non-array, short curves and epsilon outside (0,1)", () => {
  assert.throws(() => weightsFor("x", 0.02), {
    name: "RangeError",
    message: /at least two points/,
  });
  assert.throws(() => weightsFor([1], 0.02), {
    name: "RangeError",
    message: /at least two points/,
  });
  for (const epsilon of [0, 1, Number.NaN]) {
    assert.throws(() => weightsFor([0, 1], epsilon), {
      name: "RangeError",
      message: /epsilon must be in \(0, 1\)/,
    });
  }
});

test("weightsFor: two-point exact weights and reversal symmetry", () => {
  const forward = weightsFor([0, 1], 0.02);
  assert.equal(forward.length, 2);
  assert.ok(Object.is(forward[0], Math.sqrt(0.02)), `first weight ${forward[0]}`);
  assert.ok(Object.is(forward[1], 1), `second weight ${forward[1]}`);
  const reversed = weightsFor([1, 0], 0.02);
  assert.ok(Object.is(reversed[0], 1), `reversed first weight ${reversed[0]}`);
  assert.ok(Object.is(reversed[1], Math.sqrt(0.02)), `reversed second weight ${reversed[1]}`);
});

test("weightsFor: affine invariance, bounds and reversal (seeded property)", () => {
  const random = mulberry32(0x5eed01);
  for (let trial = 0; trial < 200; trial += 1) {
    const length = 2 + Math.floor(random() * 11);
    const kind = trial % 4;
    let curve;
    if (kind === 0) {
      curve = Array.from({ length }, () => random() * 2 - 1);
    } else if (kind === 1) {
      curve = new Array(length).fill(random() * 4 - 2);
    } else if (kind === 2) {
      let level = random() * 2 - 1;
      curve = Array.from({ length }, () => {
        level += random() * 0.4 - 0.2;
        return level;
      });
    } else {
      curve = Array.from({ length }, (_, index) => -1 + index * 0.3 + (random() - 0.5) * 0.1);
    }
    const epsilon = 0.001 + random() * 0.998;
    const scale = 0.01 + random() * 4.99;
    const shift = -2 + random() * 4;
    const base = weightsFor(curve, epsilon);
    const affine = weightsFor(curve.map((value) => scale * value + shift), epsilon);
    assert.equal(base.length, length);
    assert.equal(affine.length, length);
    for (let index = 0; index < length; index += 1) {
      assert.ok(
        Math.abs(affine[index] - base[index]) < 1e-12,
        `trial ${trial} index ${index}: affine drift ${affine[index]} vs ${base[index]}`,
      );
      assert.ok(
        base[index] >= epsilon - 1e-15 && base[index] <= 1 + 1e-15,
        `trial ${trial} index ${index}: weight ${base[index]} outside [${epsilon}, 1]`,
      );
    }
    const reversed = weightsFor([...curve].reverse(), epsilon);
    for (let index = 0; index < length; index += 1) {
      assert.ok(
        Math.abs(reversed[index] - base[length - 1 - index]) < 1e-15,
        `trial ${trial} index ${index}: reversal mismatch`,
      );
    }
  }
});

test("weightsFor: non-finite inputs collapse to floor or NaN (documented)", () => {
  // Documented current behaviour, not ideal validation: weightsFor has no finite-value
  // check. NaN makes the maxSlope/spread comparisons false, so every weight silently
  // collapses to the epsilon floor; Infinity yields Infinity/Infinity = NaN.
  const nanCurve = weightsFor([0, Number.NaN], 0.02);
  assert.equal(nanCurve.length, 2);
  for (const weight of nanCurve) assert.ok(Math.abs(weight - 0.02) < 1e-15, `NaN curve weight ${weight}`);
  const infiniteCurve = weightsFor([0, Number.POSITIVE_INFINITY], 0.02);
  assert.equal(infiniteCurve.length, 2);
  assert.ok(infiniteCurve.every(Number.isNaN));
});

test("gaussian: exact Box–Muller closed form with stub RNG", () => {
  const half = gaussian({ nextOpen: () => 0.5 });
  assert.ok(Object.is(half, -Math.sqrt(2 * Math.LN2)), `expected -sqrt(2 ln 2), got ${half}`);
  let call = 0;
  const quarter = gaussian({ nextOpen: () => [0.25, 0][call++] });
  assert.ok(
    Object.is(quarter, Math.sqrt(-2 * Math.log(0.25))),
    `expected sqrt(-2 ln 0.25), got ${quarter}`,
  );
});

test("ar1Residuals: phi=0 equals IID draws, count=1, and validation", () => {
  const count = 25;
  const sigma = 0.3;
  const arRng = createRandom(7);
  const iidRng = createRandom(7);
  const ar = ar1Residuals(arRng, count, sigma, 0);
  const iid = Array.from({ length: count }, () => gaussian(iidRng) * sigma);
  assert.deepEqual(ar, iid);

  const single = ar1Residuals(createRandom(7), 1, sigma, 0.5);
  assert.equal(single.length, 1);
  assert.ok(Object.is(single[0], gaussian(createRandom(7)) * sigma));

  const rng = createRandom(7);
  assert.throws(() => ar1Residuals(rng, 10, 0, 0.5), {
    name: "RangeError",
    message: /sigma must be positive/,
  });
  assert.throws(() => ar1Residuals(rng, 10, Number.NaN, 0.5), RangeError);
  assert.throws(() => ar1Residuals(rng, 10, 1, 1), {
    name: "RangeError",
    message: /phi must be in \[0, 1\)/,
  });
  assert.throws(() => ar1Residuals(rng, 10, 1, -0.1), RangeError);
  assert.throws(() => ar1Residuals(rng, 10, 1, Number.NaN), RangeError);
});

test("wilsonInterval: symmetry, z=0 degeneracy and invalid inputs", () => {
  const low = wilsonInterval(3, 10);
  const high = wilsonInterval(7, 10);
  assert.ok(Math.abs(low.lower - (1 - high.upper)) < 1e-12);
  assert.ok(Math.abs(low.upper - (1 - high.lower)) < 1e-12);
  assert.deepEqual(wilsonInterval(3, 10, 0), { lower: 0.3, upper: 0.3 });
  assert.throws(() => wilsonInterval(-1, 10), {
    name: "RangeError",
    message: /successes must be within/,
  });
  assert.throws(() => wilsonInterval(1, 2.5), {
    name: "RangeError",
    message: /total must be a positive integer/,
  });
  assert.throws(() => wilsonInterval(Number.NaN, 10), RangeError);
});

test("requiredCalibrationUnits/requiredTrainingCurves: minimality and null paths", () => {
  const random = mulberry32(0x5eed02);
  for (let trial = 0; trial < 200; trial += 1) {
    const level = 0.5001 + random() * 0.4998;
    const units = requiredCalibrationUnits(level);
    assert.ok(Number.isInteger(units) && units >= 1 && units <= 10_000, `trial ${trial}: units ${units}`);
    assert.ok(Math.ceil((units + 1) * level) <= units, `trial ${trial}: ${units} units cannot reach ${level}`);
    if (units > 1) {
      assert.ok(Math.ceil(units * level) > units - 1, `trial ${trial}: ${units} is not minimal for ${level}`);
    }
    const fraction = 0.05 + random() * 0.9;
    const training = requiredTrainingCurves(level, fraction);
    if (training === null) {
      assert.ok(
        Math.max(1, Math.ceil(10_000 * fraction)) < units,
        `trial ${trial}: null training for reachable ${level}`,
      );
    } else {
      assert.ok(Number.isInteger(training) && training >= 1 && training <= 10_000);
      assert.ok(
        Math.max(1, Math.ceil(training * fraction)) >= units,
        `trial ${trial}: training ${training} too small for ${units} units`,
      );
      if (training > 1) {
        assert.ok(
          Math.max(1, Math.ceil((training - 1) * fraction)) < units,
          `trial ${trial}: training ${training} is not minimal for ${units} units`,
        );
      }
    }
  }
  assert.equal(requiredCalibrationUnits(0.99999), null);
  assert.equal(requiredTrainingCurves(0.8, 1e-9), null);
  assert.equal(requiredTrainingCurves(0.8, 0.9999), 4);
});

test("conformalOrderStatistic: exact grid property and error message", () => {
  const random = mulberry32(0x5eed03);
  for (let trial = 0; trial < 100; trial += 1) {
    const units = 1 + Math.floor(random() * 200);
    const level = (0.001 + random() * 0.998) * (units / (units + 1));
    const order = conformalOrderStatistic(level, units);
    assert.equal(order, Math.ceil((units + 1) * level));
    assert.ok(Number.isInteger(order) && order >= 1 && order <= units);
    assert.ok(order / (units + 1) >= level, `trial ${trial}: k/(n+1) below level`);
    assert.ok((order - 1) / (units + 1) < level, `trial ${trial}: previous grid point reaches level`);
  }
  assert.throws(() => conformalOrderStatistic(0.9, 4), {
    name: "RangeError",
    message: /needs at least 9 calibration units; 4 cannot resolve it/,
  });
  assert.throws(() => conformalOrderStatistic(0.95, 9), {
    name: "RangeError",
    message: /needs at least 19 calibration units; 9 cannot resolve it/,
  });
});

test("betaReference: symmetry, variance identity and non-finite risk", () => {
  const left = betaReference(2, 5);
  const right = betaReference(5, 2);
  assert.ok(Math.abs(left.mean + right.mean - 1) < 1e-15);
  assert.ok(Math.abs(left.standardDeviation - right.standardDeviation) < 1e-15);
  const random = mulberry32(0x5eed04);
  for (let trial = 0; trial < 100; trial += 1) {
    const alpha = 0.1 + random() * 49.9;
    const beta = 0.1 + random() * 49.9;
    const reference = betaReference(alpha, beta);
    assert.ok(reference.mean > 0 && reference.mean < 1);
    assert.ok(reference.standardDeviation > 0);
    const identity = reference.mean * (1 - reference.mean) / (alpha + beta + 1);
    assert.ok(
      Math.abs(reference.standardDeviation ** 2 - identity) < 1e-12,
      `trial ${trial}: variance identity`,
    );
  }
  // Documented risk: betaReference checks only `> 0`, so Infinity passes and
  // silently yields NaN mean and standard deviation instead of throwing.
  const infinite = betaReference(Number.POSITIVE_INFINITY, 1);
  assert.ok(Number.isNaN(infinite.mean));
  assert.ok(Number.isNaN(infinite.standardDeviation));
});

test("sortedQuantile: single element, NaN probability and monotonicity", () => {
  for (const probability of [0, 0.5, 1]) {
    assert.equal(sortedQuantile([7], probability), 7);
  }
  for (const probability of [Number.NaN, -0.1, 1.1]) {
    assert.throws(() => sortedQuantile([1, 2, 3], probability), {
      name: "RangeError",
      message: /probability must be in \[0, 1\]/,
    });
  }
  const random = mulberry32(0x5eed05);
  for (let trial = 0; trial < 50; trial += 1) {
    const length = 1 + Math.floor(random() * 50);
    const sorted = Array.from({ length }, () => Math.round((random() * 20 - 10) * 100) / 100)
      .sort((left, right) => left - right);
    let previous = Number.NEGATIVE_INFINITY;
    for (let step = 0; step <= 20; step += 1) {
      const probability = step / 20;
      const value = sortedQuantile(sorted, probability);
      assert.equal(value, sorted[Math.min(length - 1, Math.floor(probability * length))]);
      assert.ok(value >= previous, `trial ${trial}: quantile decreased at p=${probability}`);
      previous = value;
    }
  }
});

test("simulateCoverage: validation branches and phi edge cases", () => {
  const base = { count: 4, sigma: 0.01, radius: 0.02, replicates: 3, seed: 1 };
  assert.throws(() => simulateCoverage({ ...base, count: 0 }), {
    name: "RangeError",
    message: /count must be a positive integer/,
  });
  assert.throws(() => simulateCoverage({ ...base, count: 1.5 }), RangeError);
  assert.throws(() => simulateCoverage({ ...base, sigma: 0 }), {
    name: "RangeError",
    message: /sigma must be positive/,
  });
  assert.throws(() => simulateCoverage({ ...base, sigma: Number.NaN }), RangeError);
  assert.throws(() => simulateCoverage({ ...base, radius: -1 }), {
    name: "RangeError",
    message: /radius must be non-negative/,
  });
  assert.throws(() => simulateCoverage({ ...base, radius: Number.NaN }), RangeError);
  assert.throws(() => simulateCoverage({ ...base, replicates: 0 }), {
    name: "RangeError",
    message: /replicates must be a positive integer/,
  });
  assert.throws(() => simulateCoverage({ ...base, replicates: 1.5 }), RangeError);
  assert.throws(() => simulateCoverage({ ...base, offsetSigma: -1 }), {
    name: "RangeError",
    message: /offsetSigma must be non-negative/,
  });
  assert.throws(() => simulateCoverage({ ...base, phi: 1 }), {
    name: "RangeError",
    message: /phi must be in \[0, 1\)/,
  });
  // Documented risk: phi is not validated up front; a negative phi falls through
  // the `phi > 0` branch and is silently treated as IID (phi = 0).
  assert.deepEqual(simulateCoverage({ ...base, phi: -1 }), simulateCoverage(base));
});

test("simulateCoverage: radius monotonicity, radius-independent max, count=1", () => {
  const base = { count: 12, sigma: 0.01, replicates: 200, seed: 11 };
  const radii = [0.005, 0.01, 0.02, 0.05];
  const results = radii.map((radius) => simulateCoverage({ ...base, radius }));
  for (let index = 1; index < results.length; index += 1) {
    assert.ok(
      results[index].coverage >= results[index - 1].coverage,
      `coverage fell at radius ${radii[index]}`,
    );
    assert.ok(
      results[index].pointCoverage >= results[index - 1].pointCoverage,
      `pointCoverage fell at radius ${radii[index]}`,
    );
    assert.ok(
      Object.is(results[index].meanMaximumAbsoluteResidual, results[0].meanMaximumAbsoluteResidual),
      "meanMaximumAbsoluteResidual must not depend on radius",
    );
  }
  const single = simulateCoverage({ count: 1, sigma: 0.01, radius: 0.02, replicates: 50, seed: 3 });
  assert.equal(single.pointCoverage, single.coverage);
});

test("simulateCalibrationStudy: validation branches", () => {
  const base = {
    count: 5, sigma: 0.01, level: 0.8, calibrationUnits: 4,
    replicates: 2, futureReplicates: 2, seed: 1,
  };
  assert.throws(() => simulateCalibrationStudy({ ...base, count: 0 }), {
    name: "RangeError",
    message: /count must be a positive integer/,
  });
  assert.throws(() => simulateCalibrationStudy({ ...base, futureReplicates: 0 }), {
    name: "RangeError",
    message: /futureReplicates must be a positive integer/,
  });
  assert.throws(() => simulateCalibrationStudy({ ...base, offsetSigma: -1 }), {
    name: "RangeError",
    message: /offsetSigma must be non-negative/,
  });
  assert.throws(() => simulateCalibrationStudy({ ...base, timeShiftSd: -1 }), {
    name: "RangeError",
    message: /timeShiftSd must be non-negative/,
  });
  assert.throws(() => simulateCalibrationStudy({ ...base, futureScale: [] }), {
    name: "RangeError",
    message: /futureScale must be an object/,
  });
  assert.throws(() => simulateCalibrationStudy({ ...base, futureScale: { offset: Number.NaN } }), {
    name: "RangeError",
    message: /futureScale\.offset must be non-negative/,
  });
  const meanCurve = Array.from({ length: base.count }, (_, index) => ({
    timeHours: index,
    predicted: index === 2 ? Number.NaN : 0.5,
  }));
  assert.throws(() => simulateCalibrationStudy({ ...base, meanCurve }), {
    name: "RangeError",
    message: /meanCurve entries require finite/,
  });
  assert.throws(() => simulateCalibrationStudy({ ...base, phi: 1 }), {
    name: "RangeError",
    message: /phi must be in \[0, 1\)/,
  });
});

test("simulateCalibrationStudy: empty/unit futureScale equals null", () => {
  const meanCurve = [0.1, 0.2, 0.5, 0.8, 0.9].map((predicted, timeHours) => ({ timeHours, predicted }));
  const base = {
    count: 5, sigma: 0.01, level: 0.8, calibrationUnits: 4,
    replicates: 3, futureReplicates: 3, seed: 5,
    offsetSigma: 0.002, meanCurve, slopeSd: 0.1, timeShiftSd: 0.2,
  };
  const none = simulateCalibrationStudy({ ...base, futureScale: null });
  assert.deepEqual(simulateCalibrationStudy({ ...base, futureScale: {} }), none);
  assert.deepEqual(
    simulateCalibrationStudy({ ...base, futureScale: { offset: 1, slope: 1, timeShift: 1 } }),
    none,
  );
});

test("simulateCalibrationStudy: summary invariants", () => {
  const result = simulateCalibrationStudy({
    count: 5, sigma: 0.01, level: 0.8, calibrationUnits: 4,
    replicates: 10, futureReplicates: 5, seed: 5,
  });
  const order = result.oneBasedOrderStatistic;
  const units = result.calibrationUnits;
  assert.equal(result.achievedMarginalLevel, order / (units + 1));
  assert.equal(result.betaReference.mean, result.achievedMarginalLevel);
  assert.ok(result.marginal.covered <= result.marginal.total);
  const { conditional, marginal, radius } = result;
  assert.ok(marginal.interval95.lower <= conditional.mean && conditional.mean <= marginal.interval95.upper);
  assert.ok(marginal.interval95.lower >= 0 && marginal.interval95.upper <= 1);
  assert.deepEqual(Object.keys(conditional.quantiles), ["0.05", "0.25", "0.5", "0.75", "0.95"]);
  const quantileValues = Object.values(conditional.quantiles);
  for (let index = 1; index < quantileValues.length; index += 1) {
    assert.ok(quantileValues[index] >= quantileValues[index - 1], "conditional quantiles must be non-decreasing");
  }
  assert.ok(conditional.probabilityAtOrBelowThreshold >= 0 && conditional.probabilityAtOrBelowThreshold <= 1);
  assert.ok(radius.minimum <= radius.mean && radius.mean <= radius.maximum);
  assert.ok(result.pointCoverage >= 0 && result.pointCoverage <= 1);
  assert.ok(marginal.standardErrorRatio > 0);
});

test("sampleStandardDeviation: filters NaN/Infinity, empty and non-array", () => {
  assert.equal(sampleStandardDeviation([1, 2, Number.NaN]), Math.sqrt(0.5));
  assert.equal(sampleStandardDeviation([Number.POSITIVE_INFINITY, 1, 2]), Math.sqrt(0.5));
  assert.equal(sampleStandardDeviation([]), null);
  assert.throws(() => sampleStandardDeviation("x"), TypeError);
});
