/**
 * R27 version-contract regression tests.
 *
 * These tests pin the Stage 6.2.1 release contract that existing suites only
 * cover partially: the exact check-version.js identity line, application
 * drift in package.json, alias and model identity drift, the current 6.2.1
 * example bytes, the scientific-result SHA-256, and the frozen historical
 * examples. Only new tests live here; no implementation or existing assertion
 * is modified.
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

const APPLICATION_VERSION = "6.2.1";
const ANALYSIS_VERSION = "2.2.0";
const CORE_VERSION = "2.0.0";
const MODEL_VERSION = "1.0.0";
const ANALYSIS_ENGINE_ID = "ecolab.stage4.analysis";
const ANALYSIS_IMPLEMENTATION_ID = "ecolab-research-analysis-v2";
const MODEL_ID = "ecolab.single-population.regoes-logistic";
const MODEL_IMPLEMENTATION_ID = "regoes-logistic-piecewise-analytic-v1";
const WORKFLOW_IMPLEMENTATION_ID = "ecolab-research-development-v2";
const SCIENTIFIC_SHA256 = "0d246a8de5dbaa668f279aebfeb21480a8c825283db268c04f2cf2d8b3f53a37";
const SCIENTIFIC_BYTES = 2_479_686;
const EXAMPLE_JSON_SHA256 = "49767b0f09d2ed7ce7505be447f269e2f9ebc92009b1a24faa6a93a535cac010";
const EXAMPLE_MD_SHA256 = "0f97c872f5bac36d9b8552aa7085a2c22ed868ba51fbfd6ccced7ca36f9afcc0";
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
const VERSION_FIXTURE_FILES = [
  "package.json",
  "scripts/check-version.js",
  "src/app/version.js",
  "src/analysis/version.js",
  "src/model/version.js",
  "data/registry/model-definitions.json",
];

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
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

test("version gate pins the 6.2.1 identity contract and prints the exact contract line", async () => {
  const { stdout } = await execute(process.execPath, ["scripts/check-version.js"], {
    cwd: rootPath,
    timeout: 10_000,
  });
  assert.equal(
    stdout,
    `Application version ${APPLICATION_VERSION} is consistent; package.json is authoritative. `
      + `Analysis ${ANALYSIS_VERSION} (${ANALYSIS_IMPLEMENTATION_ID}); core ${CORE_VERSION}; model ${MODEL_VERSION}.\n`,
  );

  const [packageJson, packageLock, application, analysis, model, analysisIndex, modelIndex, registry, twoStageUi, killWorkflow] = await Promise.all([
    readFile(resolve(rootPath, "package.json"), "utf8").then(JSON.parse),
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
  assert.match(twoStageUi, /h\.version\s*===\s*'6\.2\.1'/u);
  assert.match(twoStageUi, /EcoLab 6\.2\.1 本地服务已连接/u);
  assert.match(twoStageUi, /EcoLab 6\.2\.1 local service connected/u);
  assert.match(killWorkflow, /modelId:\s*"ecolab\.single-population\.regoes-logistic"/u);
  assert.match(killWorkflow, /modelVersion:\s*"1\.0\.0"/u);
});

test("version gate rejects application drift in package.json and the literal export", async (t) => {
  const fixturePath = await createVersionFixture(t);
  const cases = [
    ["package.json bumped alone", [{ path: "package.json", transform: (text) => text.replace(`"version": "${APPLICATION_VERSION}"`, '"version": "6.2.2"') }], /Application version mismatch/],
    ["package.json and src/app/version.js bumped together", [
      { path: "package.json", transform: (text) => text.replace(`"version": "${APPLICATION_VERSION}"`, '"version": "6.2.2"') },
      { path: "src/app/version.js", transform: (text) => text.replace(`"${APPLICATION_VERSION}"`, '"6.2.2"') },
    ], /Stage 6\.2 requires application version 6\.2\.1/],
    ["src/app/version.js bumped alone", [{ path: "src/app/version.js", transform: (text) => text.replace(`"${APPLICATION_VERSION}"`, '"6.2.2"') }], /Application version mismatch/],
    ["package.json invalid semver", [{ path: "package.json", transform: (text) => text.replace(`"version": "${APPLICATION_VERSION}"`, '"version": "6.2"') }], /valid semantic version/],
    ["src/app/version.js non-literal export", [{ path: "src/app/version.js", transform: (text) => text.replace(`"${APPLICATION_VERSION}"`, '"6.2." + "1"') }], /must export a literal APPLICATION_VERSION/],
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

test("current 6.2.1 example pins scientific SHA-256, provenance and frozen history", async () => {
  const examplePath = resolve(rootPath, `data/examples/ecolab-stage6-research-${APPLICATION_VERSION}.json`);
  const markdownPath = resolve(rootPath, `data/examples/ecolab-stage6-research-${APPLICATION_VERSION}.md`);
  const [jsonText, markdownText] = await Promise.all([
    readFile(examplePath, "utf8"),
    readFile(markdownPath, "utf8"),
  ]);
  assert.equal(sha256(jsonText), EXAMPLE_JSON_SHA256);
  assert.equal(sha256(markdownText), EXAMPLE_MD_SHA256);
  assert.match(markdownText, new RegExp(`Application: \`${APPLICATION_VERSION}\`; analysis: \`${ANALYSIS_VERSION}\`; scientific core engine: \`${CORE_VERSION}\`; teaching model: \`${MODEL_VERSION}\``, "u"));
  assert.ok(markdownText.includes(`canonical SHA-256: \`${SCIENTIFIC_SHA256}\``));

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
  assert.deepEqual(artifact.scientificResultRef, {
    artifactId: "scientific-result",
    sha256: SCIENTIFIC_SHA256,
  });

  const pkg = artifact.researchPackage;
  const scientific = pkg.contents.artifacts["scientific-result"];
  const canonicalScientific = canonicalJson(scientific);
  assert.equal(sha256(canonicalScientific), SCIENTIFIC_SHA256);
  assert.equal(Buffer.byteLength(canonicalScientific), SCIENTIFIC_BYTES);
  const inventoryEntry = pkg.artifactInventory.find(({ artifactId }) => artifactId === "scientific-result");
  assert.deepEqual(inventoryEntry, {
    artifactId: "scientific-result",
    role: "deterministic_scientific_result",
    path: "scientific-result.json",
    mediaType: "application/json",
    sha256: SCIENTIFIC_SHA256,
    byteLength: SCIENTIFIC_BYTES,
  });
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

  const expectedHistorical = HISTORICAL_EXAMPLES.map(([path, artifactVersion, hash]) => ({
    path,
    artifactVersion,
    sha256: hash,
    status: "frozen_historical_record_not_regenerated",
  }));
  assert.deepEqual(artifact.historicalArtifacts, expectedHistorical);
  for (const [path, , expectedHash] of HISTORICAL_EXAMPLES) {
    const bytes = await readFile(resolve(rootPath, path));
    assert.equal(sha256(bytes), expectedHash, `${path} must remain byte-frozen`);
  }
});
