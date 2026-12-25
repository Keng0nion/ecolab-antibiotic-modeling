/**
 * Option parsing and help routing for the terminal front end.
 *
 * These are the branches `main.js` takes before any command runs: positional
 * arguments, inline `--name=value` values, missing/empty values, boolean flags,
 * `--help` variants, timestamp validation, and the serve port/directory checks
 * that fail before a server is started. The CLI is driven through one batched
 * child process so stdout/stderr can be captured without patching the test
 * runner's own streams.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { helpText } from "../main.js";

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

function assertRefusal(result, code, actual) {
  const error = errorOf(result);
  assert.equal(error.code, code);
  if (actual !== undefined) assert.deepEqual(error.actual, actual);
  return error;
}

test("parseOptions rejects positional arguments and bare -- with CLI_UNEXPECTED_ARGUMENT", async () => {
  const cases = [
    { args: ["info", "extra"], actual: "extra" },
    { args: ["simulate", "--", "x"], actual: "--" },
    { args: ["simulate", "-x"], actual: "-x" },
    { args: ["simulate", "--"], actual: "--" },
  ];
  const results = await runCliBatch(cases.map(({ args }) => args));
  results.forEach((result, index) => {
    const error = assertRefusal(result, "CLI_UNEXPECTED_ARGUMENT", cases[index].actual);
    assert.match(error.message, /Unexpected argument/u);
  });
});

test("parseOptions supports inline values and rejects empty values", async () => {
  const results = await runCliBatch([
    ["simulate", "--preset=run-control", "--created-at=2026-12-10T00:00:00.000Z"],
    ["simulate", "--preset="],
    ["simulate", "--preset", ""],
    ["simulate", "--preset=--out"],
    ["simulate", "--preset", "--"],
  ]);
  const [inline, emptyInline, emptySeparate, inlineDash, dashValue] = results;
  assert.equal(inline.code, 0, inline.stderr);
  const document = JSON.parse(inline.stdout);
  assert.equal(document.preset, "run-control");
  assert.equal(document.runs[0].createdAt, "2026-12-10T00:00:00.000Z");
  assertRefusal(emptyInline, "CLI_EMPTY_OPTION_VALUE", "--preset");
  assertRefusal(emptySeparate, "CLI_EMPTY_OPTION_VALUE", "--preset");
  assertRefusal(inlineDash, "CLI_UNKNOWN_COURSE_PRESET", "--out");
  assertRefusal(dashValue, "CLI_UNKNOWN_COURSE_PRESET", "--");
});

test("parseOptions distinguishes missing values, boolean values, and unknown options", async () => {
  const results = await runCliBatch([
    ["simulate", "--preset"],
    ["simulate", "--preset", "--out", "x"],
    ["simulate", "--preset", "--help"],
    ["replay", "--execute=true"],
    ["replay", "--execute="],
    ["replay", "--execute", "false"],
    ["simulate", "--nope=1"],
    ["simulate", "--help=1"],
  ]);
  const [missing, missingBeforeOption, missingBeforeHelp, boolValue, boolEmpty, boolPositional, unknown, helpValue] = results;
  assertRefusal(missing, "CLI_MISSING_OPTION_VALUE", "--preset");
  assertRefusal(missingBeforeOption, "CLI_MISSING_OPTION_VALUE", "--preset");
  assertRefusal(missingBeforeHelp, "CLI_MISSING_OPTION_VALUE", "--preset");
  assertRefusal(boolValue, "CLI_UNEXPECTED_VALUE", "true");
  assertRefusal(boolEmpty, "CLI_UNEXPECTED_VALUE", "");
  assertRefusal(boolPositional, "CLI_UNEXPECTED_ARGUMENT", "false");
  assertRefusal(unknown, "CLI_UNKNOWN_OPTION", "--nope");
  assertRefusal(helpValue, "CLI_UNKNOWN_OPTION", "--help");
});

test("helpText and runCli cover general help, command help, and unknown help targets", async () => {
  const general = helpText();
  assert.match(general, /ecolab <command>/u);
  for (const name of ["info", "simulate", "qc", "research", "replay", "task", "serve", "help"]) {
    assert.match(general, new RegExp(`^  ${name}\\s`, "mu"), `general help must list ${name}`);
  }
  assert.match(general, /^Behavior:$/mu);
  const behaviorBlock = general.split("Behavior:\n")[1].split("\n\nExamples:")[0];
  assert.equal(behaviorBlock.split("\n").length, 6);
  assert.equal(helpText("bogus"), general);
  assert.equal(helpText(null), general);

  const simulateHelp = helpText("simulate");
  assert.match(simulateHelp, /^ecolab simulate$/mu);
  for (const option of ["--plan <value>", "--preset <value>", "--out <value>", "--run-id <value>", "--created-at <value>", "--help"]) {
    assert.ok(simulateHelp.includes(option), `simulate help must include ${option}`);
  }
  assert.deepEqual(helpText("info").split("Options:\n")[1].trimEnd().split("\n"), ["  --help"]);
  for (const option of ["--dir <value>", "--port <value>", "--open"]) {
    assert.ok(helpText("serve").includes(option), `serve help must include ${option}`);
  }
  assert.ok(helpText("research").includes("--progress"));

  const results = await runCliBatch([
    ["help"],
    ["--help"],
    ["-h"],
    ["help", "simulate"],
    ["simulate", "--help"],
    ["simulate", "-h"],
    ["info", "-h"],
    ["help", "bogus"],
    ["help", "simulate", "extra"],
    ["--help", "simulate"],
  ]);
  const [help, longHelp, shortHelp, helpSimulate, simulateHelpFlag, simulateShortHelp, infoShortHelp, helpBogus, helpExtra, longHelpSimulate] = results;
  for (const result of [help, longHelp, shortHelp]) {
    assert.equal(result.code, 0, result.stderr);
    assert.equal(result.stdout, general);
  }
  for (const result of [helpSimulate, simulateHelpFlag, simulateShortHelp]) {
    assert.equal(result.code, 0, result.stderr);
    assert.equal(result.stdout, simulateHelp);
  }
  assert.equal(infoShortHelp.code, 0, infoShortHelp.stderr);
  assert.equal(infoShortHelp.stdout, helpText("info"));
  const bogusError = assertRefusal(helpBogus, "CLI_UNKNOWN_COMMAND", "bogus");
  assert.equal(bogusError.message, "Unknown command: bogus.");
  assert.equal(helpExtra.code, 0, helpExtra.stderr);
  assert.equal(helpExtra.stdout, simulateHelp);
  assert.equal(longHelpSimulate.code, 0, longHelpSimulate.stderr);
  assert.equal(longHelpSimulate.stdout, general);
});

test("--created-at rejects invalid timestamps and accepts valid ISO dates", async () => {
  const results = await runCliBatch([
    ["simulate", "--preset", "run-control", "--created-at", "not-a-date"],
    ["simulate", "--preset", "run-control", "--created-at", "2026-13-45T00:00:00Z"],
    ["research", "--created-at", "not-a-date"],
    ["simulate", "--preset", "run-control", "--created-at", "2026-12-10"],
    ["simulate", "--preset", "run-control", "--created-at", "2026-12-10T00:00:00.000Z"],
  ]);
  const [notDate, impossibleDate, researchNotDate, dateOnly, fullIso] = results;
  const first = assertRefusal(notDate, "CLI_INVALID_TIMESTAMP", "not-a-date");
  assert.match(first.message, /--created-at must be a valid ISO 8601 timestamp\./u);
  assertRefusal(impossibleDate, "CLI_INVALID_TIMESTAMP", "2026-13-45T00:00:00Z");
  assertRefusal(researchNotDate, "CLI_INVALID_TIMESTAMP", "not-a-date");
  assert.equal(dateOnly.code, 0, dateOnly.stderr);
  assert.equal(JSON.parse(dateOnly.stdout).runs[0].createdAt, "2026-12-10");
  assert.equal(fullIso.code, 0, fullIso.stderr);
  assert.equal(JSON.parse(fullIso.stdout).runs[0].createdAt, "2026-12-10T00:00:00.000Z");
});

test("serve option parsing rejects bad ports and missing directories before starting a server", async () => {
  const missingDir = resolve(tmpdir(), "r20-cli-options-no-such-dir", "nested");
  const results = await runCliBatch([
    ["serve", "--port", "1.5"],
    ["serve", "--port", "abc"],
    ["serve", "--port", "0"],
    ["serve", "--port", "65536"],
    ["serve", "--port", "-1"],
    ["serve", "--port", ""],
    ["serve", "--dir", missingDir, "--port", "12345"],
    ["serve", "--dir", missingDir],
    ["serve", "--dir", missingDir, "--port", "1e3"],
  ]);
  const [fractional, text, zero, tooHigh, negative, empty, missingWithPort, missingDefaultPort, exponentPort] = results;
  assertRefusal(fractional, "CLI_INVALID_PORT", "1.5");
  assertRefusal(text, "CLI_INVALID_PORT", "abc");
  assertRefusal(zero, "CLI_INVALID_PORT", 0);
  assertRefusal(tooHigh, "CLI_INVALID_PORT", 65536);
  assertRefusal(negative, "CLI_INVALID_PORT", -1);
  assertRefusal(empty, "CLI_EMPTY_OPTION_VALUE", "--port");
  for (const result of [missingWithPort, missingDefaultPort, exponentPort]) {
    const error = assertRefusal(result, "CLI_SERVE_DIRECTORY_MISSING");
    assert.equal(error.path, missingDir);
    assert.ok(error.message.includes(missingDir));
  }
});
