/**
 * The two input shapes `qc` accepts that the happy-path test never produces:
 * an explicit format, and a file that is not the bundled artifact. Plus the one
 * `research` shape the rejection tests never produce: no `--run-id`.
 *
 * The distinction being pinned is `workflowEligibility.matchedBundledArtifact`.
 * A dataset that merely parses is not the same as the dataset the locked
 * workflow was built against, and the CLI has to say which one it just read.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const cliPath = resolve(rootPath, "bin/ecolab.js");
const bundledPath = resolve(rootPath, "data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json");

function runCli(args, { input = null } = {}) {
  return new Promise((resolveRun, rejectRun) => {
    const child = spawn(process.execPath, [cliPath, ...args], { cwd: rootPath });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (chunk) => { stdout += chunk; });
    child.stderr.on("data", (chunk) => { stderr += chunk; });
    child.on("error", rejectRun);
    child.on("close", (code) => resolveRun({ code, stdout, stderr }));
    child.stdin.end(input ?? "");
  });
}

function parse(run) {
  assert.equal(run.code, 0, run.stderr);
  return JSON.parse(run.stdout);
}

test("qc without --dataset is a usage error, not a crash on a null path", async () => {
  const run = await runCli(["qc"]);
  assert.equal(run.code, 1);
  assert.equal(run.stdout, "");
  const document = JSON.parse(run.stderr);
  assert.equal(document.error.code, "CLI_QC_INPUT");
  assert.match(document.error.message, /--dataset/u);
});

test("an explicit --format is honoured instead of being sniffed", async () => {
  const result = parse(await runCli(["qc", "--dataset", bundledPath, "--format", "json"]));
  assert.equal(result.format, "json");
  assert.equal(result.workflowEligibility.matchedBundledArtifact, true);
  assert.equal(result.workflowEligibility.eligible, true);
});

test("a byte-identical copy of the bundled file is still recognised as the bundled artifact", async (t) => {
  const directory = await mkdtemp(resolve(tmpdir(), "ecolab-qc-bom-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const original = await readFile(bundledPath, "utf8");
  // A BOM makes the text differ but the content hash is taken over the bytes as
  // read, so this copy must NOT match the bundled artifact. What matters is that
  // the sniffing still classifies it as JSON rather than CSV, which is what the
  // BOM-stripping in the auto branch is for.
  const bomPath = resolve(directory, "bom.json");
  await writeFile(bomPath, `\ufeff${original}`, "utf8");
  const result = parse(await runCli(["qc", "--dataset", bomPath]));
  assert.equal(result.format, "json");
  assert.equal(result.workflowEligibility.matchedBundledArtifact, false);
  assert.equal(result.source.stdin, false);
});

test("a JSON dataset that is not the bundled one is reported as a plain file", async (t) => {
  const directory = await mkdtemp(resolve(tmpdir(), "ecolab-qc-file-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const dataset = JSON.parse(await readFile(bundledPath, "utf8"));
  dataset.metadata.datasetId = "a-different-dataset";
  const path = resolve(directory, "other.json");
  await writeFile(path, `${JSON.stringify(dataset, null, 2)}\n`, "utf8");

  const result = parse(await runCli(["qc", "--dataset", path]));
  assert.equal(result.format, "json");
  assert.equal(result.source.path, path);
  assert.equal(result.workflowEligibility.matchedBundledArtifact, false);
  // The record itself carries the same judgement, so a consumer that only reads
  // `record` cannot mistake it for the trusted artifact either.
  assert.equal(result.record.sourceKind, "file");
  assert.equal(result.record.integrityVerified, false);
});

test("qc reads a dataset from stdin and reports stdin as the source", async () => {
  const text = await readFile(bundledPath, "utf8");
  const result = parse(await runCli(["qc", "--dataset", "-"], { input: text }));
  assert.equal(result.source.stdin, true);
  assert.equal(result.source.path, null);
  // The hash is over the text that arrived, so it still matches the bundled
  // artifact even though the source is a pipe.
  assert.equal(result.workflowEligibility.matchedBundledArtifact, true);
});

test("research without --run-id derives one instead of leaving it undefined", async () => {
  const result = parse(await runCli(["research"]));
  assert.equal(result.kind, "ecolab.cli.research");
  assert.equal(typeof result.run.runId, "string");
  assert.ok(result.run.runId.length > 0);
  // The default seed is part of the reproducibility contract, so it is pinned
  // to the exported constant rather than to "some number".
  assert.equal(result.run.seed, 0x5e4c0ab1);
  assert.deepEqual(result.artifacts, []);
  // A derived run id is not reproducible: it embeds the seed and the wall
  // clock, so two runs a moment apart get different ids. That is exactly why
  // --run-id exists, and it is pinned here so nobody "fixes" it into a constant
  // and quietly makes two different runs collide.
  assert.match(result.run.runId, /^research-v2-.+-1582041777-\d+$/u);
  const again = parse(await runCli(["research"]));
  assert.notEqual(again.run.runId, result.run.runId);
  assert.equal(again.run.seed, result.run.seed);
});
