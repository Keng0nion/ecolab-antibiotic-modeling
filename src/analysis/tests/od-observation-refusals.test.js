/**
 * The OD observation layer, characterised at its edges.
 *
 * The existing workflow test fits real curves; it never hands the layer a value
 * it should refuse, and it never asks what happens when the unconstrained line
 * is infeasible. Both matter: the constraints (baselineOd >= 0, scaleOd > 0)
 * are the only thing keeping a fit from claiming a negative optical density,
 * and the refusal codes are what a caller branches on.
 *
 * Everything here is exact arithmetic on fixed inputs — no seeds, no tolerances
 * wider than floating point.
 */

import test from "node:test";
import assert from "node:assert/strict";
import {
  applyOdObservationLayer,
  predictOdFromLatentFractions,
  profileOdObservationLayer,
} from "../od-observation-model.js";

function close(actual, expected, tolerance = 1e-12) {
  assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} is not within ${tolerance} of ${expected}`);
}

function codes(fn) {
  try {
    fn();
  } catch (error) {
    return { code: error.code, name: error.name, path: error.path };
  }
  assert.fail("expected the call to throw");
}

const NUISANCE = { baselineOd: 0.05, scaleOd: 0.9 };

test("the layer is the equation it publishes, and it is monotone in N/K", () => {
  assert.equal(applyOdObservationLayer(0, NUISANCE), 0.05);
  // 0.05 + 0.9 is 0.9500000000000001 in binary floating point, so the assertion
  // is written as the equation's own expression rather than as a decimal that
  // no double represents exactly.
  assert.equal(applyOdObservationLayer(1, NUISANCE), NUISANCE.baselineOd + NUISANCE.scaleOd);
  assert.equal(applyOdObservationLayer(0.5, NUISANCE), 0.5);
  const fractions = [0, 0.1, 0.5, 0.9, 1];
  const predicted = predictOdFromLatentFractions(fractions, NUISANCE);
  assert.deepEqual(predicted, fractions.map((fraction) => applyOdObservationLayer(fraction, NUISANCE)));
  for (let index = 1; index < predicted.length; index += 1) {
    assert.ok(predicted[index] > predicted[index - 1], `prediction ${index} must increase`);
  }
});

test("values the layer cannot represent are refused with their own codes", () => {
  const cases = [
    [() => applyOdObservationLayer(-0.1, NUISANCE), "NEGATIVE_OD_OBSERVATION_VALUE", "RangeError"],
    [() => applyOdObservationLayer(Number.NaN, NUISANCE), "INVALID_OD_OBSERVATION_VALUE", "TypeError"],
    [() => applyOdObservationLayer(1.5, NUISANCE), "LATENT_FRACTION_OUT_OF_RANGE", "RangeError"],
    [() => applyOdObservationLayer(0.5, null), "INVALID_OD_NUISANCE_PARAMETERS", "TypeError"],
    [() => applyOdObservationLayer(0.5, { baselineOd: -0.01, scaleOd: 1 }), "NEGATIVE_OD_OBSERVATION_VALUE", "RangeError"],
    [() => applyOdObservationLayer(0.5, { baselineOd: 0.05, scaleOd: 0 }), "NON_POSITIVE_OD_SCALE", "RangeError"],
    [() => predictOdFromLatentFractions([], NUISANCE), "INVALID_OD_OBSERVATION_ARRAY", "TypeError"],
    [() => predictOdFromLatentFractions([0.2, 1.2], NUISANCE), "LATENT_FRACTION_OUT_OF_RANGE", "RangeError"],
  ];
  for (const [fn, code, name] of cases) {
    const failure = codes(fn);
    assert.equal(failure.code, code, `${code}: ${JSON.stringify(failure)}`);
    assert.equal(failure.name, name, code);
  }
  // The tolerance is one-sided and tiny: 1 + 1e-10 is still inside it.
  assert.ok(Number.isFinite(applyOdObservationLayer(1 + 1e-10, NUISANCE)));
});

test("an exact line is recovered exactly and reports no active constraint", () => {
  const latentFractions = [0.1, 0.3, 0.6, 0.9];
  const observedOd = latentFractions.map((fraction) => 0.05 + 0.9 * fraction);
  const profile = profileOdObservationLayer({ latentFractions, observedOd });
  assert.equal(profile.kind, "profiled_od600_observation_layer");
  assert.equal(profile.activeConstraint, "none");
  close(profile.baselineOd, 0.05);
  close(profile.scaleOd, 0.9);
  close(profile.sumSquaredErrors, 0);
  assert.ok(profile.rootMeanSquaredError < 1e-12);
  assert.equal(profile.observationCount, 4);
  assert.equal(profile.equation, "OD600 = baselineOd + scaleOd * (N/K)");
  // The predictions must reproduce the input it was fitted to.
  for (const [index, value] of profile.predictions.entries()) close(value, observedOd[index]);
});

test("a line that would need a negative baseline is reported as the baseline bound", () => {
  // y = 0.25 x - 0.05 fits exactly but is infeasible, so the constrained fit
  // must sit on the boundary and say so rather than return the negative value.
  const latentFractions = [0.2, 0.4, 0.6];
  const observedOd = [0, 0.05, 0.1];
  const profile = profileOdObservationLayer({ latentFractions, observedOd });
  assert.equal(profile.activeConstraint, "baselineOd_lower_bound");
  assert.equal(profile.baselineOd, 0);
  assert.ok(profile.scaleOd > 0);
  // Pinning the baseline at zero must cost something: the exact line has SSE 0.
  assert.ok(profile.sumSquaredErrors > 0);
  close(profile.scaleOd, 0.14285714285714285, 1e-12);
});

test("the profile refuses malformed options and mismatched lengths", () => {
  assert.equal(codes(() => profileOdObservationLayer(null)).code, "INVALID_OD_PROFILE_OPTIONS");
  assert.equal(codes(() => profileOdObservationLayer([0.1, 0.2])).code, "INVALID_OD_PROFILE_OPTIONS");
  assert.equal(
    codes(() => profileOdObservationLayer({ latentFractions: [0.1, 0.2], observedOd: [0.1] })).code,
    "OD_PROFILE_LENGTH_MISMATCH",
  );
  assert.equal(
    codes(() => profileOdObservationLayer({ latentFractions: [0.1, 1.5], observedOd: [0.1, 0.2] })).code,
    "LATENT_FRACTION_OUT_OF_RANGE",
  );
  assert.equal(
    codes(() => profileOdObservationLayer({ latentFractions: [0.1, 0.2], observedOd: [0.1, -0.2] })).code,
    "NEGATIVE_OD_OBSERVATION_VALUE",
  );
  assert.equal(
    codes(() => profileOdObservationLayer({ fractions: [0.1, 0.2], observations: [0.1, 0.2], minimumScaleOd: 0 })).code,
    "NON_POSITIVE_OD_SCALE",
  );
});

test("the alias fields are the same fit as the primary ones", () => {
  const primary = profileOdObservationLayer({ latentFractions: [0.2, 0.5, 0.8], observedOd: [0.1, 0.3, 0.5] });
  const aliased = profileOdObservationLayer({ fractions: [0.2, 0.5, 0.8], observations: [0.1, 0.3, 0.5] });
  assert.deepEqual(aliased, primary);
});
