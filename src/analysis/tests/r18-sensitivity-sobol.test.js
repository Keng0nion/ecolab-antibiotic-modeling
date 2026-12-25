import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { resolveModelFromRegistries } from "../../model.js";
import { sobolJansenSensitivity } from "../sensitivity-sobol.js";

const root = new URL("../../../", import.meta.url);

const distributions = {
  x: { type: "uniform", minimum: 0, maximum: 1 },
  y: { type: "uniform", minimum: 0, maximum: 1 },
};

function base(overrides = {}) {
  return {
    seed: 11,
    sampleCount: 4,
    bootstrapReplicates: 0,
    distributions,
    evaluator: ({ x, y }) => x + 2 * y,
    ...overrides,
  };
}

function expectCode(fn, code, ErrorType = Error) {
  assert.throws(fn, (error) => error instanceof ErrorType && error.code === code);
}

test("sobolJansenSensitivity validates options, distributions and budgets", () => {
  expectCode(() => sobolJansenSensitivity(null), "INVALID_SOBOL_OPTIONS");
  expectCode(() => sobolJansenSensitivity([]), "INVALID_SOBOL_OPTIONS");
  expectCode(() => sobolJansenSensitivity(base({ evaluator: undefined })), "EVALUATOR_REQUIRED");
  expectCode(() => sobolJansenSensitivity(base({ distributions: [] })), "INVALID_SOBOL_OPTIONS");
  expectCode(() => sobolJansenSensitivity(base({ distributions: {} })), "EMPTY_DISTRIBUTIONS");
  expectCode(() => sobolJansenSensitivity(base({ sampleCount: 1 })), "INVALID_SAMPLE_COUNT");
  expectCode(() => sobolJansenSensitivity(base({ sampleCount: 1.5 })), "INVALID_SAMPLE_COUNT");
  expectCode(() => sobolJansenSensitivity(base({ maxEvaluations: 0 })), "INVALID_EVALUATION_LIMIT");
  expectCode(() => sobolJansenSensitivity(base({ maxEvaluations: 1.5 })), "INVALID_EVALUATION_LIMIT");
  expectCode(() => sobolJansenSensitivity(base({ maxEvaluations: 3 })), "SOBOL_EVALUATION_LIMIT", RangeError);
  expectCode(() => sobolJansenSensitivity(base({ bootstrapReplicates: 1 })), "INVALID_SOBOL_BOOTSTRAP_OPTIONS");
  expectCode(() => sobolJansenSensitivity(base({ confidenceLevel: 1 })), "INVALID_SOBOL_BOOTSTRAP_OPTIONS");
  expectCode(() => sobolJansenSensitivity(base({ precisionTolerance: 0 })), "INVALID_SOBOL_BOOTSTRAP_OPTIONS");
});

test("sobolJansenSensitivity validates evaluator outputs and async callbacks", () => {
  expectCode(() => sobolJansenSensitivity(base({ evaluator: () => Number.NaN })), "INVALID_EVALUATOR_RESULT");
  expectCode(() => sobolJansenSensitivity(base({ evaluator: () => [] })), "INVALID_EVALUATOR_RESULT");
  expectCode(() => sobolJansenSensitivity(base({ evaluator: () => [1, Number.NaN] })), "INVALID_EVALUATOR_RESULT");
  expectCode(() => sobolJansenSensitivity(base({ evaluator: () => [1, 2], outputNames: ["a"] })), "INVALID_OUTPUT_NAMES");
  expectCode(() => sobolJansenSensitivity(base({ evaluator: () => ({}) })), "INVALID_EVALUATOR_RESULT");
  expectCode(() => sobolJansenSensitivity(base({ evaluator: () => ({ a: Number.NaN }) })), "INVALID_EVALUATOR_RESULT");
  expectCode(() => sobolJansenSensitivity(base({ evaluator: () => "x" })), "INVALID_EVALUATOR_RESULT");
  expectCode(() => sobolJansenSensitivity(base({ evaluator: async () => 1 })), "ASYNC_EVALUATOR_NOT_SUPPORTED");
});

test("sobolJansenSensitivity supports aliases, multi-output and resolved models", async () => {
  const scalar = sobolJansenSensitivity({
    seed: 11,
    samples: 4,
    bootstrapReplicates: 0,
    distributions,
    evaluate: ({ x, y }) => x + 2 * y,
  });
  assert.equal(scalar.outputNames[0], "value");
  assert.ok(Number.isFinite(scalar.byParameter.x.firstOrder));

  const arrayOutput = sobolJansenSensitivity(base({
    evaluator: ({ x, y }) => [x, y],
    outputNames: ["a", "b"],
  }));
  assert.deepEqual(arrayOutput.outputNames, ["a", "b"]);
  assert.ok(Number.isFinite(arrayOutput.byParameter.x.outputs.a.firstOrder));

  const objectOutput = sobolJansenSensitivity(base({
    evaluator: ({ x, y }) => ({ b: y, a: x }),
  }));
  assert.deepEqual(objectOutput.outputNames, ["a", "b"]);

  const bootstrapped = sobolJansenSensitivity(base({
    sampleCount: 6,
    bootstrapReplicates: 2,
    confidenceLevel: 0.9,
    precisionTolerance: 0.5,
    evaluator: ({ x, y }) => x + 2 * y,
  }));
  assert.equal(bootstrapped.bootstrap.replicates, 2);
  assert.ok(bootstrapped.byParameter.x.firstOrderInterval);

  const [modelRegistry, parameterRegistry, sourceRegistry] = await Promise.all([
    readFile(new URL("data/registry/model-definitions.json", root), "utf8").then(JSON.parse),
    readFile(new URL("data/registry/parameter-sets.json", root), "utf8").then(JSON.parse),
    readFile(new URL("data/registry/sources.json", root), "utf8").then(JSON.parse),
  ]);
  const resolvedModel = resolveModelFromRegistries({
    modelRegistry,
    parameterRegistry,
    sourceRegistry,
    modelRef: { id: "ecolab.single-population.regoes-logistic", version: "1.0.0" },
    parameterSetRef: { id: "ecolab.bw25113-m9-regoes-transferred", version: "1.0.0" },
  });
  const withModel = sobolJansenSensitivity({
    seed: 11,
    sampleCount: 4,
    bootstrapReplicates: 0,
    resolvedModel,
    parameterDistributions: {
      psiMaxLog10PerHour: { type: "uniform", minimum: 0.1, maximum: 0.5 },
      carryingCapacityLog10CfuPerMl: { type: "uniform", minimum: 8, maximum: 10 },
    },
    evaluator: (parameters, context) => context.resolvedModel.parameters.psiMaxLog10PerHour,
  });
  assert.ok(Number.isFinite(withModel.byParameter.psiMaxLog10PerHour.firstOrder));
});
