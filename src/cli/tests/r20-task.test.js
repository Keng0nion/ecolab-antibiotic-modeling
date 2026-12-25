/**
 * `ecolab task` runs the browser worker protocol in-process. The gaps left by
 * the existing CLI test are the missing --task refusal, the run-envelope
 * unwrapping branch, and the progress stream on stderr. A tiny dataset keeps
 * the test independent of the 4.3MB bundled JSON.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { runTaskCommand } from "../task.js";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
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

async function withTempDir(t, prefix = "r20-task-") {
  const dir = await mkdtemp(resolve(tmpdir(), prefix));
  t.after(() => rm(dir, { recursive: true, force: true }));
  return dir;
}

const tinyDataset = {
  schemaVersion: "1.0.0",
  kind: "observation-dataset",
  metadata: { datasetId: "tiny-ds", title: "Tiny", license: "CC0-1.0", sourceIds: ["figshare-bw25113-growth-v1"] },
  observations: [
    {
      observationId: "o1",
      seriesId: "s1",
      independentUnitId: "u1",
      role: "training",
      timeHours: 1,
      drugId: "none",
      concentrationMgPerL: 0,
      measurementType: "od600",
      value: 0.1,
      censoring: "none",
      censoringBounds: null,
      replicate: "r1",
      conditions: {},
    },
  ],
};

test("task without --task is a usage error, and the CLI maps it to CLI_TASK_INPUT", async () => {
  await assert.rejects(
    () => runTaskCommand({}),
    (error) => {
      assert.equal(error.code, "CLI_TASK_INPUT");
      assert.match(error.message, /task requires --task/u);
      return true;
    },
  );
  await assert.rejects(() => runTaskCommand({ taskPath: null }), { code: "CLI_TASK_INPUT" });
  const [result] = await runCliBatch([["task"]]);
  const error = errorOf(result);
  assert.equal(error.code, "CLI_TASK_INPUT");
  assert.match(error.message, /task requires --task/u);
});

test("task runs a bare task and a run envelope identically, with progress on stderr", async (t) => {
  const dir = await withTempDir(t);
  const task = { kind: "dataset.parse", payload: { input: JSON.stringify(tinyDataset) } };
  const barePath = resolve(dir, "bare.json");
  const envelopePath = resolve(dir, "envelope.json");
  await writeFile(barePath, JSON.stringify(task), "utf8");
  await writeFile(envelopePath, JSON.stringify({ type: "run", taskId: "t1", task }), "utf8");

  const events = [];
  const bare = await runTaskCommand({ taskPath: barePath, reportProgress: (event) => events.push(event) });
  assert.equal(bare.kind, "ecolab.cli.task");
  assert.equal(bare.schemaVersion, "1.0.0");
  assert.deepEqual(bare.input, { path: barePath, stdin: false });
  assert.equal(bare.taskKind, "dataset.parse");
  assert.equal(bare.result.format, "json");
  assert.equal(bare.result.stats.rowCount, 1);
  assert.equal(bare.result.qualityReport.valid, true);

  assert.equal(events.length, 4);
  assert.deepEqual(events.map(({ phase }) => phase), ["import", "import", "quality-check", "quality-check"]);
  assert.deepEqual(events.map(({ completed, total }) => [completed, total]), [[0, 1], [1, 1], [0, 1], [1, 1]]);
  assert.deepEqual(events.map(({ fraction }) => fraction), [0, 1, 0, 1]);
  for (const event of events) {
    assert.equal(event.kind, "ecolab.cli.progress");
    assert.equal(event.schemaVersion, "1.0.0");
  }
  assert.equal(events[1].detail.format, "json");
  assert.equal(events[1].detail.rowCount, 1);
  assert.equal(events[3].detail.valid, true);

  const envelope = await runTaskCommand({ taskPath: envelopePath, reportProgress: () => {} });
  assert.equal(envelope.taskKind, "dataset.parse");
  assert.deepEqual(envelope.result.stats, bare.result.stats);
  assert.equal(envelope.input.path, envelopePath);
  assert.equal(envelope.input.stdin, false);

  const [progressRun, quietRun, envelopeRun] = await runCliBatch([
    ["task", "--task", barePath, "--progress"],
    ["task", "--task", barePath],
    ["task", "--task", envelopePath],
  ]);
  assert.equal(progressRun.code, 0, progressRun.stderr);
  assert.equal(JSON.parse(progressRun.stdout).taskKind, "dataset.parse");
  const lines = progressRun.stderr.trimEnd().split("\n").map((line) => JSON.parse(line));
  assert.equal(lines.length, 4);
  assert.deepEqual(lines.map(({ phase }) => phase), ["import", "import", "quality-check", "quality-check"]);
  assert.deepEqual(lines.map(({ fraction }) => fraction), [0, 1, 0, 1]);
  for (const line of lines) {
    assert.equal(line.kind, "ecolab.cli.progress");
    assert.equal(line.schemaVersion, "1.0.0");
  }
  assert.equal(quietRun.code, 0, quietRun.stderr);
  assert.equal(quietRun.stderr, "");
  assert.equal(JSON.parse(quietRun.stdout).taskKind, "dataset.parse");
  assert.equal(envelopeRun.code, 0, envelopeRun.stderr);
  const envelopeDocument = JSON.parse(envelopeRun.stdout);
  assert.equal(envelopeDocument.taskKind, "dataset.parse");
  assert.equal(envelopeDocument.input.path, envelopePath);
});

test("task rejects non-object, array, malformed envelope, and non-JSON payloads", async (t) => {
  const dir = await withTempDir(t);
  const write = async (name, value, raw = false) => {
    const path = resolve(dir, name);
    await writeFile(path, raw ? value : JSON.stringify(value), "utf8");
    return path;
  };
  const cases = [
    { name: "array.json", value: [1, 2], code: "INVALID_ENVELOPE_OBJECT", path: "task" },
    { name: "null.json", value: null, code: "INVALID_ENVELOPE_OBJECT", path: "task" },
    { name: "string.json", value: "str", code: "INVALID_ENVELOPE_OBJECT", path: "task" },
    { name: "number.json", value: 42, code: "INVALID_ENVELOPE_OBJECT", path: "task" },
    {
      name: "null-task.json",
      value: { type: "run", taskId: "t", task: null },
      code: "INVALID_ENVELOPE_KEYS",
      path: "task",
      actual: { missing: ["kind", "payload"], unknown: ["type", "taskId", "task"] },
    },
    {
      name: "array-task.json",
      value: { type: "run", taskId: "t", task: [1] },
      code: "INVALID_ENVELOPE_OBJECT",
      path: "task",
    },
    {
      name: "unknown-kind.json",
      value: { kind: "nope", payload: {} },
      code: "UNSUPPORTED_TASK_KIND",
      path: "task.kind",
      actual: "nope",
    },
    {
      name: "missing-payload.json",
      value: { kind: "dataset.parse" },
      code: "INVALID_ENVELOPE_KEYS",
      path: "task",
      actual: { missing: ["payload"], unknown: [] },
    },
    {
      name: "unsafe.json",
      value: '{"kind":"dataset.parse","payload":{"input":"x","__proto__":1}}',
      raw: true,
      code: "UNSAFE_OBJECT_KEY",
      path: "task.payload.__proto__",
      actual: "__proto__",
    },
    {
      name: "infinity.json",
      value: '{"kind":"dataset.parse","payload":{"input":"x","n":1e999}}',
      raw: true,
      code: "NON_JSON_NUMBER",
      path: "task.payload.n",
      actual: Infinity,
    },
  ];
  for (const entry of cases) {
    const path = await write(entry.name, entry.value, entry.raw === true);
    await assert.rejects(
      () => runTaskCommand({ taskPath: path, reportProgress: () => {} }),
      (error) => {
        assert.equal(error.code, entry.code, entry.name);
        assert.equal(error.path, entry.path, entry.name);
        if (Object.hasOwn(entry, "actual")) assert.deepEqual(error.actual, entry.actual, entry.name);
        return true;
      },
    );
  }
});
