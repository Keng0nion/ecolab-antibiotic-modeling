/**
 * The refusal surface of the analysis manifest, and the input forms that mean
 * the same thing.
 *
 * `analysis-manifest-public.test.js` pins the happy path. Everything below is
 * the other half of the contract: every rejection code the module can raise is
 * reachable from a caller mistake, so each one is pinned by code rather than by
 * "it threw". The second half pins that the documented aliases (string origin,
 * array overrides, descriptor overrides, boolean convergence, embedded vs
 * hash-only artifacts) produce the *same* manifest, because a caller who uses
 * an alias must not get a differently-shaped audit record.
 */

import test from "node:test";
import assert from "node:assert/strict";
import {
  AnalysisManifestError,
  buildResearchPackage,
  createAnalysisManifest,
  generateMethodsSummaryMarkdown,
} from "../analysis-manifest.js";

const HEX_A = "a".repeat(64);
const HEX_B = "b".repeat(64);
const HEX_C = "c".repeat(64);

function options(overrides = {}) {
  return {
    runId: "run-1",
    createdAt: "2026-12-10T00:00:00.000Z",
    applicationVersion: "6.2.1",
    model: {
      id: "ecolab.single-population.regoes-logistic",
      version: "1.0.0",
      implementationId: "regoes-logistic-piecewise-analytic-v1",
    },
    baseParameterSet: { id: "base", version: "1.0.0" },
    resolvedParameters: { psiMaxLog10PerHour: 0.3 },
    dataset: {
      id: "dataset-a",
      version: "1.0.0",
      normalizedDatasetFingerprint: HEX_A,
      license: "CC-BY-4.0",
    },
    splitFingerprint: HEX_B,
    planId: "plan-1",
    analysisKind: "parameter_fit_and_locked_validation",
    planFingerprint: HEX_C,
    random: { algorithm: "xoshiro128ss-splitmix32-v1", seed: 42 },
    algorithm: {
      name: "differential_evolution_then_nelder_mead",
      bounds: { psiMaxLog10PerHour: [0.1, 0.8] },
      stopping: { maxEvaluations: 100 },
    },
    convergence: true,
    ...overrides,
  };
}

function manifest(overrides = {}) {
  return createAnalysisManifest(options(overrides));
}

function refusal(code, mutate) {
  assert.throws(mutate, { code }, `expected ${code}`);
}

test("every structural rejection names its own code", () => {
  refusal("INVALID_OBJECT", () => createAnalysisManifest(null));
  refusal("INVALID_STRING", () => manifest({ runId: "   " }));
  refusal("INVALID_TIMESTAMP", () => manifest({ createdAt: "not-a-date" }));
  refusal("NON_FINITE_NUMBER", () => manifest({ resolvedParameters: { x: Infinity } }));
  refusal("INVALID_FINGERPRINT", () => manifest({
    dataset: { id: "d", version: "1", normalizedDatasetFingerprint: "zz", license: "MIT" },
  }));
  refusal("INVALID_SEED", () => manifest({ random: { algorithm: "xoshiro128ss-splitmix32-v1", seed: 2 ** 32 } }));
  refusal("INVALID_SEED", () => manifest({ random: { algorithm: "xoshiro128ss-splitmix32-v1", seed: 1.5 } }));
  refusal("INVALID_FAILURES", () => manifest({ failures: "nope" }));
  refusal("INVALID_WARNINGS", () => manifest({ warnings: "nope" }));
  refusal("CONVERGENCE_STATUS_REQUIRED", () => manifest({ convergence: { evaluations: 3 } }));
  refusal("INVALID_OBJECT", () => manifest({ convergence: null }));
});

test("non-JSON values, cycles, sparse arrays, and unsafe keys are refused rather than coerced", () => {
  const cyclic = {};
  cyclic.self = cyclic;
  refusal("CYCLIC_VALUE", () => manifest({ resolvedParameters: cyclic }));

  refusal("NON_JSON_VALUE", () => manifest({ resolvedParameters: { fn: () => 1 } }));

  const sparse = [];
  sparse[2] = 1;
  refusal("SPARSE_ARRAY", () => manifest({ resolvedParameters: { list: sparse } }));

  // JSON.parse is the only way to build an own "__proto__" key; a literal would
  // set the prototype instead and never reach the guard.
  refusal("UNSAFE_OBJECT_KEY", () => manifest({
    resolvedParameters: JSON.parse('{"__proto__": 1}'),
  }));
});

test("override refusals distinguish a missing origin from a duplicate name", () => {
  refusal("INVALID_OBJECT", () => manifest({
    parameterOverrides: { psiMaxLog10PerHour: 0.35 },
    overrideOrigins: {},
  }));
  refusal("DUPLICATE_PARAMETER_OVERRIDE", () => manifest({
    parameterOverrides: [
      { name: "a", value: 1, origin: "fit" },
      { name: "a", value: 2, origin: "fit" },
    ],
    overrideOrigins: {},
  }));
  // A stringly-typed override value is a non-finite number to this validator,
  // not a bad scan value: the manifest has no scan vocabulary of its own.
  refusal("NON_FINITE_NUMBER", () => manifest({ parameterOverrides: [{ name: "a", value: "1", origin: "fit" }] }));
  refusal("UNSAFE_OBJECT_KEY", () => manifest({
    parameterOverrides: JSON.parse('{"constructor": 1}'),
    overrideOrigins: {},
  }));
});

test("override aliases produce identical manifests", () => {
  const map = manifest({
    parameterOverrides: { b: 2, a: 1 },
    overrideOrigins: { a: "fit", b: "prior" },
  });
  const list = manifest({
    parameterOverrides: [
      { name: "b", value: 2, origin: "prior" },
      { name: "a", value: 1, origin: "fit" },
    ],
    overrideOrigins: {},
  });
  const descriptors = manifest({
    parameterOverrides: {
      b: { value: 2, origin: "prior" },
      a: { value: 1, origin: "fit" },
    },
    overrideOrigins: {},
  });
  assert.deepEqual(map.parameterOverrides, list.parameterOverrides);
  assert.deepEqual(map.parameterOverrides, descriptors.parameterOverrides);
  // Sorted by name, so the audit record does not depend on key order.
  assert.deepEqual(map.parameterOverrides.map(({ name }) => name), ["a", "b"]);
  assert.equal(typeof map.parameterOverrides[0].origin, "string");
});

test("resolvedModel is a complete substitute for the explicit reference options", () => {
  const explicit = manifest();
  const resolved = createAnalysisManifest({
    runId: "run-1",
    createdAt: "2026-12-10T00:00:00.000Z",
    applicationVersion: "6.2.1",
    resolvedModel: {
      ref: {
        id: "ecolab.single-population.regoes-logistic",
        version: "1.0.0",
        implementationId: "regoes-logistic-piecewise-analytic-v1",
        parameterSetId: "base",
        parameterSetVersion: "1.0.0",
      },
      parameters: { psiMaxLog10PerHour: 0.3 },
    },
    dataset: options().dataset,
    splitFingerprint: HEX_B,
    planId: "plan-1",
    analysisKind: "parameter_fit_and_locked_validation",
    planFingerprint: HEX_C,
    random: { algorithm: "xoshiro128ss-splitmix32-v1", seed: 42 },
    algorithm: options().algorithm,
    convergence: true,
  });
  assert.deepEqual(resolved.model, explicit.model);
  assert.deepEqual(resolved.baseParameterSet, explicit.baseParameterSet);
});

test("dataset fingerprint aliases resolve in a fixed order and source bytes stay optional", () => {
  const fromHash = manifest({ dataset: { id: "d", version: "1", hash: HEX_A, license: "MIT" } });
  assert.equal(fromHash.dataset.normalizedDatasetFingerprint, HEX_A);
  assert.equal(fromHash.dataset.fingerprint, HEX_A);
  assert.equal(Object.hasOwn(fromHash.dataset, "sourceArtifactSha256"), false);

  const withBytes = manifest({
    dataset: {
      id: "d",
      version: "1",
      fingerprint: HEX_A,
      sourceContentHash: HEX_C,
      license: "MIT",
    },
  });
  assert.equal(withBytes.dataset.sourceArtifactSha256, HEX_C);

  refusal("INVALID_FINGERPRINT", () => manifest({
    dataset: { id: "d", version: "1", hash: HEX_A, sourceArtifactSha256: "not-hex", license: "MIT" },
  }));
});

test("methods summary refuses a foreign document instead of rendering it", () => {
  const value = manifest();
  refusal("INVALID_ANALYSIS_MANIFEST", () => generateMethodsSummaryMarkdown({ ...value, kind: "other" }));
  refusal("INVALID_ANALYSIS_MANIFEST", () => generateMethodsSummaryMarkdown({ ...value, schemaVersion: "9.9.9" }));
  refusal("INVALID_OBJECT", () => generateMethodsSummaryMarkdown(null));
});

test("methods summary renders the no-override and no-warning wording, and escapes table cells", () => {
  const value = manifest({ warnings: [], convergence: false });
  const text = generateMethodsSummaryMarkdown(value);
  assert.match(text, /Parameter overrides: none; the base parameter set was used unchanged\./);
  assert.match(text, /No warnings were recorded\./);
  assert.match(text, /Converged: no\./);
  assert.match(text, /Source artifact SHA-256: not supplied/);

  const hostile = manifest({
    runId: "a|b\nc",
    warnings: [{ code: "W", message: "line1\nline2|pipe" }],
  });
  const escaped = generateMethodsSummaryMarkdown(hostile);
  assert.ok(escaped.includes("`a\\|b c`"), "runId must not break the table or the line structure");
  assert.ok(escaped.includes("line1 line2\\|pipe"));
});

test("package artifacts: embedded content is hashed, hash-only artifacts are trusted and checked", () => {
  const value = manifest();
  const embedded = buildResearchPackage({
    manifest: value,
    artifacts: [{
      artifactId: "fitted",
      role: "fitted_parameter_set",
      path: "fitted.json",
      mediaType: "application/json",
      content: { psi: 0.3 },
    }, {
      artifactId: "notes",
      role: "notes",
      path: "notes.md",
      mediaType: "text/markdown",
      content: "héllo 🧫",
    }],
  });
  const notes = embedded.artifactInventory.find(({ artifactId }) => artifactId === "notes");
  // Byte length, not code-unit length: the invariant has to survive non-ASCII.
  assert.equal(notes.byteLength, Buffer.byteLength("héllo 🧫", "utf8"));
  assert.equal(embedded.contents.artifacts.notes, "héllo 🧫");

  const hashOnly = buildResearchPackage({
    manifest: value,
    artifacts: [{
      artifactId: "external",
      role: "trajectory_csv",
      fileName: "traj.csv",
      mediaType: "text/csv",
      sha256: HEX_A,
      sizeBytes: 12,
    }],
  });
  const external = hashOnly.artifactInventory.find(({ artifactId }) => artifactId === "external");
  assert.equal(external.path, "traj.csv", "fileName is the documented alias for path");
  assert.equal(external.sha256, HEX_A);
  assert.equal(external.byteLength, 12);
  assert.deepEqual(hashOnly.contents.artifacts, {});
});

test("package refusals: duplicate IDs, duplicate paths, bad sizes, and reserved names", () => {
  const value = manifest();
  const artifact = (overrides = {}) => ({
    artifactId: "x",
    role: "role",
    path: "x.json",
    mediaType: "application/json",
    content: {},
    ...overrides,
  });
  // A hash-only artifact must not carry a `content` key at all; a present-but-
  // undefined key is treated as content and fails JSON-safety instead.
  const hashOnly = ({ sha256 = HEX_A, ...overrides }) => ({
    artifactId: "x",
    role: "role",
    path: "x.json",
    mediaType: "application/json",
    sha256,
    ...overrides,
  });

  refusal("INVALID_ARTIFACTS", () => buildResearchPackage({ manifest: value, artifacts: "nope" }));
  refusal("DUPLICATE_ARTIFACT_ID", () => buildResearchPackage({
    manifest: value,
    artifacts: [artifact(), artifact({ path: "y.json" })],
  }));
  refusal("DUPLICATE_ARTIFACT_ID", () => buildResearchPackage({
    manifest: value,
    artifacts: [artifact({ artifactId: "analysis-manifest" })],
  }));
  refusal("DUPLICATE_ARTIFACT_PATH", () => buildResearchPackage({
    manifest: value,
    artifacts: [artifact({ artifactId: "a", path: "methods-summary.md" })],
  }));
  refusal("INVALID_ARTIFACT_SIZE", () => buildResearchPackage({
    manifest: value,
    artifacts: [hashOnly({ byteLength: -1 })],
  }));
  refusal("INVALID_ARTIFACT_SIZE", () => buildResearchPackage({
    manifest: value,
    artifacts: [hashOnly({})],
  }));
  refusal("INVALID_FINGERPRINT", () => buildResearchPackage({
    manifest: value,
    artifacts: [hashOnly({ sha256: "short" })],
  }));
  refusal("INVALID_TIMESTAMP", () => buildResearchPackage({ manifest: value, createdAt: "never" }));
});

test("replay declarations have three statuses and refuse contradictions", () => {
  const value = manifest();
  const artifact = {
    artifactId: "plan",
    role: "locked_analysis_plan",
    path: "plan.json",
    mediaType: "application/json",
    content: { kind: "analysis-plan" },
  };

  const selfContained = buildResearchPackage({
    manifest: value,
    artifacts: [artifact],
    replay: { selfContained: true },
  });
  assert.equal(selfContained.replay.status, "self_contained");
  assert.deepEqual(selfContained.replay.artifactIds, ["plan"]);
  assert.match(selfContained.replay.statement, /embedded in this package/);

  const declared = buildResearchPackage({
    manifest: value,
    artifacts: [artifact],
    replay: {
      selfContained: false,
      dependencies: [{ id: "engine", kind: "software", requirement: "exact", version: "1" }],
    },
  });
  assert.equal(declared.replay.status, "requires_declared_dependencies");
  assert.equal(declared.replay.dependencies[0].version, "1");

  refusal("CONFLICTING_REPLAY_STATUS", () => buildResearchPackage({
    manifest: value,
    artifacts: [artifact],
    replay: { selfContained: true, dependencies: [{ id: "engine", kind: "software", requirement: "exact" }] },
  }));
  refusal("INVALID_REPLAY_STATUS", () => buildResearchPackage({
    manifest: value,
    artifacts: [artifact],
    replay: { selfContained: "yes" },
  }));
  refusal("INVALID_REPLAY_DEPENDENCIES", () => buildResearchPackage({
    manifest: value,
    artifacts: [artifact],
    replay: { dependencies: {} },
  }));
  refusal("INVALID_REPLAY_ARTIFACTS", () => buildResearchPackage({
    manifest: value,
    artifacts: [artifact],
    replay: { artifactIds: [""] },
  }));
  refusal("REPLAY_ARTIFACT_NOT_EMBEDDED", () => buildResearchPackage({
    manifest: value,
    artifacts: [artifact],
    replay: { artifactIds: ["absent"] },
  }));
});

test("reference aliases and object forms resolve to the same manifest", () => {
  const canonical = manifest();
  const aliased = createAnalysisManifest({
    analysisRunId: "run-1",
    createdAt: "2026-12-10T00:00:00.000Z",
    appVersion: "6.2.1",
    modelRef: options().model,
    baseParameterRef: options().baseParameterSet,
    resolvedParameters: { psiMaxLog10PerHour: 0.3 },
    dataset: options().dataset,
    split: { splitFingerprint: HEX_B },
    plan: {
      planId: "plan-1",
      analysisKind: "parameter_fit_and_locked_validation",
      planFingerprint: HEX_C,
    },
    random: { algorithm: "xoshiro128ss-splitmix32-v1", seed: 42 },
    algorithm: {
      name: "differential_evolution_then_nelder_mead",
      bounds: { psiMaxLog10PerHour: [0.1, 0.8] },
      stopping: { maxEvaluations: 100 },
      settings: { restarts: 3 },
    },
    algorithmSettings: { restarts: 3 },
    convergence: true,
  });
  assert.deepEqual(aliased.model, canonical.model);
  assert.deepEqual(aliased.baseParameterSet, canonical.baseParameterSet);
  assert.equal(aliased.runId, "run-1");
  assert.equal(aliased.plan.id, "plan-1");
  assert.equal(aliased.plan.fingerprint, HEX_C);
  assert.equal(aliased.splitFingerprint, HEX_B);
  assert.deepEqual(aliased.algorithm.settings, { restarts: 3 });
});

test("null-prototype objects are plain, and a non-plain object is not", () => {
  const bare = Object.create(null);
  bare.psiMaxLog10PerHour = 0.3;
  const value = manifest({ resolvedParameters: bare });
  assert.deepEqual(value.baseParameterSet.resolvedParameters, { psiMaxLog10PerHour: 0.3 });

  refusal("NON_JSON_VALUE", () => manifest({ resolvedParameters: new Map([["a", 1]]) }));
  refusal("NON_JSON_VALUE", () => manifest({ resolvedParameters: { when: new Date(0) } }));
});

test("array overrides accept the parameter alias and fall back to the origin map", () => {
  const value = manifest({
    parameterOverrides: [{ parameter: "a", value: 1 }],
    overrideOrigins: { a: { kind: "prior" } },
  });
  assert.equal(value.parameterOverrides[0].name, "a");
  assert.deepEqual(value.parameterOverrides[0].origin, { kind: "prior" });
});

test("an object origin is rendered as canonical JSON in the overrides table", () => {
  const value = manifest({
    parameterOverrides: { psiMaxLog10PerHour: { value: 0.35, origin: { kind: "prior", source: "fit-1" } } },
    overrideOrigins: {},
  });
  const text = generateMethodsSummaryMarkdown(value);
  assert.match(text, /### Parameter overrides/u);
  assert.match(text, /\| `psiMaxLog10PerHour` \| 0\.35 \| \{"kind":"prior","source":"fit-1"\} \|/u);
});

test("an artifact id alias is accepted, and an error without a path has a null path", () => {
  const value = manifest();
  const built = buildResearchPackage({
    manifest: value,
    artifacts: [{
      id: "via-alias",
      role: "role",
      path: "alias.json",
      mediaType: "application/json",
      content: {},
    }],
  });
  assert.equal(built.artifactInventory[2].artifactId, "via-alias");

  const bare = new AnalysisManifestError("CODE", "message");
  assert.equal(bare.name, "AnalysisManifestError");
  assert.equal(bare.path, null, "an error without a path says null, not undefined");
  assert.equal(bare.actual, undefined);
  assert.equal(bare.expected, undefined);
  const located = new AnalysisManifestError("CODE", "message", { path: "$.a", actual: 1, expected: 2 });
  assert.deepEqual([located.path, located.actual, located.expected], ["$.a", 1, 2]);
});

test("package identity is derived, and explicit overrides win", () => {
  const value = manifest();
  const derived = buildResearchPackage({ manifest: value });
  assert.equal(derived.packageId, "run-1-research-package");
  assert.equal(derived.analysisRunId, "run-1");
  assert.equal(derived.createdAt, value.createdAt);
  assert.deepEqual(
    derived.artifactInventory.map(({ artifactId }) => artifactId),
    ["analysis-manifest", "methods-summary"],
  );
  assert.equal(derived.replay.status, "replay_requirements_incomplete");

  const overridden = buildResearchPackage({
    manifest: value,
    packageId: "custom",
    createdAt: "2026-12-11T00:00:00.000Z",
    methodsSummaryMarkdown: "# Custom\n",
  });
  assert.equal(overridden.packageId, "custom");
  assert.equal(overridden.createdAt, "2026-12-11T00:00:00.000Z");
  assert.equal(overridden.contents.methodsSummaryMarkdown, "# Custom\n");
  assert.equal(overridden.artifactInventory[1].byteLength, Buffer.byteLength("# Custom\n"));
  assert.equal(Object.isFrozen(overridden.contents.artifacts), true);
});
