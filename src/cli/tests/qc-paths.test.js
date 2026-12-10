/**
 * The `qc` paths the happy-path CLI test cannot reach.
 *
 * Four refusals and one side effect live behind branches that no existing test
 * walks: partial CSV metadata, an unknown --format, CSV metadata applied to a
 * JSON input, and --out. Each is something a user can hit from the terminal,
 * and each is one branch wide, so they are pinned here rather than left to the
 * per-file percentage.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const cliPath = resolve(rootPath, "bin/ecolab.js");
const bundledDatasetPath = resolve(rootPath, "data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json");

function runCli(args) {
  return new Promise((resolveRun, rejectRun) => {
    const child = spawn(process.execPath, [cliPath, ...args], { cwd: rootPath });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (chunk) => { stdout += chunk; });
    child.stderr.on("data", (chunk) => { stderr += chunk; });
    child.on("error", rejectRun);
    child.on("close", (code) => resolveRun({ code, stdout, stderr }));
    child.stdin.end();
  });
}

function errorOf(run) {
  assert.equal(run.code, 1, `expected exit 1, stdout was ${run.stdout}`);
  assert.equal(run.stdout, "", "a refused command must not print a result document");
  const document = JSON.parse(run.stderr);
  assert.equal(document.kind, "ecolab.cli.error");
  return document.error;
}

test("partial CSV metadata is refused, and the error names the flags that are missing", async () => {
  const run = await runCli(["qc", "--dataset", bundledDatasetPath, "--dataset-id", "mine"]);
  const error = errorOf(run);
  assert.equal(error.code, "CLI_CSV_METADATA_INCOMPLETE");
  assert.deepEqual(error.expected, ["datasetId", "title", "license"]);
  assert.deepEqual(error.actual, { datasetId: "mine", title: null, license: null });
  // The message has to be usable from a terminal, so it names the flags, not the
  // internal camelCase keys.
  assert.match(error.message, /--title/u);
  assert.match(error.message, /--license/u);
  assert.doesNotMatch(error.message, /--dataset-id/u);
});

test("an unknown --format is refused before the input is read", async () => {
  // The path does not exist: if the format check ran after the read, this would
  // fail with CLI_INPUT_NOT_FOUND instead, which is the distinction being pinned.
  const run = await runCli(["qc", "--dataset", resolve(rootPath, "no-such-file.json"), "--format", "xml"]);
  const error = errorOf(run);
  assert.equal(error.code, "CLI_INVALID_FORMAT");
  assert.equal(error.actual, "xml");
  assert.match(error.message, /auto, json, or csv/u);
});

test("CSV metadata on a JSON input is refused rather than silently ignored", async () => {
  const run = await runCli([
    "qc", "--dataset", bundledDatasetPath,
    "--dataset-id", "mine", "--title", "Mine", "--license", "CC0-1.0",
  ]);
  const error = errorOf(run);
  assert.equal(error.code, "CLI_CSV_METADATA_UNUSED");
  assert.equal(error.actual, "json");
  assert.match(error.message, /only to CSV imports/u);
});

test("--out writes the normalized CSV and reports the artifact it wrote", async () => {
  const directory = await mkdtemp(resolve(tmpdir(), "ecolab-qc-out-"));
  try {
    const run = await runCli(["qc", "--dataset", bundledDatasetPath, "--out", directory]);
    assert.equal(run.code, 0, run.stderr);
    const result = JSON.parse(run.stdout);
    assert.equal(result.kind, "ecolab.cli.dataset-qc");
    assert.equal(result.artifacts.length, 1);
    const [artifact] = result.artifacts;
    assert.equal(artifact.role, "normalized-dataset-csv");
    assert.ok(artifact.path.startsWith(`${directory}/`), artifact.path);
    const text = await readFile(artifact.path, "utf8");
    assert.equal(artifact.bytes, Buffer.byteLength(text, "utf8"));
    assert.equal(artifact.sha256, createHash("sha256").update(text, "utf8").digest("hex"));
    // The file is a disclosure preamble, then a header, then one line per
    // observation. The preamble is what keeps a CSV from being read as bare
    // numbers, so its shape is part of the artifact contract, not decoration.
    const lines = text.trimEnd().split("\n");
    assert.match(lines[0], /^# /u, "the first line must be a disclosure comment, not a header");
    const commentCount = lines.filter((line) => line.startsWith("#")).length;
    assert.ok(commentCount > 0);
    assert.ok(
      lines.slice(0, commentCount).every((line) => line.startsWith("#")),
      "the disclosure comments must be a contiguous prefix, not interleaved with rows",
    );
    const body = lines.slice(commentCount);
    assert.match(body[0], /^observationId,/u, "the first non-comment line must be the header");
    // The CSV is the same dataset the JSON described, so the row count must
    // match the observation count the command reports.
    assert.equal(body.length, result.stats.rowCount + 1);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test("without --out no artifact is written and the result says so", async () => {
  const run = await runCli(["qc", "--dataset", bundledDatasetPath]);
  assert.equal(run.code, 0, run.stderr);
  const result = JSON.parse(run.stdout);
  assert.deepEqual(result.artifacts, []);
  assert.equal(result.sourceTextIncluded, false);
  assert.equal(Object.hasOwn(result.record, "sourceText"), false);
});
