import test from "node:test";
import assert from "node:assert/strict";
import {
  distributionBounds,
  sampleDistribution,
  validateDistribution,
} from "../distributions.js";
import {
  differentialEvolution,
  nelderMead,
  optimizeBounded,
} from "../optimizers.js";
import {
  applyParameterOverrides,
  fromTransformedValue,
  getParameterValue,
  parseParameterName,
  toTransformedValue,
  validateParameterSpace,
} from "../parameter-space.js";
import { sobolJansenSensitivity } from "../sensitivity-sobol.js";
import {
  summarizeConformalTrajectoryScores,
  summarizeGaussianMixturePredictions,
  summarizeTemporalResidualTrends,
} from "../predictive-diagnostics.js";
import {
  buildResearchPackage,
  createAnalysisManifest,
  generateMethodsSummaryMarkdown,
} from "../analysis-manifest.js";
import { lockAnalysisPlan } from "../analysis-plan.js";

function fixedRandom(value = 0.5) {
  return { next: () => value };
}

test("distribution validation covers aliases, empirical weights, and invalid inputs", () => {
  for (const value of [null, undefined, [], "fixed", 42]) {
    assert.throws(() => validateDistribution(value), { code: "INVALID_DISTRIBUTION" });
  }
  assert.throws(() => validateDistribution(Object.create(null)), { code: "INVALID_DISTRIBUTION" });
  assert.throws(() => validateDistribution({ type: "fixed", value: "x" }), { code: "INVALID_DISTRIBUTION_NUMBER" });
  assert.throws(() => validateDistribution({ type: "normal", mean: 0, standardDeviation: 0 }), { code: "INVALID_DISTRIBUTION_NUMBER" });
  assert.throws(() => validateDistribution({ type: "lognormal", logMean: 0, logStandardDeviation: -1 }), { code: "INVALID_DISTRIBUTION_NUMBER" });
  assert.throws(() => validateDistribution({ type: "beta", mean: 0 }), { code: "UNSUPPORTED_DISTRIBUTION" });
  assert.throws(() => validateDistribution({ type: 42 }), { code: "UNSUPPORTED_DISTRIBUTION" });

  assert.deepEqual(validateDistribution({ kind: "fixed", value: 2 }), { type: "fixed", value: 2 });
  assert.deepEqual(validateDistribution({ distribution: "uniform", min: 0, max: 1 }), {
    type: "uniform",
    minimum: 0,
    maximum: 1,
  });
  assert.deepEqual(validateDistribution({ type: "triangular", min: 0, mode: 0.5, max: 1 }), {
    type: "triangular",
    minimum: 0,
    mode: 0.5,
    maximum: 1,
  });
  assert.deepEqual(validateDistribution({ type: "normal", mu: 1, sd: 2 }), {
    type: "normal",
    mean: 1,
    standardDeviation: 2,
  });
  assert.deepEqual(validateDistribution({ type: "truncated_normal", mu: 0, sigma: 1, min: -1, max: 1 }), {
    type: "truncated_normal",
    mean: 0,
    standardDeviation: 1,
    minimum: -1,
    maximum: 1,
  });
  assert.deepEqual(validateDistribution({ type: "lognormal", logMu: 1, logSigma: 0.2, logBase: 10 }), {
    type: "lognormal",
    logMean: 1,
    logStandardDeviation: 0.2,
    logBase: 10,
  });
  assert.deepEqual(validateDistribution({ type: "empirical_discrete", values: [1, 2] }), {
    type: "empirical_discrete",
    values: [1, 2],
    probabilities: [0.5, 0.5],
  });
  assert.deepEqual(validateDistribution({ type: "empirical_discrete", values: [1, 3], weights: [1, 3] }), {
    type: "empirical_discrete",
    values: [1, 3],
    probabilities: [0.25, 0.75],
  });
  assert.throws(() => validateDistribution({ type: "empirical_discrete", values: [] }), { code: "INVALID_EMPIRICAL_VALUES" });
  assert.throws(() => validateDistribution({ type: "empirical_discrete", values: "x" }), { code: "INVALID_EMPIRICAL_VALUES" });
  assert.throws(
    () => validateDistribution({ type: "empirical_discrete", values: [1, 2], probabilities: [1] }),
    { code: "INVALID_EMPIRICAL_PROBABILITIES" },
  );
  assert.throws(
    () => validateDistribution({ type: "empirical_discrete", values: [1, 2], probabilities: [-1, 2] }),
    { code: "INVALID_EMPIRICAL_PROBABILITIES" },
  );
  assert.throws(
    () => validateDistribution({ type: "empirical_discrete", values: [1, 2], probabilities: [0, 0] }),
    { code: "INVALID_EMPIRICAL_PROBABILITIES" },
  );
  assert.throws(
    () => validateDistribution({ type: "uniform", minimum: 0, maximum: 1, extra: 1 }),
    { code: "UNKNOWN_DISTRIBUTION_FIELD" },
  );
  assert.throws(
    () => validateDistribution({ type: "lognormal", logMean: 0, logStandardDeviation: 1, logBase: 2 }),
    { code: "INVALID_LOG_BASE" },
  );
  assert.throws(
    () => validateDistribution({ type: "normal", mu: "x", sd: 1 }),
    { code: "INVALID_DISTRIBUTION_NUMBER" },
  );
  assert.throws(
    () => validateDistribution({ type: "normal", mean: 0, standardDeviation: "x" }),
    { code: "INVALID_DISTRIBUTION_NUMBER" },
  );
});

test("distribution sampling validates random sources and covers tail branches", () => {
  const uniform = { type: "uniform", minimum: 0, maximum: 1 };
  for (const random of [null, undefined, "x", 42]) {
    assert.throws(() => sampleDistribution(uniform, random), { code: "INVALID_RANDOM_SOURCE" });
  }
  assert.throws(() => sampleDistribution(uniform, {}), { code: "INVALID_RANDOM_SOURCE" });
  assert.throws(() => sampleDistribution(uniform, { next: 1 }), { code: "INVALID_RANDOM_SOURCE" });
  for (const value of [2, -1, NaN, "x"]) {
    assert.throws(() => sampleDistribution(uniform, { next: () => value }), { code: "INVALID_RANDOM_SOURCE" });
  }
  assert.ok(sampleDistribution(uniform, fixedRandom(1)) < 1);
  assert.equal(sampleDistribution(uniform, { random: () => 0.25 }), 0.25);
  assert.equal(sampleDistribution({ type: "fixed", value: 3 }, fixedRandom(0.5)), 3);

  const triangular = { type: "triangular", minimum: 0, mode: 1, maximum: 4 };
  assert.ok(sampleDistribution(triangular, fixedRandom(0.1)) < 1);
  assert.ok(sampleDistribution(triangular, fixedRandom(0.9)) > 1);

  const truncated = { type: "truncated_normal", mean: 0, standardDeviation: 1, minimum: -3, maximum: 3 };
  assert.ok(sampleDistribution(truncated, { nextOpen: () => 0.001, next: () => 0.5 }) < 0);
  assert.ok(sampleDistribution(truncated, { nextOpen: () => 0.999, next: () => 0.5 }) > 0);
  assert.ok(sampleDistribution(truncated, { next: () => 0.5 }) >= -3);
  assert.throws(
    () => sampleDistribution({ type: "truncated_normal", mean: 0, standardDeviation: 1, minimum: 40, maximum: 41 }, fixedRandom(0.5)),
    { code: "NUMERICALLY_DEGENERATE_TRUNCATION" },
  );

  const lognormal = { type: "lognormal", logMean: 0, logStandardDeviation: 1, logBase: 10 };
  assert.ok(sampleDistribution(lognormal, fixedRandom(0.5)) > 0);
  const empirical = { type: "empirical_discrete", values: [1, 2, 3], probabilities: [0.2, 0.3, 0.5] };
  assert.equal(sampleDistribution(empirical, fixedRandom(0.1)), 1);
  assert.equal(sampleDistribution(empirical, fixedRandom(0.4)), 2);
  assert.equal(sampleDistribution(empirical, fixedRandom(0.99)), 3);

  assert.deepEqual(distributionBounds({ type: "fixed", value: 2 }), [2, 2]);
  assert.deepEqual(distributionBounds(uniform), [0, 1]);
  assert.deepEqual(distributionBounds(empirical), [1, 3]);
  assert.equal(distributionBounds({ type: "normal", mean: 0, standardDeviation: 1 }), null);
  assert.equal(distributionBounds(lognormal), null);
});

test("optimizers validate options, bounds, candidates, and failed objectives", () => {
  for (const options of [null, undefined, {}, { objective: "x" }]) {
    assert.throws(() => differentialEvolution(options), { code: "INVALID_OPTIONS" });
    assert.throws(() => nelderMead(options), { code: "INVALID_OPTIONS" });
    assert.throws(() => optimizeBounded(options), { code: "INVALID_OPTIONS" });
  }
  const objective = (x) => (x[0] - 0.5) ** 2;
  assert.throws(() => differentialEvolution({ objective, bounds: null }), { code: "INVALID_BOUNDS" });
  assert.throws(() => differentialEvolution({ objective, bounds: "x" }), { code: "INVALID_BOUNDS" });
  assert.throws(() => differentialEvolution({ objective, bounds: [] }), { code: "INVALID_BOUNDS" });
  assert.throws(() => differentialEvolution({ objective, bounds: {} }), { code: "INVALID_BOUNDS" });
  assert.throws(() => differentialEvolution({ objective, bounds: { x: [1, 0] } }), { code: "INVALID_BOUNDS" });
  assert.throws(() => differentialEvolution({ objective, bounds: { x: [0, NaN] } }), { code: "INVALID_BOUNDS" });
  assert.throws(() => differentialEvolution({ objective, bounds: { x: {} } }), { code: "INVALID_BOUNDS" });
  assert.throws(() => differentialEvolution({ objective, bounds: [[0, 1]], populationSize: 0 }), { code: "INVALID_OPTION" });
  assert.throws(() => differentialEvolution({ objective, bounds: [[0, 1]], maxEvaluations: 1.5 }), { code: "INVALID_OPTION" });
  assert.throws(() => differentialEvolution({ objective, bounds: [[0, 1]], mutationFactor: 0 }), { code: "INVALID_OPTION" });
  assert.throws(() => differentialEvolution({ objective, bounds: [[0, 1]], crossoverRate: 1.5 }), { code: "INVALID_OPTION" });
  assert.throws(() => differentialEvolution({ objective, bounds: [[0, 1]], tolerance: 0 }), { code: "INVALID_OPTION" });
  assert.throws(() => differentialEvolution({ objective, bounds: [[0, 1]], objectiveTolerance: -1 }), { code: "INVALID_OPTION" });
  assert.throws(() => differentialEvolution({ objective, bounds: [[0, 1]], start: [1, 2] }), { code: "INVALID_CANDIDATE" });
  assert.throws(() => differentialEvolution({ objective, bounds: [[0, 1]], start: "x" }), { code: "INVALID_CANDIDATE" });
  assert.throws(() => differentialEvolution({ objective, bounds: [[0, 1]], start: [NaN] }), { code: "INVALID_CANDIDATE" });
  assert.throws(() => differentialEvolution({ objective, bounds: [[0, 1]], initialPopulation: "x" }), { code: "INVALID_CANDIDATE" });
  assert.throws(() => differentialEvolution({ objective, bounds: [[0, 1]], initialPopulation: [[0.2, 0.3]] }), { code: "INVALID_CANDIDATE" });
  assert.throws(() => optimizeBounded({ objective, bounds: [[0, 1]], restarts: 0 }), { code: "INVALID_OPTION" });

  const objectBounds = differentialEvolution({
    objective,
    bounds: { x: { lower: 0, upper: 1 } },
    populationSize: 4,
    maxEvaluations: 20,
    seed: 1,
  });
  assert.equal(objectBounds.seed, 1);
  assert.deepEqual(objectBounds.bounds, { x: [0, 1] });
  const minMaxBounds = differentialEvolution({
    objective,
    bounds: { x: { min: 0, max: 1 } },
    populationSize: 4,
    maxEvaluations: 20,
    seed: 1,
  });
  assert.deepEqual(minMaxBounds.bounds, { x: [0, 1] });

  const withInitial = differentialEvolution({
    objective,
    bounds: [[0, 1]],
    populationSize: 4,
    maxEvaluations: 20,
    seed: 1,
    initialPopulation: [[0.2], [0.8]],
  });
  assert.deepEqual(withInitial.starts.slice(0, 2), [[0.2], [0.8]]);

  const nonFinite = differentialEvolution({
    objective: () => NaN,
    bounds: [[0, 1]],
    populationSize: 4,
    maxEvaluations: 8,
    seed: 1,
  });
  assert.equal(nonFinite.bestValue, Infinity);
  assert.equal(nonFinite.converged, false);
  assert.ok(nonFinite.failedCandidates.length > 0);
  assert.equal(nonFinite.failedCandidates[0].reason, "non_finite_objective");

  const throwing = differentialEvolution({
    objective: () => {
      throw new Error("boom");
    },
    bounds: [[0, 1]],
    populationSize: 4,
    maxEvaluations: 8,
    seed: 1,
  });
  assert.equal(throwing.failedCandidates[0].reason, "objective_error");
  assert.equal(throwing.failedCandidates[0].message, "boom");

  const stringThrow = differentialEvolution({
    objective: () => {
      throw "plain";
    },
    bounds: [[0, 1]],
    populationSize: 4,
    maxEvaluations: 8,
    seed: 1,
  });
  assert.equal(stringThrow.failedCandidates[0].message, "plain");

  const stringValue = differentialEvolution({
    objective: () => "x",
    bounds: [[0, 1]],
    populationSize: 4,
    maxEvaluations: 8,
    seed: 1,
  });
  assert.equal(stringValue.failedCandidates[0].value, "string");
});

test("Nelder-Mead and bounded optimization cover defaults, budgets, and restart selection", () => {
  const objective = (x) => (x[0] - 0.5) ** 2;
  const defaultStart = nelderMead({ objective, bounds: [[0, 1]], maxEvaluations: 20, seed: 1 });
  assert.equal(defaultStart.optimizer, "nelder_mead");
  assert.equal(defaultStart.starts.length, 2);

  const exhaustedReflection = nelderMead({
    objective: () => NaN,
    bounds: [[0, 1]],
    maxEvaluations: 3,
    seed: 1,
  });
  assert.equal(exhaustedReflection.bestValue, Infinity);
  assert.equal(exhaustedReflection.converged, false);
  assert.equal(exhaustedReflection.bestParameters[0], exhaustedReflection.starts[0][0]);

  const finiteBudget = nelderMead({
    objective,
    bounds: [[0, 1]],
    maxEvaluations: 3,
    seed: 1,
  });
  assert.ok(Number.isFinite(finiteBudget.bestValue));
  assert.equal(finiteBudget.converged, false);

  const boundedDefault = optimizeBounded({
    objective,
    bounds: [[0, 1]],
    restarts: 1,
    differentialEvolution: { maxEvaluations: 20, populationSize: 4 },
    nelderMead: { maxEvaluations: 5 },
  });
  assert.equal(boundedDefault.seed, 0);
  assert.equal(boundedDefault.restarts.length, 1);

  const deWins = optimizeBounded({
    objective,
    bounds: [[0, 1]],
    restarts: 1,
    differentialEvolution: { maxEvaluations: 40, populationSize: 4, start: [0.5] },
    nelderMead: { maxEvaluations: 1 },
  });
  assert.ok(deWins.bestValue <= deWins.restarts[0].differentialEvolution.bestValue);

  const nmWins = optimizeBounded({
    objective,
    bounds: [[0, 1]],
    restarts: 1,
    differentialEvolution: { maxEvaluations: 8, populationSize: 4 },
    nelderMead: { maxEvaluations: 40 },
  });
  assert.ok(nmWins.bestValue <= nmWins.restarts[0].nelderMead.bestValue);
});

test("parameter space covers aliases, object declarations, transforms, and snapshot helpers", () => {
  assert.throws(() => validateParameterSpace(null), { code: "INVALID_PARAMETER_SPACE" });
  assert.throws(() => validateParameterSpace([]), { code: "INVALID_PARAMETER_SPACE" });
  assert.throws(() => validateParameterSpace(Object.create(null)), { code: "INVALID_PARAMETER_SPACE" });
  assert.throws(() => validateParameterSpace({ parameters: [] }), { code: "EMPTY_PARAMETER_SPACE" });
  assert.throws(() => validateParameterSpace({ parameters: {} }), { code: "EMPTY_PARAMETER_SPACE" });
  assert.throws(
    () => validateParameterSpace({ parameters: [{ name: "psiMaxLog10PerHour", lower: 1, upper: 1, rationale: "x" }] }),
    { code: "INVALID_PARAMETER_BOUNDS" },
  );
  assert.throws(
    () => validateParameterSpace({ parameters: [{ name: "psiMaxLog10PerHour", lower: 0, upper: 1, rationale: "x", transform: "sqrt" }] }),
    { code: "INVALID_PARAMETER_TRANSFORM" },
  );
  assert.throws(
    () => validateParameterSpace({ parameters: [{ name: "psiMaxLog10PerHour", lower: 0, upper: 1, rationale: "x", transform: "log" }] }),
    { code: "INVALID_PARAMETER_TRANSFORM_BOUNDS" },
  );
  assert.throws(
    () => validateParameterSpace({
      parameters: [
        { name: "psiMaxLog10PerHour", lower: 0, upper: 1, rationale: "x" },
        { name: "psiMaxLog10PerHour", lower: 0, upper: 1, rationale: "y" },
      ],
    }),
    { code: "DUPLICATE_PARAMETER" },
  );

  const alias = validateParameterSpace({
    initialStates: { seriesA: {} },
    parameters: [{ parameter: "psiMaxLog10PerHour", minimum: 0, maximum: 1, rationale: "x" }],
  });
  assert.deepEqual(alias.initialStateSeriesIds, ["seriesA"]);
  assert.equal(alias.parameters[0].name, "psiMaxLog10PerHour");
  const minMax = validateParameterSpace({
    parameters: [{ name: "psiMaxLog10PerHour", min: 0, max: 1, rationale: "x" }],
  });
  assert.deepEqual([minMax.parameters[0].lower, minMax.parameters[0].upper], [0, 1]);
  const objectForm = validateParameterSpace({
    parameters: { psiMaxLog10PerHour: { lower: 0, upper: 1, rationale: "x" } },
  });
  assert.equal(objectForm.parameters[0].name, "psiMaxLog10PerHour");

  assert.throws(
    () => parseParameterName("initialStates.seriesA.log10PopulationDensity", { initialStateSeriesIds: ["seriesA", "__proto__"] }),
    { code: "UNSAFE_OBJECT_KEY" },
  );
  assert.throws(
    () => parseParameterName("initialStates.seriesA.log10PopulationDensity", { initialStateSeriesIds: ["seriesA", "seriesA"] }),
    { code: "DUPLICATE_INITIAL_STATE" },
  );
  assert.equal(
    parseParameterName("initialStates.seriesA.log10PopulationDensity", { declaredInitialStates: { seriesA: {} } }).seriesId,
    "seriesA",
  );

  const resolved = {
    parameters: { psiMaxLog10PerHour: 0.3, drugs: { ampicillin: { zMicMgPerL: 1 } } },
    initialStates: { seriesA: { log10PopulationDensity: 6 } },
  };
  assert.equal(getParameterValue(resolved, "initialStates.seriesA.log10PopulationDensity"), 6);
  assert.equal(getParameterValue(resolved, "drugs.ampicillin.zMicMgPerL"), 1);
  assert.equal(
    applyParameterOverrides(resolved, { "drugs.ampicillin.zMicMgPerL": 2 }).parameters.drugs.ampicillin.zMicMgPerL,
    2,
  );
  assert.equal(
    applyParameterOverrides({ parameters: { psiMaxLog10PerHour: 0.3 } }, { psiMaxLog10PerHour: 0.4 }).parameters.psiMaxLog10PerHour,
    0.4,
  );
  assert.throws(
    () => applyParameterOverrides(JSON.parse('{"parameters":{"psiMaxLog10PerHour":0.3},"__proto__":{"x":1}}'), {}),
    { code: "UNSAFE_OBJECT_KEY" },
  );

  assert.throws(() => toTransformedValue(NaN, undefined), { code: "INVALID_PARAMETER_VALUE" });
  assert.throws(() => fromTransformedValue(NaN, undefined), { code: "INVALID_PARAMETER_VALUE" });
  assert.equal(toTransformedValue(10, { name: "x", transform: "log10" }), 1);
  assert.equal(fromTransformedValue(1, { name: "x", transform: "log10" }), 10);
  assert.equal(toTransformedValue(1, { name: "x", transform: "log" }), 0);
  assert.equal(fromTransformedValue(0, { name: "x", transform: "log" }), 1);
  assert.throws(() => toTransformedValue(0, { name: "x", transform: "log" }), { code: "INVALID_TRANSFORM_VALUE" });
  assert.throws(() => toTransformedValue(0, { name: "x", transform: "log10" }), { code: "INVALID_TRANSFORM_VALUE" });
});

test("Sobol sensitivity validates options, outputs, aliases, and resolved-model context", () => {
  const distribution = { x: { type: "uniform", minimum: 0, maximum: 1 } };
  const base = {
    evaluator: ({ x }) => x,
    parameterDistributions: distribution,
    sampleCount: 4,
    bootstrapReplicates: 0,
    seed: 1,
  };
  assert.throws(() => sobolJansenSensitivity(null), { code: "INVALID_SOBOL_OPTIONS" });
  assert.throws(() => sobolJansenSensitivity([]), { code: "INVALID_SOBOL_OPTIONS" });
  assert.throws(() => sobolJansenSensitivity(Object.create(null)), { code: "INVALID_SOBOL_OPTIONS" });
  assert.throws(() => sobolJansenSensitivity({ ...base, evaluator: undefined }), { code: "EVALUATOR_REQUIRED" });
  assert.throws(() => sobolJansenSensitivity({ ...base, parameterDistributions: {} }), { code: "EMPTY_DISTRIBUTIONS" });
  assert.throws(() => sobolJansenSensitivity({ ...base, sampleCount: 1 }), { code: "INVALID_SAMPLE_COUNT" });
  assert.throws(() => sobolJansenSensitivity({ ...base, sampleCount: 2.5 }), { code: "INVALID_SAMPLE_COUNT" });
  assert.throws(() => sobolJansenSensitivity({ ...base, maxEvaluations: 0 }), { code: "INVALID_EVALUATION_LIMIT" });
  assert.throws(() => sobolJansenSensitivity({ ...base, maxEvaluations: 1.5 }), { code: "INVALID_EVALUATION_LIMIT" });
  assert.throws(() => sobolJansenSensitivity({ ...base, maxEvaluations: 5 }), { code: "SOBOL_EVALUATION_LIMIT" });
  assert.throws(
    () => sobolJansenSensitivity({ ...base, evaluator: async () => 1 }),
    { code: "ASYNC_EVALUATOR_NOT_SUPPORTED" },
  );
  assert.throws(
    () => sobolJansenSensitivity({ ...base, evaluator: () => [1, NaN] }),
    { code: "INVALID_EVALUATOR_RESULT" },
  );
  assert.throws(
    () => sobolJansenSensitivity({ ...base, evaluator: () => [1, 2], outputNames: ["a"] }),
    { code: "INVALID_OUTPUT_NAMES" },
  );
  assert.throws(
    () => sobolJansenSensitivity({ ...base, evaluator: () => ({}) }),
    { code: "INVALID_EVALUATOR_RESULT" },
  );
  assert.throws(
    () => sobolJansenSensitivity({ ...base, evaluator: () => ({ a: NaN }) }),
    { code: "INVALID_EVALUATOR_RESULT" },
  );
  assert.throws(
    () => sobolJansenSensitivity({ ...base, evaluator: () => "x" }),
    { code: "INVALID_EVALUATOR_RESULT" },
  );

  const viaAliases = sobolJansenSensitivity({
    evaluate: ({ x }) => ({ b: x, a: 1 - x }),
    distributions: distribution,
    samples: 4,
    bootstrapReplicates: 0,
    seed: 1,
  });
  assert.deepEqual(viaAliases.outputNames, ["a", "b"]);
  assert.equal(viaAliases.sampleCount, 4);

  const viaParameters = sobolJansenSensitivity({
    evaluator: ({ x }) => x,
    parameters: distribution,
    n: 4,
    bootstrapReplicates: 0,
    seed: 1,
  });
  assert.equal(viaParameters.sampleCount, 4);

  const resolvedModel = {
    parameters: { psiMaxLog10PerHour: 0.3 },
    initialStates: { seriesA: { log10PopulationDensity: 6 } },
  };
  const withModel = sobolJansenSensitivity({
    evaluator: (parameters, context) => {
      assert.equal(context.resolvedModel.parameters.psiMaxLog10PerHour, parameters.psiMaxLog10PerHour);
      assert.ok(context.snapshot);
      return parameters.psiMaxLog10PerHour;
    },
    parameterDistributions: {
      psiMaxLog10PerHour: { type: "uniform", minimum: 0.1, maximum: 0.8 },
    },
    resolvedModel,
    initialStateSeriesIds: ["seriesA"],
    sampleCount: 4,
    bootstrapReplicates: 0,
    seed: 1,
  });
  assert.equal(withModel.sampleCount, 4);
});

test("predictive diagnostics validate mixture inputs and cover censoring branches", () => {
  const observations = [{ observationId: "o1", value: 0.1 }];
  const samples = [{ means: [0.1], sigmas: [0.05] }];
  assert.throws(() => summarizeGaussianMixturePredictions(), { code: "EMPTY_PREDICTIVE_OBSERVATIONS" });
  assert.throws(() => summarizeGaussianMixturePredictions({ observations: [], samples }), { code: "EMPTY_PREDICTIVE_OBSERVATIONS" });
  assert.throws(() => summarizeGaussianMixturePredictions({ observations, samples: [] }), { code: "EMPTY_PREDICTIVE_SAMPLES" });
  assert.throws(
    () => summarizeGaussianMixturePredictions({ observations, samples, intervalLevel: 1 }),
    { code: "INVALID_PREDICTIVE_INTERVAL_LEVEL" },
  );
  assert.throws(
    () => summarizeGaussianMixturePredictions({ observations: [null], samples }),
    { code: "INVALID_PREDICTIVE_OBSERVATION" },
  );
  assert.throws(
    () => summarizeGaussianMixturePredictions({ observations: [[]], samples }),
    { code: "INVALID_PREDICTIVE_OBSERVATION" },
  );
  assert.throws(
    () => summarizeGaussianMixturePredictions({ observations: [{ value: 0.1, censoring: "right" }], samples }),
    { code: "UNSUPPORTED_PREDICTIVE_CENSORING" },
  );
  assert.throws(
    () => summarizeGaussianMixturePredictions({ observations: [{ value: "x" }], samples }),
    { code: "INVALID_PREDICTIVE_NUMBER" },
  );
  assert.throws(
    () => summarizeGaussianMixturePredictions({ observations, samples: [{ means: ["x"], sigmas: [1] }] }),
    { code: "INVALID_PREDICTIVE_NUMBER" },
  );

  const noId = summarizeGaussianMixturePredictions({ observations: [{ value: 0.1 }], samples });
  assert.equal(noId.predictions[0].observationId, null);
  assert.equal(noId.predictions[0].censoring, "none");
  assert.equal(noId.predictions[0].intervalCovered, true);

  const left = summarizeGaussianMixturePredictions({
    observations: [{ observationId: "o1", value: 0.1, censoring: "left", censoringBounds: { upper: 0.2 } }],
    samples,
  });
  assert.equal(left.predictions[0].censoring, "left");
  assert.ok(left.predictions[0].censorProbability > 0);

  const extreme = summarizeGaussianMixturePredictions({
    observations: [{ observationId: "o1", value: 1e200 }],
    samples: [{ means: [0], sigmas: [1] }],
  });
  assert.equal(extreme.predictions[0].exactLogPredictiveDensity, -Infinity);
});

test("conformal trajectory and temporal residual diagnostics validate every input branch", () => {
  const scores = [{ independentUnitId: "u1", maximumAbsoluteResidual: 0.1 }];
  assert.throws(() => summarizeConformalTrajectoryScores({ scores: [] }), { code: "EMPTY_TRAJECTORY_CALIBRATION" });
  assert.throws(() => summarizeConformalTrajectoryScores({ scores: "x" }), { code: "EMPTY_TRAJECTORY_CALIBRATION" });
  assert.throws(
    () => summarizeConformalTrajectoryScores({ scores, intervalLevels: [] }),
    { code: "INVALID_PREDICTIVE_INTERVAL_LEVEL" },
  );
  assert.throws(
    () => summarizeConformalTrajectoryScores({ scores, intervalLevels: "x" }),
    { code: "INVALID_PREDICTIVE_INTERVAL_LEVEL" },
  );
  for (const bad of [null, [], {}, { independentUnitId: "" }, { independentUnitId: "  " }, { independentUnitId: 42 }]) {
    assert.throws(
      () => summarizeConformalTrajectoryScores({ scores: [bad] }),
      { code: "INVALID_CALIBRATION_UNIT" },
    );
  }
  assert.throws(
    () => summarizeConformalTrajectoryScores({ scores: [scores[0], scores[0]] }),
    { code: "DUPLICATE_CALIBRATION_UNIT" },
  );
  assert.throws(
    () => summarizeConformalTrajectoryScores({ scores, intervalLevels: [0.9, 0.9] }),
    { code: "DUPLICATE_PREDICTIVE_INTERVAL_LEVEL" },
  );

  const observation = { independentUnitId: "u1", timeHours: 1, value: 1 };
  const predictions = [1];
  assert.throws(
    () => summarizeTemporalResidualTrends({ observations: "x", predictions }),
    { code: "TEMPORAL_RESIDUAL_VECTOR_LENGTH_MISMATCH" },
  );
  assert.throws(
    () => summarizeTemporalResidualTrends({ observations: [observation], predictions: [1, 2] }),
    { code: "TEMPORAL_RESIDUAL_VECTOR_LENGTH_MISMATCH" },
  );
  assert.throws(
    () => summarizeTemporalResidualTrends({ observations: [observation], predictions, minimumExactPointCount: 2 }),
    { code: "INVALID_TEMPORAL_RESIDUAL_MINIMUM" },
  );
  assert.throws(
    () => summarizeTemporalResidualTrends({ observations: [observation], predictions, minimumExactPointCount: 2.5 }),
    { code: "INVALID_TEMPORAL_RESIDUAL_MINIMUM" },
  );
  assert.throws(
    () => summarizeTemporalResidualTrends({ observations: [observation], predictions, strongCorrelationThreshold: 0 }),
    { code: "INVALID_TEMPORAL_RESIDUAL_THRESHOLD" },
  );
  assert.throws(
    () => summarizeTemporalResidualTrends({ observations: [observation], predictions, strongCorrelationThreshold: 1.5 }),
    { code: "INVALID_TEMPORAL_RESIDUAL_THRESHOLD" },
  );
  assert.throws(
    () => summarizeTemporalResidualTrends({ observations: [null], predictions }),
    { code: "INVALID_TEMPORAL_RESIDUAL_OBSERVATION" },
  );
  assert.throws(
    () => summarizeTemporalResidualTrends({ observations: [[]], predictions }),
    { code: "INVALID_TEMPORAL_RESIDUAL_OBSERVATION" },
  );
  for (const id of [undefined, "", "  ", 42]) {
    assert.throws(
      () => summarizeTemporalResidualTrends({ observations: [{ ...observation, independentUnitId: id }], predictions }),
      { code: "INVALID_TEMPORAL_RESIDUAL_UNIT" },
    );
  }
  assert.throws(
    () => summarizeTemporalResidualTrends({ observations: [{ ...observation, censoring: "right" }], predictions }),
    { code: "UNSUPPORTED_TEMPORAL_RESIDUAL_CENSORING" },
  );
  const defaultCensoring = summarizeTemporalResidualTrends({ observations: [observation], predictions });
  assert.equal(defaultCensoring.trajectories[0].exactObservationCount, 1);
  const leftCensored = summarizeTemporalResidualTrends({
    observations: [{ ...observation, censoring: "left" }],
    predictions,
  });
  assert.equal(leftCensored.trajectories[0].leftCensoredObservationCount, 1);
});

test("analysis manifest resolves explicit references, aliases, defaults, and package aliases", async () => {
  const plan = await lockAnalysisPlan({
    schemaVersion: "1.0.0",
    kind: "analysis-plan",
    id: "plan-1",
    analysisKind: "parameter_fit_and_locked_validation",
    datasetFingerprint: "a".repeat(64),
    splitFingerprint: "b".repeat(64),
    modelRef: { id: "model", version: "1.0.0" },
    baseParameterSetRef: { id: "base", version: "1.0.0" },
    parameterSpace: {
      parameters: [{ name: "psiMaxLog10PerHour", lower: 0.1, upper: 0.8, rationale: "Range." }],
      initialStateSeriesIds: [],
    },
    randomAlgorithm: "xoshiro128ss-splitmix32-v1",
    seeds: { root: 7 },
    lockedValidation: false,
    parameters: { psiMaxLog10PerHour: 0.3 },
    errorModel: { kind: "fixed_gaussian", sigma: 0.2 },
    exclusions: [],
    metrics: ["macro_rmse"],
    validationIndependentUnitIds: ["validation-1"],
  });

  const minimal = createAnalysisManifest({
    runId: "run-1",
    createdAt: "2026-08-21T12:00:00.000Z",
    applicationVersion: "3.0.0",
    model: { id: "model", version: "1.0.0", implementationId: "impl" },
    baseParameterSet: { id: "base", version: "1.0.0" },
    resolvedParameters: { psiMaxLog10PerHour: 0.3 },
    parameterOverrides: { psiMaxLog10PerHour: 0.35 },
    overrideOrigins: { psiMaxLog10PerHour: "fit" },
    dataset: { id: "dataset-a", version: "1.2.0", normalizedDatasetFingerprint: "a".repeat(64), license: "CC-BY-4.0" },
    splitFingerprint: "b".repeat(64),
    planId: "plan-1",
    analysisKind: "parameter_fit_and_locked_validation",
    planFingerprint: "c".repeat(64),
    seed: 1,
    algorithmName: "de",
    bounds: { psiMaxLog10PerHour: [0.1, 0.8] },
    stopping: { maxEvaluations: 10 },
    convergence: { converged: true },
    residuals: {},
    identifiability: {},
    metrics: {},
    capabilityAssessment: {},
  });
  assert.equal(minimal.model.id, "model");
  assert.equal(minimal.dataset.id, "dataset-a");
  assert.equal(minimal.algorithm.name, "de");
  assert.equal(minimal.random.algorithm, "xoshiro128ss-splitmix32-v1");
  assert.equal(minimal.random.seed, 1);

  const viaAliases = createAnalysisManifest({
    analysisRunId: "run-2",
    createdAt: "2026-08-21T12:00:00.000Z",
    appVersion: "3.0.0",
    modelRef: { id: "model", version: "1.0.0", implementationId: "impl" },
    baseParameterRef: { id: "base", version: "1.0.0" },
    resolvedParameters: {},
    parameterOverrides: { psiMaxLog10PerHour: 0.35 },
    overrideOrigins: { psiMaxLog10PerHour: "fit" },
    datasetId: "dataset-b",
    datasetVersion: "1.0.0",
    datasetLicense: "CC0",
    datasetFingerprint: "d".repeat(64),
    split: { splitFingerprint: "e".repeat(64) },
    plan,
    randomness: { algorithm: "custom", seed: 9 },
    algorithm: { name: "de", bounds: {}, stopping: {} },
    convergence: true,
    capability: {},
  });
  assert.equal(viaAliases.runId, "run-2");
  assert.equal(viaAliases.dataset.id, "dataset-b");
  assert.equal(viaAliases.splitFingerprint, "e".repeat(64));
  assert.equal(viaAliases.random.algorithm, "custom");
  assert.equal(viaAliases.random.seed, 9);

  const viaPlan = createAnalysisManifest({
    runId: "run-3",
    createdAt: "2026-08-21T12:00:00.000Z",
    applicationVersion: "3.0.0",
    model: { id: "model", version: "1.0.0", implementationId: "impl" },
    baseParameterSet: { id: "base", version: "1.0.0" },
    resolvedParameters: {},
    parameterOverrides: {},
    overrideOrigins: {},
    datasetId: "dataset-c",
    datasetVersion: "1.0.0",
    datasetLicense: "CC0",
    normalizedDatasetFingerprint: "f".repeat(64),
    plan,
    algorithm: { name: "de", bounds: {}, stopping: {} },
    convergence: true,
    capability: {},
  });
  assert.equal(viaPlan.splitFingerprint, plan.splitFingerprint);
  assert.equal(viaPlan.random.algorithm, plan.randomAlgorithm);
  assert.equal(viaPlan.random.seed, 7);

  const markdown = generateMethodsSummaryMarkdown(viaPlan);
  assert.match(markdown, /f{64}/);
  const legacy = structuredClone(viaPlan);
  delete legacy.dataset.normalizedDatasetFingerprint;
  assert.match(generateMethodsSummaryMarkdown(legacy), /f{64}/);

  const pkg = buildResearchPackage({ analysisManifest: viaPlan });
  assert.equal(pkg.analysisRunId, "run-3");
  assert.equal(pkg.artifactInventory.length, 2);
});
