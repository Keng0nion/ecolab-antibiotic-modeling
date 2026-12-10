/**
 * Exact-arithmetic characterisation of the residual-dependence utilities.
 *
 * These functions decide how much an interval widens once within-curve
 * correlation is admitted, so their formulas are the scientific claim. The
 * existing tests check that the workflow runs; these check the algebra on
 * inputs small enough to solve by hand, plus the refusals that stop an
 * inapplicable model from being fitted silently (unequal spacing, unbalanced
 * curves, one point per curve).
 *
 * Every expected value below is written as an expression, not as a decimal
 * copied out of a run.
 */

import test from "node:test";
import assert from "node:assert/strict";
import {
  ar1BlockSummaries,
  ar1DesignEffect,
  estimateVarianceComponents,
  groupResidualsByCurve,
  pooledAr1Coefficient,
} from "../residual-dependence.js";

function close(actual, expected, tolerance = 1e-12) {
  assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} is not within ${tolerance} of ${expected}`);
}

function codes(fn) {
  try {
    fn();
  } catch (error) {
    return { code: error.code, name: error.name };
  }
  assert.fail("expected the call to throw");
}

const series = (unit, times, values) => times.map((time, index) => ({ observation: { independentUnitId: unit, timeHours: time }, residual: values[index] }));

function pairs(...groups) {
  const observations = [];
  const residuals = [];
  for (const group of groups) {
    for (const item of group) {
      observations.push(item.observation);
      residuals.push(item.residual);
    }
  }
  return { observations, residuals };
}

test("grouping sorts curves by unit and points by time, and keeps the original indices", () => {
  const { observations, residuals } = pairs(
    series("b", [2, 1], [20, 10]),
    series("a", [1, 2], [1, 2]),
  );
  const blocks = groupResidualsByCurve(observations, residuals);
  assert.deepEqual(blocks.map(({ unit }) => unit), ["a", "b"]);
  assert.deepEqual(blocks[1].times, [1, 2]);
  assert.deepEqual(blocks[1].residuals, [10, 20]);
  assert.deepEqual(blocks[1].index, [1, 0]);
  // The unit may also arrive under unitId or seriesId.
  const alias = groupResidualsByCurve(
    [{ unitId: "u", timeHours: 1 }, { seriesId: "u", timeHours: 2 }],
    [{ residual: 1 }, 2],
  );
  assert.equal(alias.length, 1);
  assert.deepEqual(alias[0].residuals, [1, 2]);
});

test("grouping refuses mismatched lengths, missing units, missing times and non-numeric residuals", () => {
  assert.equal(codes(() => groupResidualsByCurve(null, [])).code, "INVALID_ARRAY");
  assert.equal(codes(() => groupResidualsByCurve([{ independentUnitId: "u", timeHours: 1 }], [])).code, "LENGTH_MISMATCH");
  assert.equal(codes(() => groupResidualsByCurve([{ timeHours: 1 }], [1])).code, "MISSING_INDEPENDENT_UNIT");
  assert.equal(codes(() => groupResidualsByCurve([{ independentUnitId: "u" }], [1])).code, "INVALID_NUMBER");
  assert.equal(codes(() => groupResidualsByCurve([{ independentUnitId: "u", timeHours: 1 }], ["x"])).code, "INVALID_RESIDUAL");
});

test("the pooled lag-one coefficient is the ratio the definition states, clamped to (-0.99, 0.99)", () => {
  const increasing = pairs(series("a", [1, 2, 3, 4], [1, 1, 1, 1]));
  const increasingFit = pooledAr1Coefficient(increasing.observations, increasing.residuals);
  assert.equal(increasingFit.pairs, 3);
  assert.equal(increasingFit.curveCount, 1);
  close(increasingFit.raw, 1);
  assert.equal(increasingFit.phi, 0.99);

  const alternating = pairs(series("a", [1, 2, 3, 4], [1, -1, 1, -1]));
  const alternatingFit = pooledAr1Coefficient(alternating.observations, alternating.residuals);
  // numerator = -1 -1 -1, denominator = 1 + 1 + 1.
  close(alternatingFit.raw, -1);
  assert.equal(alternatingFit.phi, -0.99);

  // Two curves pool numerator and denominator separately, so a curve of zeros
  // cannot dilute the other curve's estimate.
  const pooled = pairs(series("a", [1, 2, 3], [1, 2, 4]), series("b", [1, 2, 3], [0, 0, 0]));
  const pooledFit = pooledAr1Coefficient(pooled.observations, pooled.residuals);
  close(pooledFit.raw, (1 * 2 + 2 * 4) / (1 + 4));
  assert.equal(pooledFit.pairs, 4);
  assert.equal(pooledFit.curveCount, 2);

  const flat = pairs(series("a", [1, 2], [0, 0]));
  assert.deepEqual(pooledAr1Coefficient(flat.observations, flat.residuals), { phi: 0, pairs: 1, curveCount: 1 });
});

test("a curve that is not equally spaced is refused rather than given a continuous-time model", () => {
  const uneven = pairs(series("a", [1, 2, 4], [1, 2, 3]));
  assert.equal(codes(() => pooledAr1Coefficient(uneven.observations, uneven.residuals)).code, "AR1_REQUIRES_EQUAL_SPACING");
  const duplicated = pairs(series("a", [1, 1, 2], [1, 2, 3]));
  assert.equal(codes(() => pooledAr1Coefficient(duplicated.observations, duplicated.residuals)).code, "INVALID_TIME_ORDER");
});

test("variance components match a two-by-two design solved by hand", () => {
  // Curve A residuals [1, 3], curve B [5, 7]: means 2 and 6, grand mean 4.
  // between = ((2-4)^2 + (6-4)^2) / 1 = 8; within = 4 / (2 * 1) = 2;
  // between-curve = 8 - 2/2 = 7; lambda = 3.5; icc = 7 / 9.
  const design = pairs(series("a", [1, 2], [1, 3]), series("b", [1, 2], [5, 7]));
  const components = estimateVarianceComponents(design.observations, design.residuals);
  assert.equal(components.curveCount, 2);
  assert.equal(components.observationsPerCurve, 2);
  close(components.betweenCurveVariance, 7);
  close(components.withinVariance, 2);
  close(components.lambda, 3.5);
  close(components.icc, 7 / 9);
  close(components.betweenCurveSd, Math.sqrt(7));
  close(components.withinCurveSd, Math.sqrt(2));
});

test("variance components refuse designs the estimator cannot handle", () => {
  assert.equal(codes(() => estimateVarianceComponents([], [])).code, "NO_CURVES");
  const unbalanced = pairs(series("a", [1, 2], [1, 2]), series("b", [1, 2, 3], [1, 2, 3]));
  assert.equal(codes(() => estimateVarianceComponents(unbalanced.observations, unbalanced.residuals)).code, "UNBALANCED_CURVES");
  const single = pairs(series("a", [1], [1]), series("b", [1], [2]));
  assert.equal(codes(() => estimateVarianceComponents(single.observations, single.residuals)).code, "TOO_FEW_POINTS");
  // One curve has no between-curve variance to estimate, and the function says
  // so with zeros rather than a division by zero.
  const oneCurve = estimateVarianceComponents(...Object.values(pairs(series("a", [1, 2, 3], [1, 2, 3]))));
  assert.equal(oneCurve.curveCount, 1);
  assert.equal(oneCurve.betweenCurveVariance, 0);
  assert.equal(oneCurve.lambda, 0);
  assert.equal(oneCurve.icc, 0);
});

test("the design effect is 1 without correlation, grows with phi, and adds lambda * T for the intercept", () => {
  assert.equal(ar1DesignEffect(10, 0), 1);
  // T = 2, phi = 0.5: 1'R1 = 2 + 2 * 1 * 0.5 = 3, so deff = 3/2.
  close(ar1DesignEffect(2, 0.5), 1.5);
  // lambda * T is added on top, with no interaction.
  close(ar1DesignEffect(4, 0, 0.5), 3);
  let previous = 0;
  for (const phi of [0, 0.1, 0.5, 0.9]) {
    const effect = ar1DesignEffect(8, phi);
    assert.ok(effect > previous, `deff must increase at phi=${phi}`);
    previous = effect;
  }
  assert.equal(codes(() => ar1DesignEffect(0, 0.5)).code, "INVALID_SIZE");
  assert.equal(codes(() => ar1DesignEffect(4, Number.NaN)).code, "INVALID_NUMBER");
});

test("the block summaries reproduce R^-1 by hand for a two-point curve", () => {
  // phi = 0.5: R = [[1, .5], [.5, 1]], R^-1 = (1/0.75) [[1, -.5], [-.5, 1]].
  const withOnes = ar1BlockSummaries([1, 1], 0.5);
  close(withOnes.quadratic, 1 / 0.75);
  close(withOnes.sumRE, 1 / 0.75);
  close(withOnes.sumR1, 1 / 0.75);
  close(withOnes.logDeterminant, Math.log(0.75));

  // Independent residuals: R = I.
  const independent = ar1BlockSummaries([1, -1], 0);
  close(independent.quadratic, 2);
  close(independent.sumRE, 0);
  close(independent.sumR1, 2);
  close(independent.logDeterminant, 0);

  assert.deepEqual(ar1BlockSummaries([], 0.5), { quadratic: 0, sumRE: 0, sumR1: 0, logDeterminant: 0 });
  const single = ar1BlockSummaries([3], 0.5);
  assert.deepEqual(single, { quadratic: 9, sumRE: 3, sumR1: 1, logDeterminant: 0 });
  assert.equal(codes(() => ar1BlockSummaries([1, 2], 1)).code, "INVALID_PHI");
  assert.equal(codes(() => ar1BlockSummaries([1, "x"], 0.5)).code, "INVALID_NUMBER");
});
