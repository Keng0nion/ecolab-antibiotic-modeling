/**
 * The two remaining io.js branches are both about inputs the normal CLI path
 * rarely produces: a decoded (string) stdin chunk and a progress event that
 * cannot be serialized and has no phase. The stdin case runs in a child
 * process because `readTextInput("-")` consumes the real `process.stdin`; the
 * progress fallback is captured synchronously so the test runner's own stderr
 * protocol is never patched across an await.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { access, mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import {
  cliError,
  createProgressReporter,
  progressFromArgs,
  readTextInput,
  safeFileStem,
  writeArtifact,
} from "../io.js";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const ioUrl = new URL("../io.js", import.meta.url).href;

function captureStderr(run) {
  const original = process.stderr.write;
  const chunks = [];
  process.stderr.write = (chunk) => {
    chunks.push(typeof chunk === "string" ? chunk : chunk.toString("utf8"));
    return true;
  };
  try {
    run();
  } finally {
    process.stderr.write = original;
  }
  return chunks.join("");
}

test("readTextInput reads decoded string chunks from stdin", async () => {
  const script = `
    process.stdin.setEncoding("utf8");
    const io = await import(process.env.ECOLAB_IO_URL);
    const result = await io.readTextInput("-");
    process.stdout.write(JSON.stringify(result));
  `;
  const child = spawn(process.execPath, ["--input-type=module", "-e", script], {
    cwd: rootPath,
    env: { ...process.env, ECOLAB_IO_URL: ioUrl, NODE_OPTIONS: "" },
  });
  let stdout = "";
  let stderr = "";
  child.stdout.on("data", (chunk) => { stdout += chunk; });
  child.stderr.on("data", (chunk) => { stderr += chunk; });
  child.stdin.end("from stdin");
  const code = await new Promise((resolveClose, rejectClose) => {
    child.once("error", rejectClose);
    child.once("close", resolveClose);
  });
  assert.equal(code, 0, stderr);
  assert.deepEqual(JSON.parse(stdout), { text: "from stdin", path: null, stdin: true });
});

test("a non-serializable progress event without a phase degrades to phase unknown", () => {
  const cases = [
    { event: { detail: 10n }, phase: "unknown" },
    { event: { phase: null, detail: 10n }, phase: "unknown" },
    { event: { phase: 123, detail: 10n }, phase: "123" },
  ];
  for (const { event, phase } of cases) {
    const out = captureStderr(() => createProgressReporter(true)(event));
    const lines = out.trimEnd().split("\n");
    assert.equal(lines.length, 1);
    const document = JSON.parse(lines[0]);
    assert.equal(document.kind, "ecolab.cli.progress");
    assert.equal(document.schemaVersion, "1.0.0");
    assert.equal(document.phase, phase);
    assert.match(document.note, /not JSON-serializable/u);
  }
  const circular = { phase: "fit" };
  circular.self = circular;
  const out = captureStderr(() => createProgressReporter(true)(circular));
  const document = JSON.parse(out);
  assert.equal(document.phase, "fit");
  assert.match(document.note, /not JSON-serializable/u);
});

test("progress events omit fraction and detail on boundary counts", () => {
  const events = [];
  const adapt = progressFromArgs((event) => events.push(event));
  adapt("half", 1, 2, {});
  adapt("undefined-detail", 1, 2, undefined);
  adapt("negative-total", 1, -1);
  adapt("infinite-completed", Infinity, 2);
  adapt("detail", 1, 2, { a: 1 });
  assert.equal(events[0].fraction, 0.5);
  assert.equal(Object.hasOwn(events[0], "detail"), false);
  assert.equal(Object.hasOwn(events[1], "detail"), false);
  assert.equal(events[1].fraction, 0.5);
  assert.equal(Object.hasOwn(events[2], "fraction"), false);
  assert.equal(events[2].total, -1);
  assert.equal(Object.hasOwn(events[3], "completed"), false);
  assert.equal(Object.hasOwn(events[3], "fraction"), false);
  assert.equal(events[3].total, 2);
  assert.deepEqual(events[4].detail, { a: 1 });
  assert.equal(events[4].fraction, 0.5);
});

test("safeFileStem sanitizes boundary inputs and is idempotent", () => {
  const table = [
    ["..", "ecolab-run"],
    ["...", "ecolab-run"],
    ["...a...", "a"],
    ["a..b", "a..b"],
    ["日本語", "ecolab-run"],
    ["a/b", "a-b"],
    ["a--b", "a--b"],
    ["-a-", "a"],
    ["a b", "a-b"],
    ["a\nb", "a-b"],
    [null, "null"],
    [0, "0"],
    [false, "false"],
  ];
  for (const [input, expected] of table) {
    assert.equal(safeFileStem(input), expected, `safeFileStem(${String(input)})`);
  }
  const samples = [
    "..", "...", "...a...", "a..b", "日本語", "a/b", "a--b", "-a-", "a b", "a\nb",
    null, 0, false, "run-1", "a/b c:d", ".hidden", "trailing.",
  ];
  for (const sample of samples) {
    const stem = safeFileStem(sample);
    assert.match(stem, /^[A-Za-z0-9._-]+$/u);
    assert.notEqual(stem, "");
    assert.equal(/^[-.]|[-.]$/u.test(stem), false, `boundary stem: ${stem}`);
    assert.equal(safeFileStem(stem), stem, `idempotent: ${stem}`);
  }
});

test("writeArtifact rejects null, number, array, and Buffer content", async (t) => {
  const dir = await mkdtemp(resolve(tmpdir(), "r20-io-artifact-"));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const target = resolve(dir, "nested", "artifact.txt");
  for (const content of [null, 42, ["x"], Buffer.from("x")]) {
    await assert.rejects(
      () => writeArtifact("artifact", target, content),
      (error) => error.code === "CLI_INVALID_ARTIFACT" && /must be text/u.test(error.message),
    );
    await assert.rejects(() => access(target), { code: "ENOENT" });
    await assert.rejects(() => access(resolve(dir, "nested")), { code: "ENOENT" });
  }
});

test("cliError keeps null details and readTextInput rethrows non-filesystem errors", async () => {
  const numericPath = cliError("CODE", "message", { path: 123 });
  assert.equal(Object.hasOwn(numericPath, "path"), false);
  const nulls = cliError("CODE", "message", { expected: null, actual: null });
  assert.equal(Object.hasOwn(nulls, "expected"), true);
  assert.equal(nulls.expected, null);
  assert.equal(Object.hasOwn(nulls, "actual"), true);
  assert.equal(nulls.actual, null);
  await assert.rejects(
    () => readTextInput("bad\0path"),
    (error) => error.code === "ERR_INVALID_ARG_VALUE" && error.name !== "EcolabCliError",
  );
});
