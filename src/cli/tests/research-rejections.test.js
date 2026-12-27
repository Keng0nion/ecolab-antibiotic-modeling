/**
 * The four refusals `research` makes before it touches the dataset, plus the
 * two options that only exist on the success path (--run-id and --out).
 *
 * The refusals are checked here because they are the command's contract with a
 * script: an unknown preset must not start a multi-second workflow, and the
 * error code must be specific enough to branch on. The success path is checked
 * once, with the cheapest preset, because the artifact list is the part of the
 * output no other test reads.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtemp, readFile, readdir, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const cliPath = resolve(rootPath, "bin/ecolab.js");

function runCli(args) {
  return new Promise((resolveRun, rejectRun) => {
    const started = Date.now();
    const child = spawn(process.execPath, [cliPath, ...args], { cwd: rootPath });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (chunk) => { stdout += chunk; });
    child.stderr.on("data", (chunk) => { stderr += chunk; });
    child.on("error", rejectRun);
    child.on("close", (code) => resolveRun({ code, stdout, stderr, milliseconds: Date.now() - started }));
    child.stdin.end();
  });
}

function errorOf(run) {
  assert.equal(run.code, 1, `expected exit 1, stdout was ${run.stdout.slice(0, 400)}`);
  assert.equal(run.stdout, "", "a refused command must not print a result document");
  const document = JSON.parse(run.stderr);
  assert.equal(document.kind, "ecolab.cli.error");
  return document.error;
}

test("an unknown preset is refused and the error lists the presets that exist", async () => {
  const run = await runCli(["research", "--preset", "thorough"]);
  const error = errorOf(run);
  assert.equal(error.code, "CLI_UNKNOWN_RESEARCH_PRESET");
  assert.equal(error.actual, "thorough");
  assert.match(error.message, /small or standard or precision/u);
  // The refusal happens before the workflow starts; a run of the cheapest
  // preset takes seconds, so a refusal far below that cannot have started.
  // The 5 s bound is a wall-clock robustness relaxation for loaded shared hosts.
  assert.ok(run.milliseconds < 5000, `refusal took ${run.milliseconds} ms, so the workflow may have started`);
});

test("an unknown locale is refused", async () => {
  const error = errorOf(await runCli(["research", "--locale", "fr"]));
  assert.equal(error.code, "CLI_UNKNOWN_LOCALE");
  assert.equal(error.actual, "fr");
  assert.match(error.message, /"en" or "zh-CN"/u);
});

test("a blank --run-id is refused instead of becoming an empty identifier", async () => {
  const error = errorOf(await runCli(["research", "--run-id", "   "]));
  assert.equal(error.code, "CLI_INVALID_RUN_ID");
  assert.equal(error.actual, "   ");
});

test("a seed outside the unsigned 32-bit range is refused", async () => {
  const error = errorOf(await runCli(["research", "--seed", "4294967296"]));
  assert.equal(error.code, "CLI_INVALID_SEED");
  // The CLI keeps option values as text, so the reported value is the string
  // that was typed, not a number.
  assert.equal(String(error.actual), "4294967296");
});

test("--run-id and --out are honoured, and the artifacts are the six the package needs", async () => {
  const directory = await mkdtemp(resolve(tmpdir(), "ecolab-research-out-"));
  try {
    const run = await runCli([
      "research", "--preset", "small", "--run-id", "cli-branch-probe",
      "--created-at", "2026-12-10T00:00:00.000Z", "--out", directory,
    ]);
    assert.equal(run.code, 0, run.stderr.slice(0, 2000));
    const result = JSON.parse(run.stdout);
    assert.equal(result.kind, "ecolab.cli.research");
    assert.equal(result.run.runId, "cli-branch-probe");
    assert.equal(result.run.createdAt, "2026-12-10T00:00:00.000Z");
    assert.equal(result.run.preset, "small");
    assert.deepEqual(
      result.artifacts.map(({ role }) => role).sort(),
      [
        "analysis-manifest-json",
        "methods-markdown",
        "normalized-dataset-csv",
        "predictions-residuals-metrics-csv",
        "research-dashboard-svg",
        "research-package-json",
      ],
    );
    for (const artifact of result.artifacts) {
      assert.ok(artifact.path.startsWith(`${directory}/`), artifact.path);
      const text = await readFile(artifact.path, "utf8");
      assert.equal(artifact.bytes, Buffer.byteLength(text, "utf8"), artifact.role);
    }
    // Every artifact is named after the run id, so a second run cannot silently
    // overwrite the first.
    const names = await readdir(directory);
    assert.equal(names.length, 6);
    assert.ok(names.every((name) => name.startsWith("cli-branch-probe.")), names.join(", "));
    // The package must be a replay package: contents plus declared dependencies.
    const packageText = await readFile(result.artifacts.find(({ role }) => role === "research-package-json").path, "utf8");
    const pkg = JSON.parse(packageText);
    assert.equal(Object.hasOwn(pkg, "contents"), true);
    assert.ok(pkg.replay.dependencies.length >= 2);
    const manifest = JSON.parse(await readFile(result.artifacts.find(({ role }) => role === "analysis-manifest-json").path, "utf8"));
    assert.equal(typeof manifest.schemaVersion, "string");
    assert.ok(Object.keys(manifest).length > 3);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});
