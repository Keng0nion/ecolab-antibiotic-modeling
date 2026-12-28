/**
 * R27 version-contract regression tests.
 *
 * These tests pin the release contract that existing suites only cover
 * partially: the exact check-version.js identity line, application drift in
 * package.json, alias and model identity drift, the current example's
 * scientific-result SHA-256 and provenance, the frozen 6.2.1, 6.2.2 and 6.2.3
 * example bytes, and the frozen historical examples. Application-version
 * assertions derive from package.json so a deliberate 6.2.4 upgrade keeps them
 * valid, while the 6.2.1, 6.2.2 and 6.2.3 frozen example hashes remain pinned. Only new tests live here; no
 * implementation or existing assertion is modified.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { createHash } from "node:crypto";
import { cp, mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import { canonicalJson } from "../../src/analysis/fingerprint.js";

const execute = promisify(execFile);
const rootPath = fileURLToPath(new URL("../../", import.meta.url));
const packageJson = JSON.parse(await readFile(resolve(rootPath, "package.json"), "utf8"));
const APPLICATION_VERSION = packageJson.version;
const NEXT_APPLICATION_VERSION = bumpPatch(APPLICATION_VERSION);

const ANALYSIS_VERSION = "2.2.0";
const CORE_VERSION = "2.0.0";
const MODEL_VERSION = "1.0.0";
const ANALYSIS_ENGINE_ID = "ecolab.stage4.analysis";
const ANALYSIS_IMPLEMENTATION_ID = "ecolab-research-analysis-v2";
const MODEL_ID = "ecolab.single-population.regoes-logistic";
const MODEL_IMPLEMENTATION_ID = "regoes-logistic-piecewise-analytic-v1";
const WORKFLOW_IMPLEMENTATION_ID = "ecolab-research-development-v2";
const FROZEN_621 = {
  jsonSha256: "49767b0f09d2ed7ce7505be447f269e2f9ebc92009b1a24faa6a93a535cac010",
  mdSha256: "0f97c872f5bac36d9b8552aa7085a2c22ed868ba51fbfd6ccced7ca36f9afcc0",
  scientificSha256: "0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37",
  scientificBytes: 2_479_686,
};
const FROZEN_622 = {
  jsonSha256: "b3136c3e04f510aba66ad69f799bcbd3edccdeaeb40b77ac612aa938cf1e8cfe",
  mdSha256: "fce5e989dc69b8204bdfd88d594e3549e7a99cfc659e330f85af7a07a8df9413",
  scientificSha256: "c026c4a6ad467bd97e7622fd6ae0d381c3c0706bde301a4f967923a93889c337",
  scientificBytes: 2_479_686,
};
const FROZEN_623 = {
  jsonSha256: "7c7e699986cdb5e5c5879c719767d5d94f312fd72f36769ae6cee4cb2e8b8363",
  mdSha256: "5711157be8adf0de8e174669aa1e65009305ed0152f5c20289cfef050bcd23e1",
  scientificSha256: "d4432abc133772715b75b69e69af5b3cd70c31583c4764b5b1a3bcd33bddfda2",
  scientificBytes: 2_479_686,
};
const CURRENT_EXAMPLE_EXPECTATIONS = {
  "6.2.1": {
    jsonSha256: FROZEN_621.jsonSha256,
    mdSha256: FROZEN_621.mdSha256,
    scientificSha256: FROZEN_621.scientificSha256,
    scientificBytes: FROZEN_621.scientificBytes,
  },
  "6.2.2": {
    jsonSha256: FROZEN_622.jsonSha256,
    mdSha256: FROZEN_622.mdSha256,
    scientificSha256: FROZEN_622.scientificSha256,
    scientificBytes: FROZEN_622.scientificBytes,
  },
  "6.2.3": {
    jsonSha256: FROZEN_623.jsonSha256,
    mdSha256: FROZEN_623.mdSha256,
    scientificSha256: FROZEN_623.scientificSha256,
    scientificBytes: FROZEN_623.scientificBytes,
  },
  "6.2.4": {
    jsonSha256: "b9d18ab155f5c3237e877b03067660437bb72b39b55925e1f7b343c3b33168d2",
    mdSha256: "b1b055e077a7b6f70a272842ddbe5282050f8240d20fd60e5e539bdb0f1ccfac",
    scientificSha256: "a9ce96f4cb05be792067a76e24eca0db3340fc73bc8964e3c458235659d5fd0f",
    scientificBytes: 2_479_686,
  },
};
const HISTORICAL_EXAMPLES = [
  ["data/examples/ecolab-stage5-small-research-5.0.0.json", "5.0.0", "f3365e5c616597c042aa87eb76040b620955f4ea9e8865c77b83e5245acc41b8"],
  ["data/examples/ecolab-stage5-small-research-5.0.0.md", "5.0.0", "05ca4c25a2327f81119ee7af609d2536c1ec7072f35a4532f32319406f416bbd"],
  ["data/examples/ecolab-stage6-research-6.0.0.json", "6.0.0", "f5929dae8d22c9b6bc6839abb19d5e92dfa458566e9dd31cb2f82175e5c1d41f"],
  ["data/examples/ecolab-stage6-research-6.0.0.md", "6.0.0", "2b451d5bd26add57098e0a6a7eabcc2a531bd945b710dd104b735a12efec1527"],
  ["data/examples/ecolab-stage6-research-6.1.0.json", "6.1.0", "f13ebd587b36d3820a28da3ba5e623418f450f488a3066f945dde0d7ecb149b8"],
  ["data/examples/ecolab-stage6-research-6.1.0.md", "6.1.0", "7ec7127cb2df9fc8a658a4824cf48fee1739f0d93a83081ef3312502b3796bcd"],
  ["data/examples/ecolab-stage6-research-6.2.0.json", "6.2.0", "4648e4ce83fa1d9d22a25a7e85c16bd787c9f040fe60f81591fd47056ce29d7d"],
  ["data/examples/ecolab-stage6-research-6.2.0.md", "6.2.0", "833a081630135c14f02b41f662778b8c8520383d2401814ebed2f68822ba4811"],
];
const HISTORICAL_EXAMPLES_622 = [
  ...HISTORICAL_EXAMPLES,
  ["data/examples/ecolab-stage6-research-6.2.1.json", "6.2.1", FROZEN_621.jsonSha256],
  ["data/examples/ecolab-stage6-research-6.2.1.md", "6.2.1", FROZEN_621.mdSha256],
];
const CURRENT_HISTORICAL_EXAMPLES = [
  ...HISTORICAL_EXAMPLES_622,
  ["data/examples/ecolab-stage6-research-6.2.2.json", "6.2.2", FROZEN_622.jsonSha256],
  ["data/examples/ecolab-stage6-research-6.2.2.md", "6.2.2", FROZEN_622.mdSha256],
];
const HISTORICAL_EXAMPLES_623 = [
  ...CURRENT_HISTORICAL_EXAMPLES,
  ["data/examples/ecolab-stage6-research-6.2.3.json", "6.2.3", FROZEN_623.jsonSha256],
  ["data/examples/ecolab-stage6-research-6.2.3.md", "6.2.3", FROZEN_623.mdSha256],
];
const VERSION_FIXTURE_FILES = [
  "package.json",
  "scripts/check-version.js",
  "src/app/version.js",
  "src/analysis/version.js",
  "src/model/version.js",
  "data/registry/model-definitions.json",
];

function bumpPatch(version) {
  const match = /^(\d+)\.(\d+)\.(\d+)$/u.exec(version);
  assert.ok(match, `Unsupported application version: ${version}`);
  return `${match[1]}.${match[2]}.${Number(match[3]) + 1}`;
}

function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/gu, "\\$&");
}

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

function historicalEntry([path, artifactVersion, hash]) {
  return { path, artifactVersion, sha256: hash, status: "frozen_historical_record_not_regenerated" };
}

async function createVersionFixture(t) {
  const fixturePath = await mkdtemp(resolve(tmpdir(), "ecolab-r27-version-"));
  t.after(() => rm(fixturePath, { recursive: true, force: true }));
  await Promise.all(VERSION_FIXTURE_FILES.map(async (path) => {
    await mkdir(dirname(resolve(fixturePath, path)), { recursive: true });
    await cp(resolve(rootPath, path), resolve(fixturePath, path));
  }));
  return fixturePath;
}

async function withMutations(fixturePath, mutations, run) {
  const originals = new Map();
  for (const { path, transform } of mutations) {
    const file = resolve(fixturePath, path);
    const current = await readFile(file, "utf8");
    if (!originals.has(file)) originals.set(file, current);
    const changed = transform(current);
    assert.notEqual(changed, current, `${path} mutation must change the file`);
    await writeFile(file, changed);
  }
  try {
    await run();
  } finally {
    for (const [file, text] of originals) await writeFile(file, text);
  }
}

async function expectVersionGateRejects(fixturePath, mutations, pattern) {
  await withMutations(fixturePath, mutations, async () => {
    await assert.rejects(execute(process.execPath, ["scripts/check-version.js"], {
      cwd: fixturePath,
      timeout: 10_000,
    }), pattern);
  });
}

test("version gate pins the identity contract and prints the exact contract line", async () => {
  const { stdout } = await execute(process.execPath, ["scripts/check-version.js"], {
    cwd: rootPath,
    timeout: 10_000,
  });
  assert.equal(
    stdout,
    `Application version ${APPLICATION_VERSION} is consistent; package.json is authoritative. `
      + `Analysis ${ANALYSIS_VERSION} (${ANALYSIS_IMPLEMENTATION_ID}); core ${CORE_VERSION}; model ${MODEL_VERSION}.\n`,
  );

  const [packageLock, application, analysis, model, analysisIndex, modelIndex, registry, twoStageUi, killWorkflow] = await Promise.all([
    readFile(resolve(rootPath, "package-lock.json"), "utf8").then(JSON.parse),
    import("../../src/app/version.js"),
    import("../../src/analysis/version.js"),
    import("../../src/model/version.js"),
    import("../../src/analysis/index.js"),
    import("../../src/model/index.js"),
    readFile(resolve(rootPath, "data/registry/model-definitions.json"), "utf8").then(JSON.parse),
    readFile(resolve(rootPath, "src/app/research/two-stage-ui.js"), "utf8"),
    readFile(resolve(rootPath, "src/analysis/kill-workflow.js"), "utf8"),
  ]);
  assert.equal(packageJson.version, APPLICATION_VERSION);
  assert.equal(packageJson.scripts["check:version"], "node scripts/check-version.js");
  assert.equal(packageJson.scripts["audit:release"], "npm run check:version && node scripts/audit-release.js");
  assert.equal(packageLock.version, APPLICATION_VERSION);
  assert.equal(packageLock.packages[""].version, APPLICATION_VERSION);
  assert.equal(application.APPLICATION_VERSION, APPLICATION_VERSION);
  assert.equal(analysis.ANALYSIS_ENGINE_VERSION, ANALYSIS_VERSION);
  assert.equal(analysis.ANALYSIS_ENGINE_ID, ANALYSIS_ENGINE_ID);
  assert.equal(analysis.ANALYSIS_ENGINE_STABLE_ID, ANALYSIS_ENGINE_ID);
  assert.equal(analysis.ANALYSIS_STABLE_ID, ANALYSIS_ENGINE_ID);
  assert.equal(analysis.ANALYSIS_IMPLEMENTATION_ID, ANALYSIS_IMPLEMENTATION_ID);
  assert.equal(analysis.ANALYSIS_ENGINE_IMPLEMENTATION_ID, ANALYSIS_IMPLEMENTATION_ID);
  assert.equal(analysisIndex.ANALYSIS_ENGINE_VERSION, ANALYSIS_VERSION);
  assert.equal(analysisIndex.ANALYSIS_ENGINE_ID, ANALYSIS_ENGINE_ID);
  assert.equal(analysisIndex.ANALYSIS_IMPLEMENTATION_ID, ANALYSIS_IMPLEMENTATION_ID);
  assert.equal(model.ENGINE_VERSION, CORE_VERSION);
  assert.equal(model.MODEL_ID, MODEL_ID);
  assert.equal(model.IMPLEMENTATION_ID, MODEL_IMPLEMENTATION_ID);
  assert.equal(modelIndex.ENGINE_VERSION, CORE_VERSION);
  assert.equal(modelIndex.MODEL_ID, MODEL_ID);
  assert.equal(modelIndex.IMPLEMENTATION_ID, MODEL_IMPLEMENTATION_ID);
  assert.equal(registry.schemaVersion, "1.0.0");
  assert.equal(registry.records.filter(({ id }) => id === MODEL_ID).length, 1);
  const teachingModel = registry.records.find(({ id }) => id === MODEL_ID);
  assert.equal(teachingModel.version, MODEL_VERSION);
  assert.equal(teachingModel.implementationId, MODEL_IMPLEMENTATION_ID);
  assert.match(twoStageUi, new RegExp(`h\\.version\\s*===\\s*'${escapeRegExp(APPLICATION_VERSION)}'`, "u"));
  assert.match(twoStageUi, new RegExp(`EcoLab ${escapeRegExp(APPLICATION_VERSION)} 本地服务已连接`, "u"));
  assert.match(twoStageUi, new RegExp(`EcoLab ${escapeRegExp(APPLICATION_VERSION)} local service connected`, "u"));
  assert.match(killWorkflow, /modelId:\s*"ecolab\.single-population\.regoes-logistic"/u);
  assert.match(killWorkflow, /modelVersion:\s*"1\.0\.0"/u);
});

test("version gate rejects application drift in package.json and the literal export", async (t) => {
  const fixturePath = await createVersionFixture(t);
  const requiredPattern = new RegExp(`Stage 6\\.2 requires application version ${escapeRegExp(APPLICATION_VERSION)}`, "u");
  const cases = [
    ["package.json bumped alone", [{ path: "package.json", transform: (text) => text.replace(`"version": "${APPLICATION_VERSION}"`, `"version": "${NEXT_APPLICATION_VERSION}"`) }], /Application version mismatch/],
    ["package.json and src/app/version.js bumped together", [
      { path: "package.json", transform: (text) => text.replace(`"version": "${APPLICATION_VERSION}"`, `"version": "${NEXT_APPLICATION_VERSION}"`) },
      { path: "src/app/version.js", transform: (text) => text.replace(`"${APPLICATION_VERSION}"`, `"${NEXT_APPLICATION_VERSION}"`) },
    ], requiredPattern],
    ["src/app/version.js bumped alone", [{ path: "src/app/version.js", transform: (text) => text.replace(`"${APPLICATION_VERSION}"`, `"${NEXT_APPLICATION_VERSION}"`) }], /Application version mismatch/],
    ["package.json invalid semver", [{ path: "package.json", transform: (text) => text.replace(`"version": "${APPLICATION_VERSION}"`, '"version": "6.2"') }], /valid semantic version/],
    ["src/app/version.js non-literal export", [{ path: "src/app/version.js", transform: (text) => text.replace(`"${APPLICATION_VERSION}"`, `"${APPLICATION_VERSION}" + ""`) }], /must export a literal APPLICATION_VERSION/],
    ["src/app/version.js renamed export", [{ path: "src/app/version.js", transform: (text) => text.replace("APPLICATION_VERSION", "APP_VERSION") }], /must export a literal APPLICATION_VERSION/],
  ];
  for (const [name, mutations, pattern] of cases) {
    await t.test(name, async () => {
      await expectVersionGateRejects(fixturePath, mutations, pattern);
    });
  }
});

test("version gate rejects analysis, core and model identity drift", async (t) => {
  const fixturePath = await createVersionFixture(t);
  const cases = [
    ["analysis patch drift", [{ path: "src/analysis/version.js", transform: (text) => text.replace(`"${ANALYSIS_VERSION}"`, '"2.2.1"') }], /analysis.*2\.2\.0/i],
    ["analysis stable alias drift", [{ path: "src/analysis/version.js", transform: (text) => text.replace("ANALYSIS_ENGINE_STABLE_ID = ANALYSIS_ENGINE_ID", 'ANALYSIS_ENGINE_STABLE_ID = "ecolab.stage6.analysis"') }], /stable analysis engine ID and aliases/],
    ["analysis stable alias drift (second alias)", [{ path: "src/analysis/version.js", transform: (text) => text.replace("ANALYSIS_STABLE_ID = ANALYSIS_ENGINE_ID", 'ANALYSIS_STABLE_ID = "ecolab.stage6.analysis"') }], /stable analysis engine ID and aliases/],
    ["analysis implementation alias drift", [{ path: "src/analysis/version.js", transform: (text) => text.replace("ANALYSIS_ENGINE_IMPLEMENTATION_ID = ANALYSIS_IMPLEMENTATION_ID", 'ANALYSIS_ENGINE_IMPLEMENTATION_ID = "ecolab-stage4-analysis-v1"') }], /implementation ecolab-research-analysis-v2 and matching aliases/],
    ["core patch drift", [{ path: "src/model/version.js", transform: (text) => text.replace(`"${CORE_VERSION}"`, '"2.0.1"') }], /core.*2\.0\.0/i],
    ["model id drift", [{ path: "src/model/version.js", transform: (text) => text.replace(`"${MODEL_ID}"`, '"ecolab.single-population.other"') }], /teaching model must remain/],
    ["model implementation drift", [{ path: "src/model/version.js", transform: (text) => text.replace(`"${MODEL_IMPLEMENTATION_ID}"`, '"regoes-logistic-piecewise-analytic-v2"') }], /teaching model must remain/],
    ["registry model version drift", [{ path: "data/registry/model-definitions.json", transform: (text) => text.replace(`"version": "${MODEL_VERSION}"`, '"version": "1.0.1"') }], /model.*1\.0\.0/i],
    ["registry model implementation drift", [{ path: "data/registry/model-definitions.json", transform: (text) => text.replace(`"implementationId": "${MODEL_IMPLEMENTATION_ID}"`, '"implementationId": "regoes-logistic-piecewise-analytic-v2"') }], /teaching model must remain/],
    ["registry teaching model missing", [{ path: "data/registry/model-definitions.json", transform: (text) => text.replace(`"id": "${MODEL_ID}"`, '"id": "ecolab.single-population.other"') }], /teaching model must remain/],
  ];
  for (const [name, mutations, pattern] of cases) {
    await t.test(name, async () => {
      await expectVersionGateRejects(fixturePath, mutations, pattern);
    });
  }
});

test("current example pins scientific SHA-256, provenance and frozen history", async () => {
  const examplePath = resolve(rootPath, `data/examples/ecolab-stage6-research-${APPLICATION_VERSION}.json`);
  const markdownPath = resolve(rootPath, `data/examples/ecolab-stage6-research-${APPLICATION_VERSION}.md`);
  const [jsonText, markdownText] = await Promise.all([
    readFile(examplePath, "utf8"),
    readFile(markdownPath, "utf8"),
  ]);
  const expected = CURRENT_EXAMPLE_EXPECTATIONS[APPLICATION_VERSION];
  if (expected) {
    assert.equal(sha256(jsonText), expected.jsonSha256);
    assert.equal(sha256(markdownText), expected.mdSha256);
  }
  assert.match(
    markdownText,
    new RegExp(`Application: \`${escapeRegExp(APPLICATION_VERSION)}\`; analysis: \`${escapeRegExp(ANALYSIS_VERSION)}\`; scientific core engine: \`${escapeRegExp(CORE_VERSION)}\`; teaching model: \`${escapeRegExp(MODEL_VERSION)}\``, "u"),
  );

  const artifact = JSON.parse(jsonText);
  assert.equal(artifact.schemaVersion, "1.0.0");
  assert.equal(artifact.kind, "ecolab-stage6-research-example");
  assert.equal(artifact.artifactVersion, APPLICATION_VERSION);
  assert.deepEqual(artifact.generatedFrom, {
    applicationVersion: APPLICATION_VERSION,
    scientificCoreVersion: CORE_VERSION,
    analysisEngineVersion: ANALYSIS_VERSION,
    analysisEngineId: ANALYSIS_ENGINE_ID,
    analysisImplementationId: ANALYSIS_IMPLEMENTATION_ID,
    workflowImplementationId: WORKFLOW_IMPLEMENTATION_ID,
    model: { id: MODEL_ID, version: MODEL_VERSION, implementationId: MODEL_IMPLEMENTATION_ID },
    dataset: {
      id: "figshare-bw25113-growth-v1",
      version: "1.0.0",
      path: "data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json",
      normalizedJsonArtifactSha256: "67b5fc2757073f92832a9c2cc575324eb91f54dd3621c3e5c2cfb335f8f03817",
      normalizedCanonicalFingerprint: "2c30ce8d5dcf43c35aeafff0b495da0e012aef6d6ed3c021acab69eaf2dfbbcc",
      observationCount: 528,
      trainingObservationCount: 352,
      developmentObservationCount: 176,
      sourceEvaluationRole: "validation",
      evaluationRole: "development_comparison",
      previouslyViewed: true,
    },
    preset: "precision",
    seed: 123456789,
    seeds: {
      algorithm: "xoshiro128ss-splitmix32-v1",
      analysis: 123456789,
      growthComparison: 574448951,
      monteCarlo: 2757129103,
      morris: 3164847285,
      optimizer: 2171745068,
      sobol: 411805874,
      sobolBootstrap: 3184534991,
    },
    runId: `ecolab-stage6-research-${APPLICATION_VERSION}`,
    createdAt: "2026-09-07T12:00:00.000Z",
  });

  const pkg = artifact.researchPackage;
  const scientific = pkg.contents.artifacts["scientific-result"];
  const canonicalScientific = canonicalJson(scientific);
  const scientificSha256 = sha256(canonicalScientific);
  const scientificBytes = Buffer.byteLength(canonicalScientific);
  if (expected) {
    assert.equal(scientificSha256, expected.scientificSha256);
    assert.equal(scientificBytes, expected.scientificBytes);
  }
  assert.deepEqual(artifact.scientificResultRef, {
    artifactId: "scientific-result",
    sha256: scientificSha256,
  });
  const inventoryEntry = pkg.artifactInventory.find(({ artifactId }) => artifactId === "scientific-result");
  assert.deepEqual(inventoryEntry, {
    artifactId: "scientific-result",
    role: "deterministic_scientific_result",
    path: "scientific-result.json",
    mediaType: "application/json",
    sha256: scientificSha256,
    byteLength: scientificBytes,
  });
  assert.ok(markdownText.includes(`canonical SHA-256: \`${scientificSha256}\``));
  assert.deepEqual(pkg.contents.analysisManifest.versions, {
    application: APPLICATION_VERSION,
    core: CORE_VERSION,
    analysis: ANALYSIS_VERSION,
    analysisEngineId: ANALYSIS_ENGINE_ID,
    analysisImplementationId: ANALYSIS_IMPLEMENTATION_ID,
  });
  assert.deepEqual(pkg.contents.analysisManifest.model, {
    id: MODEL_ID,
    version: MODEL_VERSION,
    implementationId: MODEL_IMPLEMENTATION_ID,
  });
  assert.deepEqual(pkg.contents.analysisManifest.dataset, {
    id: "figshare-bw25113-growth-v1",
    version: "1.0.0",
    normalizedDatasetFingerprint: "2c30ce8d5dcf43c35aeafff0b495da0e012aef6d6ed3c021acab69eaf2dfbbcc",
    fingerprint: "2c30ce8d5dcf43c35aeafff0b495da0e012aef6d6ed3c021acab69eaf2dfbbcc",
    hash: "2c30ce8d5dcf43c35aeafff0b495da0e012aef6d6ed3c021acab69eaf2dfbbcc",
    license: "CC-BY-4.0",
    sourceArtifactSha256: "67b5fc2757073f92832a9c2cc575324eb91f54dd3621c3e5c2cfb335f8f03817",
  });
  assert.deepEqual(pkg.contents.analysisManifest.random, {
    algorithm: "xoshiro128ss-splitmix32-v1",
    seed: 123456789,
  });
  assert.equal(pkg.contents.analysisManifest.algorithm.name, WORKFLOW_IMPLEMENTATION_ID);
  assert.equal(pkg.contents.analysisManifest.algorithm.version, ANALYSIS_VERSION);
  assert.equal(pkg.contents.analysisManifest.algorithm.settings.implementationId, WORKFLOW_IMPLEMENTATION_ID);
  assert.deepEqual(
    {
      id: pkg.contents.analysisManifest.baseParameterSet.id,
      version: pkg.contents.analysisManifest.baseParameterSet.version,
    },
    { id: "ecolab.bw25113-m9-regoes-transferred", version: "1.0.0" },
  );
  assert.deepEqual(pkg.replay.dependencies, [
    {
      id: ANALYSIS_IMPLEMENTATION_ID,
      kind: "software_implementation",
      requirement: "exact",
      version: ANALYSIS_VERSION,
      description: "Built-in analysis implementation containing this development-only workflow and direct-OD comparison.",
    },
    {
      id: MODEL_IMPLEMENTATION_ID,
      kind: "model_implementation",
      requirement: "exact",
      version: MODEL_VERSION,
      description: "Built-in model implementation for the embedded resolved snapshot; no registry resolution.",
    },
  ]);

  for (const entry of HISTORICAL_EXAMPLES_623.map(historicalEntry)) {
    assert.deepEqual(
      artifact.historicalArtifacts.find(({ path }) => path === entry.path),
      entry,
      `${entry.path} must be listed as a frozen historical artifact`,
    );
  }
  assert.equal(
    artifact.historicalArtifacts.length,
    HISTORICAL_EXAMPLES_623.length,
    "the current example must list every frozen historical artifact and nothing else",
  );
  assert.equal(
    artifact.historicalArtifacts.some(({ path }) =>
      path === `data/examples/ecolab-stage6-research-${APPLICATION_VERSION}.json`
      || path === `data/examples/ecolab-stage6-research-${APPLICATION_VERSION}.md`),
    false,
    "the current example must not list itself as historical",
  );
  for (const entry of artifact.historicalArtifacts) {
    const bytes = await readFile(resolve(rootPath, entry.path));
    assert.equal(sha256(bytes), entry.sha256, `${entry.path} must remain byte-frozen`);
    assert.equal(entry.artifactVersion, /-(\d+\.\d+\.\d+)\.(?:json|md)$/u.exec(entry.path)?.[1]);
    assert.equal(entry.status, "frozen_historical_record_not_regenerated");
  }
});

test("frozen 6.2.1 example retains its bytes and scientific SHA-256", async () => {
  const jsonPath = resolve(rootPath, "data/examples/ecolab-stage6-research-6.2.1.json");
  const markdownPath = resolve(rootPath, "data/examples/ecolab-stage6-research-6.2.1.md");
  const [jsonText, markdownText] = await Promise.all([
    readFile(jsonPath, "utf8"),
    readFile(markdownPath, "utf8"),
  ]);
  assert.equal(sha256(jsonText), FROZEN_621.jsonSha256);
  assert.equal(sha256(markdownText), FROZEN_621.mdSha256);
  const artifact = JSON.parse(jsonText);
  assert.equal(artifact.artifactVersion, "6.2.1");
  assert.equal(artifact.generatedFrom.applicationVersion, "6.2.1");
  assert.equal(artifact.generatedFrom.analysisEngineVersion, ANALYSIS_VERSION);
  assert.equal(artifact.generatedFrom.scientificCoreVersion, CORE_VERSION);
  assert.equal(artifact.generatedFrom.model.version, MODEL_VERSION);
  assert.deepEqual(artifact.scientificResultRef, {
    artifactId: "scientific-result",
    sha256: FROZEN_621.scientificSha256,
  });
  const canonicalScientific = canonicalJson(artifact.researchPackage.contents.artifacts["scientific-result"]);
  assert.equal(sha256(canonicalScientific), FROZEN_621.scientificSha256);
  assert.equal(Buffer.byteLength(canonicalScientific), FROZEN_621.scientificBytes);
  assert.ok(markdownText.includes(`canonical SHA-256: \`${FROZEN_621.scientificSha256}\``));
  assert.deepEqual(artifact.historicalArtifacts, HISTORICAL_EXAMPLES.map(historicalEntry));
});

test("frozen 6.2.2 and 6.2.3 examples retain their bytes and scientific SHA-256", async () => {
  for (const [version, frozen, historical] of [
    ["6.2.2", FROZEN_622, HISTORICAL_EXAMPLES_622],
    ["6.2.3", FROZEN_623, CURRENT_HISTORICAL_EXAMPLES],
  ]) {
    const jsonPath = resolve(rootPath, `data/examples/ecolab-stage6-research-${version}.json`);
    const markdownPath = resolve(rootPath, `data/examples/ecolab-stage6-research-${version}.md`);
    const [jsonText, markdownText] = await Promise.all([
      readFile(jsonPath, "utf8"),
      readFile(markdownPath, "utf8"),
    ]);
    assert.equal(sha256(jsonText), frozen.jsonSha256);
    assert.equal(sha256(markdownText), frozen.mdSha256);
    const artifact = JSON.parse(jsonText);
    assert.equal(artifact.artifactVersion, version);
    assert.equal(artifact.generatedFrom.applicationVersion, version);
    assert.equal(artifact.generatedFrom.analysisEngineVersion, ANALYSIS_VERSION);
    assert.equal(artifact.generatedFrom.scientificCoreVersion, CORE_VERSION);
    assert.equal(artifact.generatedFrom.model.version, MODEL_VERSION);
    assert.deepEqual(artifact.scientificResultRef, {
      artifactId: "scientific-result",
      sha256: frozen.scientificSha256,
    });
    const canonicalScientific = canonicalJson(artifact.researchPackage.contents.artifacts["scientific-result"]);
    assert.equal(sha256(canonicalScientific), frozen.scientificSha256);
    assert.equal(Buffer.byteLength(canonicalScientific), frozen.scientificBytes);
    assert.ok(markdownText.includes(`canonical SHA-256: \`${frozen.scientificSha256}\``));
    assert.deepEqual(artifact.historicalArtifacts, historical.map(historicalEntry));
  }
});
