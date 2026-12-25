/**
 * R11 coverage-gate gap tests.
 *
 * These pin the parser/aggregation edge cases and the CLI branches that the
 * original coverage-gate.test.js does not reach: duplicate-record merging,
 * unknown lcov tags, directory boundaries, empty aggregates, spec-reporter
 * summaries, --update, --update-tests conflicts, --allow-loss refusals and
 * zero/deleted-file allowances, the new-directory / zero-coverage-file /
 * new-unloaded-file rules, informational floors with contributors, and
 * infrastructure-failure precedence.
 *
 * Every CLI case writes its lcov, report and baseline to a fresh mkdtemp
 * directory and never touches data/derived/coverage-baseline.json.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { aggregate, directoryOf, parseLcov, parseTestSummary } from "../coverage-gate.js";

const TRACE = [
  "TN:",
  "SF:src/analysis/metrics.js",
  "FN:1,metrics",
  "FNDA:1,metrics",
  "FNF:1",
  "FNH:1",
  "BRDA:1,0,0,1",
  "BRDA:1,0,1,0",
  "BRF:2",
  "BRH:1",
  "DA:1,1",
  "DA:2,0",
  "LF:2",
  "LH:1",
  "end_of_record",
  "SF:src/cli/replay.js",
  "BRF:4",
  "BRH:1",
  "LF:10",
  "LH:10",
  "FNF:2",
  "FNH:2",
  "end_of_record",
  "SF:src/app/main.js",
  "BRF:0",
  "BRH:0",
  "LF:0",
  "LH:0",
  "FNF:0",
  "FNH:0",
  "end_of_record",
].join("\n");

const SPEC_REPORT = [
  "\u2139 tests 725",
  "\u2139 pass 724",
  "\u2139 fail 0",
  "\u2139 cancelled 0",
  "\u2139 skipped 1",
].join("\n");

async function tempDirectory(t) {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-r11-gate-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  return directory;
}

async function spawnGate(args) {
  const gate = fileURLToPath(new URL("../coverage-gate.js", import.meta.url));
  const root = fileURLToPath(new URL("../../", import.meta.url));
  return new Promise((resolveRun) => {
    const child = spawn(process.execPath, [gate, ...args], { cwd: root });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (chunk) => { stdout += chunk; });
    child.stderr.on("data", (chunk) => { stderr += chunk; });
    child.on("close", (code) => resolveRun({ code, stdout, stderr }));
  });
}

function totalsOf(record) {
  return {
    linesFound: record.linesFound,
    linesHit: record.linesHit,
    branchesFound: record.branchesFound,
    branchesHit: record.branchesHit,
    functionsFound: record.functionsFound,
    functionsHit: record.functionsHit,
  };
}

test("parseLcov collapses duplicate records into one entry without summing totals", () => {
  const trace = [
    "SF:src/analysis/metrics.js",
    "LF:2", "LH:1", "BRF:4", "BRH:2", "FNF:3", "FNH:1",
    "end_of_record",
    "SF:src/analysis/metrics.js",
    "LF:1", "LH:0", "BRF:4", "BRH:1", "FNF:3", "FNH:0",
    "end_of_record",
    "SF:src/analysis/metrics.js",
    "LF:3", "LH:2", "BRF:4", "BRH:3", "FNF:3", "FNH:2",
    "end_of_record",
  ].join("\n");
  const files = parseLcov(trace);
  assert.equal(files.size, 1);
  const totals = totalsOf(files.get("src/analysis/metrics.js"));
  // Duplicate records describe the same file, so totals must never be summed.
  assert.ok(totals.linesFound <= 3, `linesFound ${totals.linesFound}`);
  assert.ok(totals.linesHit <= 2, `linesHit ${totals.linesHit}`);
  assert.ok(totals.branchesHit <= 3, `branchesHit ${totals.branchesHit}`);
  assert.ok(totals.functionsHit <= 2, `functionsHit ${totals.functionsHit}`);
  assert.equal(totals.branchesFound, 4);
  assert.equal(totals.functionsFound, 3);
});

test("parseLcov merges only at end_of_record and ignores unknown tags and blank lines", () => {
  const trace = [
    "",
    "XX:1",
    "SF:src/analysis/metrics.js",
    "LF:2", "LH:2", "BRF:4", "BRH:2", "FNF:3", "FNH:1",
    "XX:1",
    "",
    "end_of_record",
    "SF:src/analysis/metrics.js",
    "LF:1", "LH:0", "BRF:4", "BRH:1", "FNF:3", "FNH:0",
    "XX:1",
  ].join("\n");
  const files = parseLcov(trace);
  assert.equal(files.size, 1);
  // The second record never reached end_of_record, so it replaced the first
  // without merging: the smaller values win.
  assert.deepEqual(totalsOf(files.get("src/analysis/metrics.js")), {
    linesFound: 1,
    linesHit: 0,
    branchesFound: 4,
    branchesHit: 1,
    functionsFound: 3,
    functionsHit: 0,
  });
});

test("directoryOf normalizes backslashes and respects exact and prefix boundaries", () => {
  assert.equal(directoryOf("src\\app\\main.js"), "src/app");
  assert.equal(directoryOf("src/app"), "src/app");
  assert.equal(directoryOf("src/apple.js"), "src");
  assert.equal(directoryOf("src/app/research.js"), "src/app");
  assert.equal(directoryOf("scripts/benchmarks-extra/x.js"), null);
  assert.equal(directoryOf("scripts/lib/release-utils.js"), null);
});

test("aggregate ignores untracked files and handles empty input", () => {
  const untracked = parseLcov([
    "SF:docs/readme.md",
    "LF:10", "LH:5", "BRF:2", "BRH:1", "FNF:1", "FNH:1",
    "end_of_record",
  ].join("\n"));
  const ignored = aggregate(untracked);
  assert.deepEqual(ignored.directories, {});
  assert.deepEqual(ignored.overall, {
    directory: "all",
    files: 0,
    line: null,
    branch: null,
    function: null,
    linesFound: 0,
    branchesFound: 0,
    branchesHit: 0,
  });

  const empty = aggregate(new Map());
  assert.deepEqual(empty.directories, {});
  assert.deepEqual(empty.overall, ignored.overall);
});

test("parseTestSummary reads spec lines, returns null when fail or cancelled is missing and mixes TAP and spec", () => {
  const spec = parseTestSummary([
    "\u2139 tests 725",
    "\u2139 suites 0",
    "\u2139 pass 724",
    "\u2139 fail 0",
    "\u2139 cancelled 0",
    "\u2139 skipped 1",
    "\u2139 todo 0",
    "\u2139 duration_ms 532123.4",
  ].join("\n"));
  assert.deepEqual(spec, { tests: 725, pass: 724, fail: 0, cancelled: 0, skipped: 1 });

  const partial = parseTestSummary(["  \u2139 tests 10  ", "# pass 9"].join("\n"));
  assert.equal(partial, null);

  const mixed = parseTestSummary([
    "not a summary line",
    "\u2139 tests 708",
    "# pass 705",
    "  # todo 0  ",
    "\u2139 duration_ms 123.4",
    "\u2139 fail 2",
    "# cancelled 1",
    "# skipped 0",
  ].join("\n"));
  assert.deepEqual(mixed, { tests: 708, pass: 705, fail: 2, cancelled: 1, skipped: 0 });
});

test("CLI report-only without a baseline exits 0 and says so loudly", async (t) => {
  const directory = await tempDirectory(t);
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");

  const run = await spawnGate(["--lcov", lcov, "--baseline", join(directory, "absent.json"), "--report-only"]);
  assert.equal(run.code, 0, run.stderr);
  assert.deepEqual(JSON.parse(run.stdout), {
    kind: "ecolab.coverage-gate",
    mode: "report-only",
    baseline: null,
    failures: [],
  });
  assert.match(run.stderr, /NO BASELINE COMMITTED/u);
  assert.match(run.stderr, /record it once with/u);
});

test("CLI --update writes a schema 1.1.0 baseline with production-only files", async (t) => {
  const directory = await tempDirectory(t);
  const lcovText = `${TRACE}\nSF:docs/readme.md\nLF:10\nLH:5\nend_of_record\n`;
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, lcovText, "utf8");
  const report = join(directory, "coverage-report.txt");
  await writeFile(report, SPEC_REPORT, "utf8");
  const baseline = join(directory, "baseline.json");

  const run = await spawnGate([
    "--lcov", lcov,
    "--tests-report", report,
    "--baseline", baseline,
    "--update",
    "--jitter", "0.1",
    "--margin", "0.2",
  ]);
  assert.equal(run.code, 0, run.stderr);
  assert.match(run.stdout, /baseline written to/u);

  const document = JSON.parse(await readFile(baseline, "utf8"));
  assert.equal(document.kind, "ecolab.coverage-baseline");
  assert.equal(document.schemaVersion, "1.1.0");
  assert.equal(document.generatedBy, "scripts/coverage-gate.js --update");
  assert.equal(document.nodeVersion, process.version);
  assert.equal(document.expectedTests, 725);
  assert.equal(document.jitter, 0.1);
  assert.equal(document.margin, 0.2);

  assert.deepEqual(Object.keys(document.files).sort(), [
    "src/analysis/metrics.js",
    "src/app/main.js",
    "src/cli/replay.js",
  ]);
  assert.ok(!Object.hasOwn(document.files, "docs/readme.md"));
  assert.deepEqual(document.files["src/analysis/metrics.js"], {
    line: 50,
    branch: 50,
    function: 100,
    branchesHit: 1,
  });
  assert.ok(document.unloadedFiles.includes("scripts/audit-data.js"));
  assert.ok(!document.unloadedFiles.includes("src/analysis/metrics.js"));

  const expected = aggregate(parseLcov(lcovText));
  assert.deepEqual(document.overall, expected.overall);
  assert.deepEqual(document.directories, expected.directories);
});

test("CLI keeps --update and --update-tests separate and requires a baseline to raise tests", async (t) => {
  const directory = await tempDirectory(t);
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");
  const report = join(directory, "coverage-report.txt");
  await writeFile(report, SPEC_REPORT, "utf8");
  const baseline = join(directory, "baseline.json");
  const original = `${JSON.stringify({ kind: "ecolab.coverage-baseline", expectedTests: 720 }, null, 2)}\n`;
  await writeFile(baseline, original, "utf8");

  const both = await spawnGate([
    "--lcov", lcov,
    "--tests-report", report,
    "--baseline", baseline,
    "--update",
    "--update-tests",
  ]);
  assert.equal(both.code, 2);
  assert.match(both.stderr, /must be separate commits/u);
  assert.equal(await readFile(baseline, "utf8"), original, "the baseline must be untouched");

  const missing = await spawnGate([
    "--update-tests",
    "--baseline", join(directory, "absent.json"),
    "--tests-report", report,
  ]);
  assert.equal(missing.code, 2);
  assert.match(missing.stderr, /no baseline committed; nothing to raise/u);
});

test("CLI --allow-loss refuses missing baseline and negative ceilings", async (t) => {
  const directory = await tempDirectory(t);
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");
  const baseline = join(directory, "baseline.json");
  const original = `${JSON.stringify({ kind: "ecolab.coverage-baseline", expectedTests: 720 }, null, 2)}\n`;
  await writeFile(baseline, original, "utf8");

  const noBaseline = await spawnGate([
    "--lcov", lcov,
    "--baseline", join(directory, "absent.json"),
    "--allow-loss=8",
    "--reason", "x",
  ]);
  assert.equal(noBaseline.code, 2);
  assert.match(noBaseline.stderr, /nothing to lose against/u);

  const negative = await spawnGate([
    "--lcov", lcov,
    "--baseline", baseline,
    "--allow-loss=-1",
    "--reason", "x",
  ]);
  assert.equal(negative.code, 2);
  assert.match(negative.stderr, /needs a whole number/u);
  assert.equal(await readFile(baseline, "utf8"), original, "the baseline must be untouched");
});

test("CLI --allow-loss=0 refuses when no branch hits were lost", async (t) => {
  const directory = await tempDirectory(t);
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");
  const baseline = join(directory, "baseline.json");
  await writeFile(baseline, JSON.stringify({
    kind: "ecolab.coverage-baseline",
    schemaVersion: "1.1.0",
    expectedTests: 720,
    jitter: 0,
    margin: 0.5,
    overall: { branch: 33.33 },
    directories: {
      "src/analysis": { branch: 50, branchesFound: 2, branchesHit: 1 },
      "src/cli": { branch: 25, branchesFound: 4, branchesHit: 1 },
      "src/app": { branch: null, branchesFound: 0, branchesHit: 0 },
    },
    files: {
      "src/analysis/metrics.js": { branch: 50, branchesHit: 1 },
      "src/cli/replay.js": { branch: 25, branchesHit: 1 },
      "src/app/main.js": { branch: null, branchesHit: 0 },
    },
    unloadedFiles: [],
  }, null, 2), "utf8");

  const original = await readFile(baseline, "utf8");
  const run = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--allow-loss=0", "--reason", "x"]);
  assert.equal(run.code, 2, run.stderr);
  assert.match(run.stderr, /no branch hits were lost/u);
  assert.equal(await readFile(baseline, "utf8"), original, "the baseline must be untouched");
});

test("CLI --allow-loss counts a deleted file as full loss and appends the allowance", async (t) => {
  const directory = await tempDirectory(t);
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");
  const baseline = join(directory, "baseline.json");
  const previousAllowance = { allowed: 1, lost: 0, reason: "earlier", nodeVersion: "v20.19.0", tests: null, files: [], directories: [] };
  await writeFile(baseline, JSON.stringify({
    kind: "ecolab.coverage-baseline",
    schemaVersion: "1.1.0",
    expectedTests: 720,
    jitter: 0,
    margin: 0.5,
    overall: { branch: 33.33 },
    directories: {
      "src/analysis": { branch: 50, branchesFound: 2, branchesHit: 1 },
      "src/cli": { branch: 25, branchesFound: 4, branchesHit: 1 },
      "src/app": { branch: null, branchesFound: 0, branchesHit: 0 },
    },
    files: {
      "src/analysis/gone.js": { branch: 80, branchesHit: 8 },
      "src/analysis/metrics.js": { branch: 50, branchesHit: 1 },
      "src/cli/replay.js": { branch: 25, branchesHit: 1 },
      "src/app/main.js": { branch: null, branchesHit: 0 },
    },
    unloadedFiles: [],
    lossAllowances: [previousAllowance],
  }, null, 2), "utf8");

  const run = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--allow-loss=8", "--reason", "removed"]);
  assert.equal(run.code, 0, run.stderr);
  assert.match(run.stdout, /accepted 8 lost branch hit\(s\) of 8 allowed/u);

  const written = JSON.parse(await readFile(baseline, "utf8"));
  assert.equal(written.lossAllowances.length, 2);
  assert.deepEqual(written.lossAllowances[0], previousAllowance);
  assert.equal(written.expectedTests, 720);
  assert.deepEqual(written.lossAllowances[1], {
    allowed: 8,
    lost: 8,
    reason: "removed",
    nodeVersion: process.version,
    tests: null,
    files: [{ file: "src/analysis/gone.js", previousBranchesHit: 8, branchesHit: 0, lost: 8 }],
    directories: [],
  });
  assert.ok(!Object.hasOwn(written.files, "src/analysis/gone.js"));
  assert.ok(Object.hasOwn(written.files, "src/analysis/metrics.js"));
});

test("CLI reports new directories, zero-coverage files and new unloaded files", async (t) => {
  const directory = await tempDirectory(t);
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, `${TRACE}\nSF:scripts/audit-data.js\nLF:10\nLH:0\nend_of_record\n`, "utf8");
  const baseline = join(directory, "baseline.json");
  await writeFile(baseline, JSON.stringify({
    kind: "ecolab.coverage-baseline",
    schemaVersion: "1.1.0",
    jitter: 0,
    margin: 0.5,
    overall: { branch: null },
    directories: {
      "src/analysis": { branch: 50, branchesFound: 2, branchesHit: 1 },
    },
    files: {},
    unloadedFiles: ["scripts/audit-data.js"],
  }, null, 2), "utf8");

  const run = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--report-only"]);
  assert.equal(run.code, 0, run.stderr);
  const summary = JSON.parse(run.stdout);

  const newDirectories = summary.failures
    .filter((entry) => entry.rule === "new-directory")
    .map((entry) => entry.directory)
    .sort();
  assert.deepEqual(newDirectories, ["src/app", "src/cli"]);

  const zeroCoverage = summary.failures
    .filter((entry) => entry.rule === "zero-coverage-file")
    .map((entry) => entry.file);
  assert.deepEqual(zeroCoverage, ["scripts/audit-data.js"]);

  const newUnloaded = summary.failures
    .filter((entry) => entry.rule === "new-unloaded-file")
    .map((entry) => entry.file);
  assert.ok(newUnloaded.includes("scripts/clean-dist.js"));
  assert.ok(!newUnloaded.includes("scripts/audit-data.js"));
});

test("CLI reports informational percent and overall floors and names worst contributors", async (t) => {
  const directory = await tempDirectory(t);
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");

  const percentBaseline = join(directory, "percent-baseline.json");
  await writeFile(percentBaseline, JSON.stringify({
    kind: "ecolab.coverage-baseline",
    schemaVersion: "1.1.0",
    jitter: 0,
    margin: 0.5,
    overall: { branch: 90 },
    directories: {
      "src/analysis": { branch: 25, branchesFound: 2, branchesHit: 1 },
      "src/cli": { branch: 25, branchesFound: 4, branchesHit: 1 },
      "src/app": { branch: null, branchesFound: 0, branchesHit: 0 },
    },
    files: {},
    unloadedFiles: [],
  }, null, 2), "utf8");

  const percentRun = await spawnGate(["--lcov", lcov, "--baseline", percentBaseline, "--report-only"]);
  assert.equal(percentRun.code, 0, percentRun.stderr);
  const percentSummary = JSON.parse(percentRun.stdout);
  assert.deepEqual(
    percentSummary.failures.filter((entry) => entry.rule.endsWith("branches-hit-loss")),
    [],
  );
  const percentInfo = percentSummary.informational.find(
    (entry) => entry.rule === "directory-branch-percent" && entry.directory === "src/analysis",
  );
  assert.ok(percentInfo, "expected directory-branch-percent for src/analysis");
  assert.equal(percentInfo.branch, 50);
  assert.equal(percentInfo.previousBranch, 25);
  assert.equal(percentInfo.delta, 25);
  const overallFloor = percentSummary.informational.find((entry) => entry.rule === "overall-branch-floor");
  assert.ok(overallFloor, "expected overall-branch-floor");
  assert.equal(overallFloor.branch, 33.33);
  assert.equal(overallFloor.floor, 89.5);

  const floorBaseline = join(directory, "floor-baseline.json");
  await writeFile(floorBaseline, JSON.stringify({
    kind: "ecolab.coverage-baseline",
    schemaVersion: "1.1.0",
    jitter: 0,
    margin: 0.5,
    overall: { branch: 33.33 },
    directories: {
      "src/analysis": { branch: 90, branchesFound: 2, branchesHit: 1 },
      "src/cli": { branch: 25, branchesFound: 4, branchesHit: 1 },
      "src/app": { branch: null, branchesFound: 0, branchesHit: 0 },
    },
    files: { "src/analysis/metrics.js": { branch: 90, branchesHit: 9 } },
    unloadedFiles: [],
  }, null, 2), "utf8");

  const floorRun = await spawnGate(["--lcov", lcov, "--baseline", floorBaseline, "--report-only"]);
  assert.equal(floorRun.code, 0, floorRun.stderr);
  const floorSummary = JSON.parse(floorRun.stdout);
  assert.deepEqual(
    floorSummary.failures.filter((entry) => entry.rule === "directory-branches-hit-loss"),
    [],
  );
  const directoryFloor = floorSummary.informational.find(
    (entry) => entry.rule === "directory-branch-floor" && entry.directory === "src/analysis",
  );
  assert.ok(directoryFloor, "expected directory-branch-floor for src/analysis");
  assert.equal(directoryFloor.branch, 50);
  assert.equal(directoryFloor.floor, 89.5);
  assert.equal(directoryFloor.delta, -40);
  assert.deepEqual(directoryFloor.contributors, [
    { file: "src/analysis/metrics.js", branch: 50, previousBranch: 90, lostBranches: 8 },
  ]);
});

test("CLI gives infrastructure failures precedence and refuses fail-only test updates", async (t) => {
  const directory = await tempDirectory(t);
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");
  const baseline = join(directory, "baseline.json");
  const original = `${JSON.stringify({
    kind: "ecolab.coverage-baseline",
    schemaVersion: "1.1.0",
    expectedTests: 720,
    jitter: 0,
    margin: 0.5,
    overall: { branch: 33.33 },
    directories: {
      "src/analysis": { branch: 50, branchesFound: 2, branchesHit: 1 },
      "src/cli": { branch: 25, branchesFound: 4, branchesHit: 1 },
      "src/app": { branch: null, branchesFound: 0, branchesHit: 0 },
    },
    files: {},
    unloadedFiles: [],
  }, null, 2)}\n`;
  await writeFile(baseline, original, "utf8");

  const cancelledReport = join(directory, "cancelled-report.txt");
  await writeFile(cancelledReport, [
    "\u2139 tests 708",
    "\u2139 pass 705",
    "\u2139 fail 2",
    "\u2139 cancelled 1",
    "\u2139 skipped 1",
  ].join("\n"), "utf8");

  const cancelled = await spawnGate([
    "--lcov", lcov,
    "--baseline", baseline,
    "--tests-report", cancelledReport,
    "--report-only",
  ]);
  assert.equal(cancelled.code, 0, cancelled.stderr);
  const cancelledSummary = JSON.parse(cancelled.stdout);
  const cancelledRules = cancelledSummary.failures.map((entry) => entry.rule);
  assert.ok(
    cancelledRules.includes("infrastructure-failure"),
    `expected infrastructure-failure, received ${cancelledRules.join(",")}`,
  );
  assert.ok(!cancelledRules.includes("suite-incomplete"));
  assert.ok(!cancelledRules.includes("directory-branches-hit-loss"));
  assert.ok(!cancelledRules.includes("file-branches-hit-loss"));
  assert.ok(!cancelledRules.includes("directory-branch-floor"));
  assert.ok(!cancelledRules.includes("overall-branch-floor"));
  assert.deepEqual(cancelledSummary.informational, []);

  const failReport = join(directory, "fail-report.txt");
  await writeFile(failReport, [
    "\u2139 tests 708",
    "\u2139 pass 706",
    "\u2139 fail 2",
    "\u2139 cancelled 0",
    "\u2139 skipped 0",
  ].join("\n"), "utf8");

  const refused = await spawnGate([
    "--tests-report", failReport,
    "--baseline", baseline,
    "--update-tests",
  ]);
  assert.equal(refused.code, 2);
  assert.match(refused.stderr, /refusing to record 708 tests/u);
  assert.equal(await readFile(baseline, "utf8"), original, "the baseline must be untouched");
});
