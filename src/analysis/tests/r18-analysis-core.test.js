import test from "node:test";
import assert from "node:assert/strict";
import { matchConditions, compareConditions, ConditionMatchError } from "../condition-match.js";
import { residualForObservation, computeResiduals } from "../residuals.js";
import {
  FingerprintError,
  canonicalJson,
  sha256Hex,
  sha256HexFallback,
  fingerprintJson,
  fingerprintSplit,
} from "../fingerprint.js";
import {
  splitmix32,
  deriveSeed,
  createRandom,
  createSubstream,
  randomUint32At,
  randomAt,
  normalizeSeed,
} from "../random.js";
import { calculateMetrics } from "../metrics.js";
import { assessCapability, CapabilityAssessmentError } from "../capability.js";

function expectCode(fn, code, ErrorType = Error) {
  assert.throws(fn, (error) => error instanceof ErrorType && error.code === code);
}

test("matchConditions validates inputs, comparators and transfer flags", () => {
  expectCode(() => matchConditions(null, {}), "INVALID_CONDITIONS", ConditionMatchError);
  expectCode(() => matchConditions({}, []), "INVALID_CONDITIONS", ConditionMatchError);
  expectCode(() => matchConditions(new Date(), {}), "INVALID_CONDITIONS", ConditionMatchError);
  expectCode(() => matchConditions({ a: 1 }, { a: 1 }, { fields: [] }), "INVALID_CONDITION_FIELDS", ConditionMatchError);
  expectCode(() => matchConditions({ a: 1 }, { a: 1 }, { fields: ["a", "a"] }), "DUPLICATE_CONDITION_FIELD", ConditionMatchError);
  expectCode(() => matchConditions({ a: 1 }, { a: 1 }, { criticalFields: [""] }), "INVALID_CONDITION_FIELDS", ConditionMatchError);
  expectCode(() => matchConditions({ a: 1 }, { a: 1 }, { comparators: [] }), "INVALID_CONDITIONS", ConditionMatchError);
  expectCode(() => matchConditions({ a: 1 }, { a: 1 }, { comparators: { a: 1 } }), "INVALID_COMPARATOR", ConditionMatchError);
  expectCode(() => matchConditions({ a: 1 }, { a: 1 }, { comparators: { a: () => "yes" } }), "INVALID_COMPARATOR_RESULT", ConditionMatchError);
  expectCode(() => matchConditions({ a: 1 }, { a: 1 }, { transferredCalibration: "yes" }), "INVALID_TRANSFER_FLAG", ConditionMatchError);
});

test("matchConditions classifies matched, partial, transferred and unknown comparisons", () => {
  const matched = matchConditions(
    { organism: "E. coli", nested: { a: [1, 2] } },
    { organism: "E. coli", nested: { a: [1, 2] } },
  );
  assert.equal(matched.status, "matched");
  assert.equal(matched.reasons[0].code, "ALL_DOCUMENTED_FIELDS_MATCH");
  assert.equal(compareConditions, matchConditions);

  const nonCritical = matchConditions(
    { organism: "E. coli", medium: "M9" },
    { organism: "E. coli", medium: "LB" },
    { criticalFields: ["organism"] },
  );
  assert.equal(nonCritical.status, "partially_matched");
  assert.ok(nonCritical.reasons.some((reason) => reason.code === "NONCRITICAL_CONDITION_MISMATCH"));

  const critical = matchConditions(
    { organism: "E. coli", medium: "M9" },
    { organism: "S. aureus", medium: "M9" },
  );
  assert.equal(critical.status, "incompatible");
  assert.ok(critical.reasons.some((reason) => reason.code === "CRITICAL_CONDITION_MISMATCH"));

  const transferred = matchConditions(
    { organism: "E. coli" },
    { organism: "S. aureus" },
    { transferredCalibration: true },
  );
  assert.equal(transferred.status, "transferred_calibration");
  assert.ok(transferred.reasons.some((reason) => reason.code === "TRANSFERRED_CRITICAL_MISMATCH"));

  const unneeded = matchConditions(
    { organism: "E. coli" },
    { organism: "E. coli" },
    { transferredCalibration: true },
  );
  assert.equal(unneeded.status, "matched");
  assert.ok(unneeded.warnings.some((warning) => warning.code === "UNNEEDED_TRANSFER_DECLARATION"));

  const unknown = matchConditions({ a: null, b: "" }, { a: 1, b: 2 });
  assert.equal(unknown.status, "unknown");
  assert.equal(unknown.reasons[0].code, "NO_COMPARABLE_CONDITIONS");
  assert.equal(unknown.warnings[0].code, "UNKNOWN_CONDITION_FIELDS");

  const missingCandidate = matchConditions({ a: 1 }, {});
  assert.equal(missingCandidate.status, "unknown");
  assert.equal(missingCandidate.fields[0].reason, "candidate condition is not documented");

  const missingTarget = matchConditions({}, { a: 1 });
  assert.equal(missingTarget.status, "unknown");
  assert.equal(missingTarget.fields[0].reason, "target condition is not documented");

  const nestedMissing = matchConditions({ a: 1 }, { a: 1 }, { fields: ["a.b"] });
  assert.equal(nestedMissing.fields[0].status, "unknown");

  const tolerant = matchConditions(
    { temperature: 37 },
    { temperature: 37.2 },
    { fields: ["temperature"], criticalFields: ["temperature"], comparators: { temperature: (a, b) => Math.abs(a - b) < 0.5 } },
  );
  assert.equal(tolerant.status, "matched");
});

test("residualForObservation handles exact, censored and malformed observations", () => {
  expectCode(() => residualForObservation({}, Number.NaN), "INVALID_NUMBER");
  expectCode(() => residualForObservation(null, 1), "INVALID_OBSERVATION");
  expectCode(() => residualForObservation([], 1), "INVALID_OBSERVATION");
  expectCode(() => residualForObservation({}, 1), "INVALID_NUMBER");

  const exact = residualForObservation({ id: "o1", independentUnitId: "u1", value: 5 }, 4);
  assert.equal(exact.kind, "point");
  assert.equal(exact.residual, 1);
  assert.equal(exact.observationId, "o1");
  assert.equal(exact.independentUnitId, "u1");

  const aliases = residualForObservation({ observedValue: 3, censoringType: "uncensored" }, 2);
  assert.equal(aliases.residual, 1);
  const observedAlias = residualForObservation({ observed: 3, censorType: "observed" }, 2);
  assert.equal(observedAlias.residual, 1);
  const logAlias = residualForObservation({ log10Value: 3, censoring: "none" }, 2);
  assert.equal(logAlias.residual, 1);
  const logAlias2 = residualForObservation({ observedLog10: 3, censoring: { type: "exact", value: 3 } }, 2);
  assert.equal(logAlias2.residual, 1);

  const left = residualForObservation({ censoring: "left", censoringBounds: { upper: 2 } }, 1, { sigma: 0.5 });
  assert.equal(left.kind, "interval");
  assert.equal(left.residualInterval.upper, 1);
  assert.equal(left.residualInterval.lower, -Infinity);
  assert.equal(typeof left.logLikelihoodContribution, "number");

  const leftAlias = residualForObservation({ censoring: "left-censored", limit: 2 }, 1);
  assert.equal(leftAlias.residualInterval.upper, 1);
  const leftBelow = residualForObservation({ censoring: "below", upperBound: 2 }, 1);
  assert.equal(leftBelow.residualInterval.upper, 1);
  const leftDescriptor = residualForObservation({ censoring: { type: "left", bounds: { upper: 2 } } }, 1);
  assert.equal(leftDescriptor.residualInterval.upper, 1);

  const right = residualForObservation({ censoring: "right", censoringBounds: { lower: 2 } }, 1);
  assert.equal(right.residualInterval.lower, 1);
  assert.equal(right.residualInterval.upper, Infinity);
  const rightAlias = residualForObservation({ censoring: "above", limit: 2 }, 1);
  assert.equal(rightAlias.residualInterval.lower, 1);
  const rightGreater = residualForObservation({ censoring: ">", lowerBound: 2 }, 1);
  assert.equal(rightGreater.residualInterval.lower, 1);

  const interval = residualForObservation({ censoring: "interval", censoringBounds: { lower: 1, upper: 3 } }, 2);
  assert.equal(interval.residualInterval.lower, -1);
  assert.equal(interval.residualInterval.upper, 1);
  const intervalAlias = residualForObservation({ censoring: "interval_censored", interval: [1, 3] }, 2);
  assert.equal(intervalAlias.residualInterval.lower, -1);
  const intervalDescriptor = residualForObservation({ censoring: { type: "interval", lowerBound: 1, upperBound: 3 } }, 2);
  assert.equal(intervalDescriptor.residualInterval.upper, 1);

  expectCode(() => residualForObservation({ censoring: "interval", censoringBounds: { lower: 3, upper: 1 } }, 2), "INVALID_INTERVAL");
  expectCode(() => residualForObservation({ censoring: "weird", value: 1 }, 2), "INVALID_CENSORING_TYPE");
  expectCode(() => residualForObservation({ censoring: "left" }, 2), "INVALID_NUMBER");
  expectCode(() => residualForObservation({ censoring: "right" }, 2), "INVALID_NUMBER");
});

test("computeResiduals validates arrays and resolves sigma sources", () => {
  expectCode(() => computeResiduals("a", []), "INVALID_ARRAY");
  expectCode(() => computeResiduals([], "a"), "INVALID_ARRAY");
  expectCode(() => computeResiduals([{ value: 1 }], []), "LENGTH_MISMATCH");

  const observations = [
    { value: 1, sigma: 0.2, independentUnitId: "u1" },
    { value: 2, independentUnitId: "u1" },
    { value: 3, independentUnitId: "u2" },
  ];
  const residuals = computeResiduals(observations, [1, 1, 1], {
    sigma: (observation, index) => (index === 1 ? 0.3 : 0.4),
  });
  assert.equal(residuals.length, 3);
  assert.equal(residuals[0].residual, 0);

  const withOptionSigma = computeResiduals(
    [{ value: 1, censoring: "left", censoringBounds: { upper: 2 } }],
    [1],
    { sigma: 0.5 },
  );
  assert.equal(typeof withOptionSigma[0].logLikelihoodContribution, "number");
});

test("canonicalJson and fingerprint helpers reject non-canonical values", async () => {
  expectCode(() => canonicalJson(undefined), "NON_JSON_VALUE", FingerprintError);
  expectCode(() => canonicalJson(Number.NaN), "NON_FINITE_NUMBER", FingerprintError);
  expectCode(() => canonicalJson(new Date()), "NON_PLAIN_OBJECT", FingerprintError);
  const cyclic = {};
  cyclic.self = cyclic;
  expectCode(() => canonicalJson(cyclic), "CYCLIC_VALUE", FingerprintError);
  const sparse = [1, , 3];
  expectCode(() => canonicalJson(sparse), "SPARSE_ARRAY", FingerprintError);
  const unsafe = JSON.parse('{"__proto__": 1}');
  expectCode(() => canonicalJson(unsafe), "UNSAFE_OBJECT_KEY", FingerprintError);

  assert.equal(canonicalJson(null), "null");
  assert.equal(canonicalJson([2, 1]), "[2,1]");
  assert.equal(canonicalJson({ b: 1, a: 2 }), '{"a":2,"b":1}');

  expectCode(() => sha256HexFallback(1), "INVALID_HASH_INPUT", FingerprintError);
  await assert.rejects(sha256Hex(1), (error) => error instanceof FingerprintError && error.code === "INVALID_HASH_INPUT");

  const expected = "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a";
  assert.equal(sha256HexFallback("{}"), expected);
  assert.equal(await sha256Hex("{}", { forceFallback: true }), expected);
  assert.equal(await sha256Hex("{}"), expected);
  assert.equal(await fingerprintJson({ b: 1, a: 2 }), await fingerprintJson({ a: 2, b: 1 }));

  const descriptor = Object.getOwnPropertyDescriptor(globalThis, "crypto");
  if (descriptor?.configurable) {
    try {
      Object.defineProperty(globalThis, "crypto", {
        configurable: true,
        value: { subtle: { digest: async () => { throw new Error("restricted"); } } },
      });
      assert.equal(await sha256Hex("{}"), expected);
    } finally {
      Object.defineProperty(globalThis, "crypto", descriptor);
    }
  }

  await assert.rejects(fingerprintSplit(null), (error) => error instanceof FingerprintError && error.code === "INVALID_SPLIT");
  await assert.rejects(fingerprintSplit([]), (error) => error instanceof FingerprintError && error.code === "INVALID_SPLIT");
  const split = { a: 1, splitFingerprint: "ignored" };
  assert.equal(await fingerprintSplit(split), await fingerprintJson({ a: 1 }));
});

test("random helpers validate seeds and substream parts", () => {
  expectCode(() => splitmix32(-1), "INVALID_UINT32_SEED");
  expectCode(() => splitmix32(1.5), "INVALID_UINT32_SEED");
  expectCode(() => createRandom(0x1_0000_0000), "INVALID_UINT32_SEED");
  expectCode(() => deriveSeed(-1, "a"), "INVALID_UINT32_SEED");
  expectCode(() => deriveSeed(1, 1.5), "INVALID_SUBSTREAM_PART");
  expectCode(() => deriveSeed(1, Symbol("x")), "INVALID_SUBSTREAM_PART");
  expectCode(() => normalizeSeed("1"), "INVALID_UINT32_SEED");

  assert.equal(normalizeSeed(42), 42);
  assert.equal(splitmix32(0).state, 0x9e3779b9);
  const rng = createRandom(123);
  assert.equal(rng.algorithm, "xoshiro128ss-splitmix32-v1");
  assert.equal(rng.seed, 123);
  const a = rng.next();
  const b = rng.nextOpen();
  assert.ok(a >= 0 && a < 1);
  assert.ok(b > 0 && b <= 1);
  assert.equal(typeof rng.nextUint32(), "number");
  assert.equal(typeof rng.uint32(), "number");
  assert.equal(typeof rng.random(), "number");
  assert.equal(rng.substream("x").seed, deriveSeed(123, "x"));

  const parts = ["s", 7, true, false, null, 0x1_0000_0000];
  assert.equal(deriveSeed(9, ...parts), deriveSeed(9, ...parts));
  assert.notEqual(deriveSeed(9, "a"), deriveSeed(9, "b"));
  assert.equal(createSubstream(5, "a").nextUint32(), randomUint32At(5, "a"));
  assert.equal(createSubstream(5, "a").next(), randomAt(5, "a"));
});

test("calculateMetrics validates inputs and baseline declarations", () => {
  expectCode(() => calculateMetrics(null, []), "INVALID_OPTIONS");
  expectCode(() => calculateMetrics([], []), "INVALID_OBSERVATIONS");
  expectCode(() => calculateMetrics([1], []), "LENGTH_MISMATCH");
  expectCode(() => calculateMetrics([{ value: 1 }], [1]), "INDEPENDENT_UNIT_REQUIRED");
  expectCode(() => calculateMetrics([{ value: 1, independentUnitId: "u" }], [1], { baseline: "x" }), "INVALID_BASELINE");
  expectCode(() => calculateMetrics([{ value: 1, independentUnitId: "u" }], [1], { baseline: [] }), "BASELINE_DECLARATION_REQUIRED");
  expectCode(() => calculateMetrics([{ value: 1, independentUnitId: "u" }], [1], { baseline: { predictions: [1] } }), "BASELINE_DECLARATION_REQUIRED");
  expectCode(() => calculateMetrics([{ value: 1, independentUnitId: "u" }], [1], { baselinePredictions: [1] }), "BASELINE_DECLARATION_REQUIRED");
  expectCode(() => calculateMetrics([{ value: 1, independentUnitId: "u" }], [1], {
    baseline: { id: "b", predictions: [1], predeclared: false },
  }), "BASELINE_NOT_PREDECLARED");
  expectCode(() => calculateMetrics([{ value: 1, independentUnitId: "u" }], [1], {
    baseline: { id: "b", predictions: [1, 2] },
  }), "BASELINE_LENGTH_MISMATCH");

  const observations = [
    { value: 1, independentUnitId: "u1" },
    { value: 2, independentUnitId: "u1" },
    { value: 3, independentUnitId: "u2" },
  ];
  const result = calculateMetrics(observations, [1, 1, 1], {
    baseline: { name: "naive", predictions: [2, 2, 2] },
  });
  assert.equal(result.observationCount, 3);
  assert.equal(result.independentUnitCount, 2);
  assert.equal(result.baselineComparison.baselineId, "naive");
  assert.equal(result.baselineComparison.predeclared, true);
  assert.ok(Math.abs(result.baselineComparison.delta.mae - 1 / 3) < 1e-12);

  const viaBaselinePredictions = calculateMetrics(observations, [1, 1, 1], {
    baselineId: "declared",
    baselinePredictions: [1, 1, 1],
  });
  assert.equal(viaBaselinePredictions.baselineComparison.baselineId, "declared");

  const viaLabel = calculateMetrics(observations, [1, 1, 1], {
    baseline: { label: "labelled", predictions: [1, 1, 1] },
  });
  assert.equal(viaLabel.baselineComparison.baselineId, "labelled");

  const objectForm = calculateMetrics({
    observations,
    predictions: [1, 1, 1],
    independentUnitId: (observation) => observation.independentUnitId,
  });
  assert.equal(objectForm.observationCount, 3);
});

test("assessCapability covers levels, aliases and warnings", () => {
  expectCode(() => assessCapability(null), "INVALID_CAPABILITY_INPUT", CapabilityAssessmentError);
  expectCode(() => assessCapability([]), "INVALID_CAPABILITY_INPUT", CapabilityAssessmentError);
  expectCode(() => assessCapability({ runId: 5 }), "INVALID_RUN_ID", CapabilityAssessmentError);
  expectCode(() => assessCapability({ uncertainty: [] }), "INVALID_CAPABILITY_INPUT", CapabilityAssessmentError);
  expectCode(() => assessCapability({ assumptions: [1] }), "INVALID_ASSUMPTIONS", CapabilityAssessmentError);
  expectCode(() => assessCapability({ uncertainty: { assumptions: [""] } }), "INVALID_ASSUMPTIONS", CapabilityAssessmentError);
  expectCode(() => assessCapability({ sensitivity: { assumptions: "x" } }), "INVALID_ASSUMPTIONS", CapabilityAssessmentError);

  const l1 = assessCapability({});
  assert.equal(l1.level, "L1");
  assert.ok(l1.warnings.some((warning) => warning.code === "MISSING_RUN_ID"));

  const l2 = assessCapability({
    runId: "run-1",
    uncertainty: { completed: true, assumptions: ["a"] },
    sensitivityAnalysis: { completed: true, assumptions: ["b"] },
  });
  assert.equal(l2.level, "L2");

  const l3Only = assessCapability({
    dataFit: {
      completed: true,
      usesRealData: true,
      conditionDescribed: true,
      diagnostics: [{ ok: true }],
    },
  });
  assert.equal(l3Only.level, "L1");
  assert.ok(l3Only.warnings.some((warning) => warning.code === "L3_PREREQUISITE_MISSING"));

  const l4Only = assessCapability({
    validation: {
      completed: true,
      lockedValidation: true,
      leakageFree: true,
      untouched: true,
      independentUnitsDocumented: true,
      eligibleForL4: true,
      split: { splitFingerprint: "abc" },
    },
  });
  assert.equal(l4Only.level, "L1");
  assert.ok(l4Only.warnings.some((warning) => warning.code === "L4_PREREQUISITE_MISSING"));

  const l5Only = assessCapability({
    externalValidation: { completed: true, independentSource: true, datasetId: "ext-1" },
  });
  assert.equal(l5Only.level, "L1");
  assert.ok(l5Only.warnings.some((warning) => warning.code === "L5_PREREQUISITE_MISSING"));

  const leakage = assessCapability({
    validation: { completed: true, locked: true, leakageFree: false, untouched: false },
  });
  assert.ok(leakage.warnings.some((warning) => warning.code === "VALIDATION_LEAKAGE"));
  assert.ok(leakage.warnings.some((warning) => warning.code === "VALIDATION_TOUCHED"));

  const insufficient = assessCapability({
    validation: { completed: true, locked: true, leakageFree: true, untouched: true },
  });
  assert.ok(insufficient.warnings.some((warning) => warning.code === "L4_VALIDATION_EVIDENCE_INSUFFICIENT"));

  const full = assessCapability({
    runId: "run-full",
    assumptions: ["a"],
    uncertainty: { completed: true },
    sensitivity: { completed: true },
    dataFit: { completed: true, realData: true, conditionsDescribed: true, diagnostics: { completed: true } },
    validation: {
      completed: true,
      locked: true,
      leakageFree: true,
      untouched: true,
      independentUnitsDocumented: true,
      eligibleAsValidationEvidence: true,
      splitFingerprint: "abc",
    },
    externalValidation: { completed: true, independentSource: true, sourceId: "ext-1", diagnostics: [] },
  });
  assert.equal(full.level, "L5");
  assert.equal(full.gates.every((gate) => gate.passed), true);
});
