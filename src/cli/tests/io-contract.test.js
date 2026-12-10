/**
 * The CLI's input/output plumbing: the four ways an input read can fail, the
 * single-document stdout contract, and the stderr progress channel.
 *
 * These are the functions every subcommand shares, so a wrong error code here
 * is wrong in six places at once. The stdin path is exercised in a child
 * process because `readTextInput("-")` consumes the real `process.stdin`; a
 * fake stream would test the fake, not the module.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtemp, readFile, realpath, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import {
  CLI_SCHEMA_VERSION,
  cliError,
  createProgressReporter,
  printErrorJson,
  printJson,
  progressFromArgs,
  progressFromEntry,
  readJsonInput,
  readTextInput,
  safeFileStem,
  sha256Text,
  writeArtifact,
} from "../io.js";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const ioUrl = new URL("../io.js", import.meta.url).href;

function capture(stream, run) {
  const original = stream.write;
  const chunks = [];
  stream.write = (chunk, encoding, callback) => {
    chunks.push(typeof chunk === "string" ? chunk : chunk.toString("utf8"));
    if (typeof encoding === "function") encoding();
    else if (typeof callback === "function") callback();
    return true;
  };
  try {
    run();
  } finally {
    stream.write = original;
  }
  return chunks.join("");
}

function refusal(code, run) {
  assert.throws(run, { code }, `expected ${code}`);
}

test("readTextInput reads stdin for \"-\" in a child process, so the real stream is exercised", async () => {
  const script = `
    const io = await import(process.env.ECOLAB_IO_URL);
    const result = await io.readTextInput("-");
    process.stdout.write(JSON.stringify(result));
  `;
  const child = spawn(process.execPath, ["--input-type=module", "-e", script], {
    cwd: rootPath,
    env: { ...process.env, ECOLAB_IO_URL: ioUrl, NODE_OPTIONS: "" },
  });
  let stdout = "";
  child.stdout.on("data", (chunk) => { stdout += chunk; });
  child.stdin.end("from stdin");
  const code = await new Promise((resolveCode) => child.on("close", resolveCode));
  assert.equal(code, 0);
  assert.deepEqual(JSON.parse(stdout), { text: "from stdin", path: null, stdin: true });
});

test("a missing or non-string input path is a caller error, not a filesystem error", async () => {
  for (const bad of ["", undefined, 42, null]) {
    await assert.rejects(() => readTextInput(bad), { code: "CLI_MISSING_INPUT" });
  }
  await assert.rejects(() => readJsonInput("", { label: "dataset" }), {
    code: "CLI_MISSING_INPUT",
  });
});

test("a file read distinguishes not-found from not-a-file, and keeps the absolute path", async () => {
  const directory = await mkdtemp(resolve(tmpdir(), "ecolab-io-"));
  try {
    const missing = resolve(directory, "absent.json");
    await assert.rejects(
      () => readTextInput(missing),
      (error) => error.code === "CLI_INPUT_NOT_FOUND" && error.path === missing,
    );
    await assert.rejects(
      () => readTextInput(directory),
      (error) => error.code === "CLI_INPUT_NOT_FILE" && error.path === directory,
    );
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test("a relative path is resolved against the working directory and reported absolutely", async () => {
  // realpath, because /var is a symlink to /private/var on macOS and the module
  // reports the path it actually opened.
  const directory = await realpath(await mkdtemp(resolve(tmpdir(), "ecolab-io-rel-")));
  try {
    await writeFile(resolve(directory, "input.json"), '{"a":1}', "utf8");
    const absolute = await readJsonInput(resolve(directory, "input.json"));
    assert.deepEqual(absolute.value, { a: 1 });
    assert.equal(absolute.source.path, resolve(directory, "input.json"));
    assert.equal(absolute.source.stdin, false);

    const previous = process.cwd();
    process.chdir(directory);
    try {
      const relative = await readJsonInput("input.json");
      assert.equal(relative.source.path, resolve(directory, "input.json"));
      assert.deepEqual(relative.value, { a: 1 });
    } finally {
      process.chdir(previous);
    }
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test("invalid JSON names the parse failure and keeps the path", async () => {
  const directory = await mkdtemp(resolve(tmpdir(), "ecolab-io-bad-"));
  try {
    const path = resolve(directory, "bad.json");
    await writeFile(path, "{not json", "utf8");
    await assert.rejects(
      () => readJsonInput(path, { label: "dataset" }),
      (error) => error.code === "CLI_INVALID_JSON"
        && error.path === path
        && /dataset must be valid JSON/u.test(error.message),
    );
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test("writeArtifact creates parent directories and reports the bytes it actually wrote", async () => {
  const directory = await mkdtemp(resolve(tmpdir(), "ecolab-io-write-"));
  try {
    const path = resolve(directory, "nested", "deeper", "artifact.md");
    const entry = await writeArtifact("methods", path, "héllo 🧫\n");
    assert.deepEqual(Object.keys(entry), ["role", "path", "bytes", "sha256"]);
    assert.equal(Object.isFrozen(entry), true);
    assert.equal(entry.role, "methods");
    assert.equal(entry.path, path);
    const text = await readFile(path, "utf8");
    assert.equal(text, "héllo 🧫\n");
    assert.equal(entry.bytes, Buffer.byteLength(text, "utf8"));
    assert.equal(entry.sha256, createHash("sha256").update(text, "utf8").digest("hex"));
    assert.equal(entry.sha256, sha256Text(text));
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test("writeArtifact refuses non-text content instead of stringifying it", async () => {
  await assert.rejects(
    () => writeArtifact("methods", resolve(tmpdir(), "unused.md"), { not: "text" }),
    { code: "CLI_INVALID_ARTIFACT" },
  );
  await assert.rejects(
    () => writeArtifact("methods", resolve(tmpdir(), "unused.md"), undefined),
    { code: "CLI_INVALID_ARTIFACT" },
  );
});

test("stdout carries exactly one JSON document with a trailing newline", () => {
  const out = capture(process.stdout, () => printJson({ kind: "ecolab.cli.result", value: 1 }));
  assert.equal(out, `${JSON.stringify({ kind: "ecolab.cli.result", value: 1 }, null, 2)}\n`);
  assert.equal(out.trimEnd().split("\n").filter((line) => line === "}").length, 1);
});

test("a failure is one document on stderr, shaped like the error contract", () => {
  const out = capture(process.stderr, () => printErrorJson(cliError("CLI_TEST", "boom", {
    path: "/tmp/x",
    expected: 1,
    actual: 2,
  })));
  const document = JSON.parse(out);
  assert.equal(document.kind, "ecolab.cli.error");
  assert.equal(document.schemaVersion, CLI_SCHEMA_VERSION);
  assert.equal(document.error.code, "CLI_TEST");
  assert.equal(document.error.message, "boom");
  assert.equal(document.error.path, "/tmp/x");
  assert.equal(document.error.expected, 1);
  assert.equal(document.error.actual, 2);
  assert.equal(Object.hasOwn(document.error, "stack"), false, "a stack trace is not part of the CLI contract");
});

test("cliError only carries the details it was given", () => {
  const bare = cliError("CODE", "message");
  assert.equal(Object.hasOwn(bare, "path"), false);
  assert.equal(Object.hasOwn(bare, "expected"), false);
  assert.equal(Object.hasOwn(bare, "actual"), false);
  assert.equal(bare.name, "EcolabCliError");
  assert.equal(bare instanceof Error, true);
  // `undefined` is "not supplied", not "supplied as undefined".
  const explicitUndefined = cliError("CODE", "message", { path: undefined, actual: undefined });
  assert.equal(Object.hasOwn(explicitUndefined, "actual"), false);
});

test("the progress reporter is silent when disabled and one line per event when enabled", () => {
  const disabled = capture(process.stderr, () => createProgressReporter(false)({ phase: "x" }));
  assert.equal(disabled, "");

  const events = [
    { kind: "ecolab.cli.progress", phase: "fit", completed: 1, total: 2 },
    { kind: "ecolab.cli.progress", phase: "done" },
  ];
  const out = capture(process.stderr, () => {
    const report = createProgressReporter(true);
    for (const event of events) report(event);
  });
  const lines = out.trimEnd().split("\n");
  assert.equal(lines.length, 2);
  assert.deepEqual(lines.map((line) => JSON.parse(line).phase), ["fit", "done"]);
});

test("a progress detail that cannot be serialized degrades to a note instead of killing the run", () => {
  const out = capture(process.stderr, () => {
    createProgressReporter(true)({ phase: "fit", detail: 10n });
  });
  const document = JSON.parse(out);
  assert.equal(document.phase, "fit");
  assert.match(document.note, /not JSON-serializable/u);
});

test("progressFromEntry drops the envelope fields into detail and skips non-objects", () => {
  const events = [];
  const adapt = progressFromEntry((event) => events.push(event));
  adapt(null);
  adapt("text");
  adapt({ phase: "fit", completed: 3, total: 4, note: "half" });
  adapt({ phase: "fit", completed: 4, total: 4 });
  assert.equal(events.length, 2);
  assert.equal(events[0].fraction, 0.75);
  assert.deepEqual(events[0].detail, { note: "half" });
  assert.equal(Object.hasOwn(events[1], "detail"), false, "an empty detail is omitted, not emitted as {}");
  assert.equal(events[1].fraction, 1);
});

test("progressFromArgs passes the four positional arguments through", () => {
  const events = [];
  progressFromArgs((event) => events.push(event))("simulate", 2, 5, { drug: "ciprofloxacin" });
  assert.equal(events[0].phase, "simulate");
  assert.equal(events[0].completed, 2);
  assert.equal(events[0].total, 5);
  assert.equal(events[0].fraction, 0.4);
  assert.deepEqual(events[0].detail, { drug: "ciprofloxacin" });
});

test("progress events omit unknown counts and never divide by a zero total", () => {
  const events = [];
  const adapt = progressFromArgs((event) => events.push(event));
  adapt("waiting", undefined, undefined);
  adapt("empty", 0, 0);
  adapt("one", 1, 0);
  assert.equal(Object.hasOwn(events[0], "completed"), false);
  assert.equal(Object.hasOwn(events[0], "fraction"), false);
  assert.equal(Object.hasOwn(events[1], "fraction"), false);
  assert.equal(events[2].fraction, undefined, "a zero total has no fraction");
});

test("file stems are sanitized, and an empty stem falls back rather than producing a dot file", () => {
  assert.equal(safeFileStem("run-1"), "run-1");
  assert.equal(safeFileStem("a/b c:d"), "a-b-c-d");
  assert.equal(safeFileStem("---"), "ecolab-run");
  assert.equal(safeFileStem(""), "ecolab-run");
  // Only the "nothing survives sanitizing" case falls back; a non-string is
  // stringified first, so `undefined` becomes the literal stem "undefined".
  assert.equal(safeFileStem(undefined), "undefined");
  assert.equal(safeFileStem(".hidden"), "hidden");
  assert.equal(safeFileStem("trailing."), "trailing");
});
