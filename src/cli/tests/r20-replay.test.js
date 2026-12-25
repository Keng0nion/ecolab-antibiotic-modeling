/**
 * Replay inspection on a tiny synthetic package, plus the CLI refusals for a
 * missing --package, a schema-invalid package, and --execute on an inspect-only
 * package. The `??` fallbacks in replay.js (L20, L25-L31) remain unreachable
 * because validatePackage/validateManifest reject missing fields first; the
 * existing replay-inspect.test.js records the same finding.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { runReplayCommand } from "../replay.js";
import { canonicalJson, sha256HexFallback } from "../../analysis/fingerprint.js";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const cliPath = resolve(rootPath, "bin/ecolab.js");
const mainUrl = pathToFileURL(resolve(rootPath, "src/cli/main.js")).href;

async function runCliBatch(cases, { cwd = rootPath } = {}) {
  const script = `
    const { runCli } = await import(process.env.ECOLAB_MAIN_URL);
    const cases = JSON.parse(process.env.ECOLAB_CASES);
    const results = [];
    for (const args of cases) {
      let stdout = "";
      let stderr = "";
      const originalOut = process.stdout.write;
      const originalErr = process.stderr.write;
      process.stdout.write = (chunk) => { stdout += chunk; return true; };
      process.stderr.write = (chunk) => { stderr += chunk; return true; };
      let code;
      try { code = await runCli(args); } finally {
        process.stdout.write = originalOut;
        process.stderr.write = originalErr;
      }
      results.push({ args, code, stdout, stderr });
    }
    process.stdout.write(JSON.stringify(results));
  `;
  const { NODE_TEST_CONTEXT: _testContext, ...env } = process.env;
  const child = spawn(process.execPath, ["--input-type=module", "-e", script], {
    cwd,
    env: {
      ...env,
      ECOLAB_MAIN_URL: mainUrl,
      ECOLAB_CASES: JSON.stringify(cases),
      NODE_OPTIONS: "",
    },
  });
  child.stdout.setEncoding("utf8");
  child.stderr.setEncoding("utf8");
  let stdout = "";
  let stderr = "";
  child.stdout.on("data", (chunk) => { stdout += chunk; });
  child.stderr.on("data", (chunk) => { stderr += chunk; });
  const code = await new Promise((resolveClose) => child.on("close", resolveClose));
  assert.equal(code, 0, stderr);
  return JSON.parse(stdout);
}

function errorOf(result) {
  assert.equal(result.code, 1, `expected exit 1, stdout=${result.stdout.slice(0, 200)}`);
  assert.equal(result.stdout, "");
  const document = JSON.parse(result.stderr);
  assert.equal(document.kind, "ecolab.cli.error");
  assert.equal(document.schemaVersion, "1.0.0");
  return document.error;
}

async function withTempDir(t, prefix = "r20-replay-") {
  const dir = await mkdtemp(resolve(tmpdir(), prefix));
  t.after(() => rm(dir, { recursive: true, force: true }));
  return dir;
}

function tinyPackage() {
  const H = "a".repeat(64);
  const manifest = {
    schemaVersion: "1.0.0",
    kind: "ecolab.analysis-run",
    runId: "tiny-run",
    createdAt: "2026-01-01T00:00:00.000Z",
    versions: {
      application: "0.0.0",
      core: "0.0.0",
      analysis: "0.0.0",
      analysisEngineId: "x",
      analysisImplementationId: "x",
    },
    model: { id: "x", version: "x", implementationId: "x" },
    baseParameterSet: { id: "x", version: "x", resolvedParameters: {} },
    parameterOverrides: [],
    dataset: {
      id: "x",
      version: "x",
      normalizedDatasetFingerprint: H,
      fingerprint: H,
      hash: H,
      license: "x",
    },
    splitFingerprint: H,
    plan: { id: "x", analysisKind: "x", fingerprint: H },
    random: { algorithm: "x", seed: 1 },
    algorithm: { name: "legacy", bounds: {}, stopping: {} },
    failures: [],
    convergence: { converged: true },
    diagnostics: { residuals: {}, identifiability: {}, metrics: {} },
    warnings: [],
    capabilityAssessment: {},
  };
  const methods = "# tiny\n";
  const manifestText = canonicalJson(manifest);
  const entry = (artifactId, role, path, mediaType, text) => ({
    artifactId,
    role,
    path,
    mediaType,
    sha256: sha256HexFallback(text),
    byteLength: new TextEncoder().encode(text).length,
  });
  return {
    schemaVersion: "1.0.0",
    kind: "ecolab.research-package",
    packageId: "tiny-package",
    createdAt: "2026-01-01T00:00:00.000Z",
    analysisRunId: "tiny-run",
    replay: { status: "self_contained", selfContained: true, statement: "x", artifactIds: [], dependencies: [] },
    artifactInventory: [
      entry("analysis-manifest", "analysis_manifest", "analysis-manifest.json", "application/json", manifestText),
      entry("methods-summary", "methods_summary", "methods-summary.md", "text/markdown", methods),
    ],
    contents: { analysisManifest: manifest, methodsSummaryMarkdown: methods, artifacts: {} },
  };
}

test("replay without --package is a usage error", async () => {
  await assert.rejects(
    () => runReplayCommand({}),
    (error) => {
      assert.equal(error.code, "CLI_REPLAY_INPUT");
      assert.match(error.message, /replay requires --package/u);
      return true;
    },
  );
  const [result] = await runCliBatch([["replay"]]);
  const error = errorOf(result);
  assert.equal(error.code, "CLI_REPLAY_INPUT");
  assert.match(error.message, /replay requires --package/u);
});

test("replay inspects a bare and wrapped tiny package with identical inspection fields", async (t) => {
  const dir = await withTempDir(t);
  const pkg = tinyPackage();
  const barePath = resolve(dir, "bare.json");
  const wrappedPath = resolve(dir, "wrapped.json");
  await writeFile(barePath, JSON.stringify(pkg), "utf8");
  await writeFile(wrappedPath, JSON.stringify({ researchPackage: pkg }), "utf8");

  const bare = await runReplayCommand({ packagePath: barePath, reportProgress: () => {} });
  assert.equal(bare.kind, "ecolab.cli.replay");
  assert.equal(bare.schemaVersion, "1.0.0");
  assert.equal(bare.mode, "inspect");
  assert.deepEqual(bare.input, { path: barePath, stdin: false, unwrapped: false, unwrappedFrom: null });
  assert.equal(bare.inspection.status, "inspect_only");
  assert.equal(bare.inspection.replayable, false);
  assert.deepEqual(bare.inspection.reasons.map(({ code }) => code), [
    "MISSING_REPLAY_INPUT",
    "UNSUPPORTED_SOFTWARE_VERSION",
    "UNSUPPORTED_MODEL_IMPLEMENTATION",
    "UNSUPPORTED_DEPENDENCIES",
  ]);
  assert.equal(bare.inspection.packageId, "tiny-package");
  assert.equal(bare.inspection.createdAt, "2026-01-01T00:00:00.000Z");
  assert.equal(bare.inspection.runId, "tiny-run");
  assert.equal(bare.inspection.dataset.id, "x");
  assert.equal(bare.inspection.versions.application, "0.0.0");
  assert.equal(bare.inspection.selfContained, true);
  assert.deepEqual(bare.inspection.dependencies, []);
  assert.equal(bare.replay, null);

  const wrapped = await runReplayCommand({ packagePath: wrappedPath, reportProgress: () => {} });
  assert.equal(wrapped.input.unwrapped, true);
  assert.equal(wrapped.input.unwrappedFrom, "researchPackage");
  assert.equal(wrapped.input.path, wrappedPath);
  assert.deepEqual(wrapped.inspection, bare.inspection);
  assert.equal(wrapped.replay, null);

  const [bareCli, wrappedCli] = await runCliBatch([
    ["replay", "--package", barePath],
    ["replay", "--package", wrappedPath],
  ]);
  assert.equal(bareCli.code, 0, bareCli.stderr);
  const bareDocument = JSON.parse(bareCli.stdout);
  assert.equal(bareDocument.mode, "inspect");
  assert.equal(bareDocument.input.unwrapped, false);
  assert.equal(bareDocument.inspection.packageId, "tiny-package");
  assert.equal(wrappedCli.code, 0, wrappedCli.stderr);
  const wrappedDocument = JSON.parse(wrappedCli.stdout);
  assert.equal(wrappedDocument.input.unwrapped, true);
  assert.equal(wrappedDocument.input.unwrappedFrom, "researchPackage");
  assert.deepEqual(wrappedDocument.inspection, bareDocument.inspection);
});

test("replay --execute refuses a non-replayable package and keeps stdout empty", async (t) => {
  const dir = await withTempDir(t, "r20-replay-exec-");
  const barePath = resolve(dir, "bare.json");
  await writeFile(barePath, JSON.stringify(tinyPackage()), "utf8");

  await assert.rejects(
    () => runReplayCommand({ packagePath: barePath, execute: true, reportProgress: () => {} }),
    (error) => {
      assert.equal(error.code, "RESEARCH_PACKAGE_NOT_REPLAYABLE");
      assert.equal(error.path, "$.replay");
      assert.match(error.message, /Legacy package has no complete versioned replay input/u);
      return true;
    },
  );

  const [plain, withProgress] = await runCliBatch([
    ["replay", "--package", barePath, "--execute"],
    ["replay", "--package", barePath, "--execute", "--progress"],
  ]);
  const plainError = errorOf(plain);
  assert.equal(plainError.code, "RESEARCH_PACKAGE_NOT_REPLAYABLE");
  assert.equal(plainError.path, "$.replay");

  assert.equal(withProgress.code, 1);
  assert.equal(withProgress.stdout, "");
  const lines = withProgress.stderr.split("\n");
  const first = JSON.parse(lines[0]);
  const second = JSON.parse(lines[1]);
  assert.equal(first.kind, "ecolab.cli.progress");
  assert.equal(first.schemaVersion, "1.0.0");
  assert.equal(first.phase, "replay_inspect");
  assert.equal(first.completed, 0);
  assert.equal(first.total, 1);
  assert.equal(first.fraction, 0);
  assert.equal(second.kind, "ecolab.cli.progress");
  assert.equal(second.phase, "replay_inspect");
  assert.equal(second.completed, 1);
  assert.equal(second.total, 1);
  assert.equal(second.fraction, 1);
  const errorDocument = JSON.parse(lines.slice(2).join("\n"));
  assert.equal(errorDocument.kind, "ecolab.cli.error");
  assert.equal(errorDocument.schemaVersion, "1.0.0");
  assert.equal(errorDocument.error.code, "RESEARCH_PACKAGE_NOT_REPLAYABLE");
  assert.equal(errorDocument.error.path, "$.replay");
});

test("replay refuses a schema-invalid package on the CLI", async (t) => {
  const dir = await withTempDir(t, "r20-replay-bad-");
  const badPath = resolve(dir, "bad.json");
  const arrayPath = resolve(dir, "array.json");
  await writeFile(badPath, JSON.stringify({ schemaVersion: "1.0.0" }), "utf8");
  await writeFile(arrayPath, "[]", "utf8");
  const [bad, array] = await runCliBatch([
    ["replay", "--package", badPath],
    ["replay", "--package", arrayPath],
  ]);
  assert.equal(errorOf(bad).code, "RESEARCH_PACKAGE_SCHEMA");
  assert.equal(errorOf(array).code, "RESEARCH_PACKAGE_SCHEMA");
});

test("replay reads a package from stdin", async () => {
  const result = await new Promise((resolveRun, rejectRun) => {
    const child = spawn(process.execPath, [cliPath, "replay", "--package", "-"], { cwd: rootPath });
    child.stdout.setEncoding("utf8");
    child.stderr.setEncoding("utf8");
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (chunk) => { stdout += chunk; });
    child.stderr.on("data", (chunk) => { stderr += chunk; });
    child.on("error", rejectRun);
    child.on("close", (code) => resolveRun({ code, stdout, stderr }));
    child.stdin.end(JSON.stringify(tinyPackage()));
  });
  assert.equal(result.code, 0, result.stderr);
  const document = JSON.parse(result.stdout);
  assert.equal(document.mode, "inspect");
  assert.equal(document.input.stdin, true);
  assert.equal(document.input.path, null);
  assert.equal(document.input.unwrapped, false);
  assert.equal(document.input.unwrappedFrom, null);
  assert.equal(document.inspection.packageId, "tiny-package");
});
