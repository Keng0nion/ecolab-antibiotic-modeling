// R20 model contract tests: public model export surface, internal helper
// encapsulation and version/registry identity.
import test from "node:test";
import assert from "node:assert/strict";
import * as model from "../model/index.js";
import * as modelFull from "../model.js";
import * as version from "../model/version.js";
import { ScientificValidationError } from "../model/errors.js";
import {
  CANONICAL_UNITS,
  concentrationToMgPerL,
  log10PopulationToLinear,
  populationToLog10,
  timeToHours,
} from "../model/units.js";
import {
  advanceConstantExposure,
  advancePopulationAnalytically,
  evaluateRegoesNetGrowth,
  validateGrowthParameters,
} from "../model/regoes-logistic-v1.js";
import {
  normalizePiecewiseProtocol,
  normalizeSampleTimes,
} from "../model/protocol.js";
import { simulatePiecewise } from "../model/simulate-piecewise.js";
import { loadResolvedModel, readProjectJson } from "./helpers/fixtures.js";

const PUBLIC_MODEL_KEYS = [
  "CANONICAL_UNITS",
  "ENGINE_VERSION",
  "IMPLEMENTATION_ID",
  "MODEL_ID",
  "ScientificValidationError",
  "advanceConstantExposure",
  "advancePopulationAnalytically",
  "concentrationToMgPerL",
  "evaluateRegoesNetGrowth",
  "log10PopulationToLinear",
  "normalizePiecewiseProtocol",
  "normalizeSampleTimes",
  "populationToLog10",
  "simulatePiecewise",
  "timeToHours",
  "validateGrowthParameters",
];

test("index: public model surface exports expected functions and constants", () => {
  assert.deepEqual(Object.keys(model).sort(), PUBLIC_MODEL_KEYS);
  assert.equal(typeof model.ScientificValidationError, "function");
  assert.ok(Object.isFrozen(model.CANONICAL_UNITS));
  for (const name of [
    "ScientificValidationError",
    "advanceConstantExposure",
    "advancePopulationAnalytically",
    "concentrationToMgPerL",
    "evaluateRegoesNetGrowth",
    "log10PopulationToLinear",
    "normalizePiecewiseProtocol",
    "normalizeSampleTimes",
    "populationToLog10",
    "simulatePiecewise",
    "timeToHours",
    "validateGrowthParameters",
  ]) {
    assert.equal(typeof model[name], "function", name);
  }
  for (const name of ["ENGINE_VERSION", "IMPLEMENTATION_ID", "MODEL_ID"]) {
    assert.equal(typeof model[name], "string", name);
    assert.ok(model[name].length > 0, name);
  }
});

test("index: internal helpers are not leaked", () => {
  for (const name of [
    "assertPlainObject",
    "validationError",
    "segmentAtTime",
    "normalizeObservation",
    "observePopulation",
    "makeQuantity",
    "assertQuantity",
    "assertEnum",
    "deepFreeze",
    "cloneJson",
    "getAtPath",
  ]) {
    assert.equal(model[name], undefined, name);
  }
});

test("index: module identity matches direct imports and src/model.js re-exports", () => {
  assert.equal(model.ScientificValidationError, ScientificValidationError);
  assert.equal(model.CANONICAL_UNITS, CANONICAL_UNITS);
  assert.equal(model.concentrationToMgPerL, concentrationToMgPerL);
  assert.equal(model.log10PopulationToLinear, log10PopulationToLinear);
  assert.equal(model.populationToLog10, populationToLog10);
  assert.equal(model.timeToHours, timeToHours);
  assert.equal(model.advanceConstantExposure, advanceConstantExposure);
  assert.equal(model.advancePopulationAnalytically, advancePopulationAnalytically);
  assert.equal(model.evaluateRegoesNetGrowth, evaluateRegoesNetGrowth);
  assert.equal(model.validateGrowthParameters, validateGrowthParameters);
  assert.equal(model.normalizePiecewiseProtocol, normalizePiecewiseProtocol);
  assert.equal(model.normalizeSampleTimes, normalizeSampleTimes);
  assert.equal(model.simulatePiecewise, simulatePiecewise);
  assert.equal(model.ENGINE_VERSION, version.ENGINE_VERSION);
  assert.equal(model.IMPLEMENTATION_ID, version.IMPLEMENTATION_ID);
  assert.equal(model.MODEL_ID, version.MODEL_ID);

  const fullKeys = [
    ...PUBLIC_MODEL_KEYS,
    "canonicalizeJson",
    "createRunManifest",
    "findRegistryRecord",
    "resolveModel",
    "resolveModelFromRegistries",
  ].sort();
  assert.deepEqual(Object.keys(modelFull).sort(), fullKeys);
});

test("version: model identity constants are exact, semver-shaped and registry-consistent", async () => {
  assert.match(version.ENGINE_VERSION, /^\d+\.\d+\.\d+$/);
  assert.match(version.IMPLEMENTATION_ID, /^[a-z0-9-]+$/);
  assert.match(version.MODEL_ID, /^ecolab\.single-population\.regoes-logistic$/);
  for (const value of [
    version.ENGINE_VERSION,
    version.IMPLEMENTATION_ID,
    version.MODEL_ID,
  ]) {
    assert.ok(value.length > 0);
    assert.equal(value.trim(), value);
    assert.ok(!/\s/.test(value));
  }
  assert.deepEqual(Object.keys(version).sort(), [
    "ENGINE_VERSION",
    "IMPLEMENTATION_ID",
    "MODEL_ID",
  ]);

  const registry = await readProjectJson("data/registry/model-definitions.json");
  const record = registry.records.find((entry) => entry.id === version.MODEL_ID);
  assert.ok(record, "model registry record exists");
  assert.equal(record.implementationId, version.IMPLEMENTATION_ID);
  assert.equal(record.version, "1.0.0");

  const resolvedModel = await loadResolvedModel();
  assert.equal(resolvedModel.ref.id, version.MODEL_ID);
  assert.equal(resolvedModel.ref.implementationId, version.IMPLEMENTATION_ID);
  assert.equal(resolvedModel.ref.version, "1.0.0");
});
