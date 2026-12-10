/**
 * Tests for the coverage ratchet gate.
 *
 * The gate is only useful if its arithmetic is boring and its failure messages
 * are specific, so these tests pin the lcov parser, the directory bucketing and
 * the floor arithmetic directly rather than through a full coverage run.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { aggregate, directoryOf, parseLcov } from "../coverage-gate.js";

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

test("parseLcov reads per-file line, branch and function totals", () => {
  const files = parseLcov(TRACE);
  assert.equal(files.size, 3);
  const metrics = files.get("src/analysis/metrics.js");
  assert.deepEqual(
    { linesFound: metrics.linesFound, linesHit: metrics.linesHit, branchesFound: metrics.branchesFound, branchesHit: metrics.branchesHit },
    { linesFound: 2, linesHit: 1, branchesFound: 2, branchesHit: 1 },
  );
  const replay = files.get("src/cli/replay.js");
  assert.equal(replay.branchesFound, 4);
  assert.equal(replay.functionsHit, 2);
});

test("parseLcov ignores records that appear before any SF line", () => {
  const files = parseLcov(["LF:99", "LH:99", "SF:src/model/version.js", "LF:1", "LH:1", "end_of_record"].join("\n"));
  assert.equal(files.size, 1);
  assert.equal(files.get("src/model/version.js").linesFound, 1);
});

test("directoryOf assigns a file to the longest matching tracked directory", () => {
  assert.equal(directoryOf("src/app/research/dataset-loader.js"), "src/app/research");
  assert.equal(directoryOf("src/app/workers/analysis-worker.js"), "src/app/workers");
  assert.equal(directoryOf("src/app/main.js"), "src/app");
  assert.equal(directoryOf("src/analysis.js"), "src");
  assert.equal(directoryOf("scripts/benchmarks/lib/csv.js"), "scripts/benchmarks");
  assert.equal(directoryOf("docs/readme.md"), null);
});

test("aggregate sums each directory and the overall totals", () => {
  const { directories, overall } = aggregate(parseLcov(TRACE));
  assert.deepEqual(directories["src/analysis"], {
    directory: "src/analysis",
    files: 1,
    line: 50,
    branch: 50,
    function: 100,
    linesFound: 2,
    branchesFound: 2,
    // Recorded because it, not the percentage, is what the gate fails on.
    branchesHit: 1,
  });
  assert.equal(directories["src/cli"].branch, 25);
  assert.equal(directories["src/cli"].branchesHit, 1);
  // A file with no branches reports null rather than a misleading 100%.
  assert.equal(directories["src/app"].branch, null);
  assert.equal(overall.branch, 33.33);
  assert.equal(overall.line, 91.67);
  assert.equal(overall.branchesHit, 2);
});

test("a file that appears in two records is merged with max, not summed or overwritten", () => {
  // The runner emits src/app/version.js twice on every real run. These totals
  // are "how many distinct branches does this file have", so summing reports
  // more hit branches than exist and keeping the last record drops the first.
  const trace = [
    "SF:src/app/version.js", "BRF:3", "BRH:1", "LF:2", "LH:2", "end_of_record",
    "SF:src/app/version.js", "BRF:3", "BRH:2", "LF:2", "LH:2", "end_of_record",
  ].join("\n");
  const files = parseLcov(trace);
  assert.equal(files.size, 1);
  assert.equal(files.get("src/app/version.js").branchesHit, 2);
  assert.equal(files.get("src/app/version.js").branchesFound, 3);
  assert.ok(files.get("src/app/version.js").branchesHit <= files.get("src/app/version.js").branchesFound);
});

test("the gate refuses to run without a baseline instead of passing silently", async () => {
  const { writeFile, mkdtemp } = await import("node:fs/promises");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const { spawn } = await import("node:child_process");
  const directory = await mkdtemp(join(tmpdir(), "ecolab-gate-"));
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");
  const run = await spawnGate(["--lcov", lcov, "--baseline", join(directory, "absent.json")]);
  assert.equal(run.code, 2);
  assert.match(run.stderr, /no baseline committed/u);
});

test("the gate fails a directory that loses branch hits and names the files", async () => {
  const { writeFile, mkdtemp } = await import("node:fs/promises");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const directory = await mkdtemp(join(tmpdir(), "ecolab-gate-"));
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");
  const baseline = join(directory, "baseline.json");
  await writeFile(baseline, JSON.stringify({
    kind: "ecolab.coverage-baseline",
    jitter: 0,
    margin: 0.5,
    overall: { branch: 33.33 },
    directories: {
      "src/analysis": { branch: 90, branchesFound: 20, branchesHit: 9 },
      "src/cli": { branch: 25, branchesFound: 4, branchesHit: 1 },
      "src/app": { branch: null, branchesFound: 0, branchesHit: 0 },
    },
    files: { "src/analysis/metrics.js": { branch: 90, branchesHit: 9 } },
    unloadedFiles: [],
  }), "utf8");

  const run = await spawnGate(["--lcov", lcov, "--baseline", baseline]);
  assert.equal(run.code, 1);
  const summary = JSON.parse(run.stdout);
  const failure = summary.failures.find((entry) => entry.rule === "directory-branches-hit-loss");
  assert.ok(failure, "expected a directory branch-hit loss");
  assert.equal(failure.directory, "src/analysis");
  assert.equal(failure.branchesHit, 1);
  assert.equal(failure.previousBranchesHit, 9);
  assert.equal(failure.lost, 8);
  assert.deepEqual(failure.contributors.map((entry) => [entry.file, entry.lost]), [["src/analysis/metrics.js", 8]]);
  assert.match(run.stderr, /src\/analysis: 1 branch hits, down from 9 \(-8\)/u);
  assert.match(run.stderr, /metrics\.js: 9 -> 1 \(-8\)/u);

  // The same loss is reported per file, because a directory total can hide a
  // file that lost hits while another gained them.
  const perFile = summary.failures.find((entry) => entry.rule === "file-branches-hit-loss");
  assert.ok(perFile, "expected a per-file branch-hit loss");
  assert.equal(perFile.file, "src/analysis/metrics.js");
  assert.equal(perFile.lost, 8);
});

test("a percentage drop with unchanged hits is information, not a failure", async () => {
  // This is the false positive that motivated the rule: the same commit, the
  // same hits, a larger branch denominator. The old percentage floor fired on
  // it; the hit rule must not.
  const { writeFile, mkdtemp } = await import("node:fs/promises");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const directory = await mkdtemp(join(tmpdir(), "ecolab-gate-"));
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");
  const baseline = join(directory, "baseline.json");
  await writeFile(baseline, JSON.stringify({
    kind: "ecolab.coverage-baseline",
    jitter: 0.2,
    margin: 0.5,
    overall: { branch: 33.33 },
    directories: {
      // 90% on a denominator of 10 is 9 hits; the run below has the same 1 hit
      // as TRACE but the percentage reads 50%. Only the denominator moved.
      "src/analysis": { branch: 90, branchesFound: 10, branchesHit: 1 },
      "src/cli": { branch: 25, branchesFound: 4, branchesHit: 1 },
      "src/app": { branch: null, branchesFound: 0, branchesHit: 0 },
    },
    files: { "src/analysis/metrics.js": { branch: 90, branchesHit: 1 } },
    unloadedFiles: [],
  }), "utf8");

  const run = await spawnGate(["--lcov", lcov, "--baseline", baseline]);
  const summary = JSON.parse(run.stdout);
  const rules = summary.failures.map((entry) => entry.rule);
  assert.ok(!rules.includes("directory-branches-hit-loss"), "equal hits must not fail");
  assert.ok(!rules.includes("file-branches-hit-loss"), "equal hits must not fail");

  const info = summary.informational.find((entry) => entry.rule === "directory-branch-floor");
  assert.ok(info, "the old percentage rule should still be reported");
  assert.equal(info.branch, 50);
  // 90 - jitter 0.2 - margin 0.5
  assert.equal(info.floor, 89.3);
  assert.equal(info.branchesFound, 2);
  assert.match(run.stderr, /info \(directory-branch-floor\).*Not a failure: hits decide/u);
});

test("report-only mode records the same failures without failing the build", async () => {
  const { writeFile, mkdtemp } = await import("node:fs/promises");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const directory = await mkdtemp(join(tmpdir(), "ecolab-gate-"));
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");
  const baseline = join(directory, "baseline.json");
  await writeFile(baseline, JSON.stringify({
    kind: "ecolab.coverage-baseline",
    jitter: 0,
    margin: 0.5,
    overall: { branch: 33.33 },
    directories: { "src/analysis": { branch: 90 }, "src/cli": { branch: 25 }, "src/app": { branch: null } },
    files: {},
    unloadedFiles: [],
  }), "utf8");

  const run = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--report-only"]);
  assert.equal(run.code, 0);
  const summary = JSON.parse(run.stdout);
  assert.equal(summary.mode, "report-only");
  assert.ok(summary.failures.length > 0);
  assert.match(run.stderr, /report-only, not failing the build/u);
});

async function spawnGate(args) {
  const { spawn } = await import("node:child_process");
  const { fileURLToPath } = await import("node:url");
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

test("parseTestSummary reads the runner's own counts", async () => {
  const { parseTestSummary } = await import("../coverage-gate.js");
  const summary = parseTestSummary([
    "# tests 650",
    "# suites 0",
    "# pass 649",
    "# fail 0",
    "# cancelled 0",
    "# skipped 1",
    "# todo 0",
    "# duration_ms 532123.4",
  ].join("\n"));
  assert.deepEqual(summary, { tests: 650, pass: 649, fail: 0, cancelled: 0, skipped: 1 });
});

test("an unfinished suite is reported as such instead of as a coverage regression", async () => {
  const { writeFile, mkdtemp } = await import("node:fs/promises");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const directory = await mkdtemp(join(tmpdir(), "ecolab-gate-"));
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");
  const report = join(directory, "coverage-report.txt");
  // The observed shape of a timed-out run: fewer tests, two failures.
  await writeFile(report, ["# tests 637", "# pass 634", "# fail 2", "# cancelled 0", "# skipped 1"].join("\n"), "utf8");
  const baseline = join(directory, "baseline.json");
  await writeFile(baseline, JSON.stringify({
    kind: "ecolab.coverage-baseline",
    jitter: 0.2,
    margin: 0.5,
    expectedTests: 650,
    overall: { branch: 99 },
    directories: { "src/analysis": { branch: 99 }, "src/cli": { branch: 99 }, "src/app": { branch: null } },
    files: {},
    unloadedFiles: [],
  }), "utf8");

  const run = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--tests-report", report, "--report-only"]);
  assert.equal(run.code, 0);
  const summary = JSON.parse(run.stdout);
  const rules = summary.failures.map((entry) => entry.rule);
  assert.ok(rules.includes("suite-incomplete"), `expected suite-incomplete, received ${rules.join(",")}`);
  // The hit rules must NOT fire on an unfinished run: that would be a false
  // regression on top of a real timeout.
  assert.ok(!rules.includes("directory-branches-hit-loss"));
  assert.ok(!rules.includes("file-branches-hit-loss"));
  assert.ok(!rules.includes("directory-branch-floor"));
  assert.ok(!rules.includes("overall-branch-floor"));
  assert.match(run.stderr, /suite incomplete: the suite did not finish: tests=637, fail=2, expected=650/u);
});

test("a directory that disappears from the report fails instead of passing silently", async () => {
  const { writeFile, mkdtemp } = await import("node:fs/promises");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const directory = await mkdtemp(join(tmpdir(), "ecolab-gate-"));
  const lcov = join(directory, "coverage.lcov");
  // src/cli is simply absent: its tests did not run or were not discovered.
  await writeFile(lcov, TRACE.replace(/SF:src\/cli\/replay\.js[\s\S]*?end_of_record\n?/u, ""), "utf8");
  const baseline = join(directory, "baseline.json");
  await writeFile(baseline, JSON.stringify({
    kind: "ecolab.coverage-baseline",
    jitter: 0.2,
    margin: 0.5,
    overall: { branch: 33.33 },
    directories: { "src/analysis": { branch: 50 }, "src/cli": { branch: 25 }, "src/app": { branch: null } },
    files: {},
    unloadedFiles: ["src/cli/replay.js"],
  }), "utf8");

  const run = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--report-only"]);
  const summary = JSON.parse(run.stdout);
  const missing = summary.failures.find((entry) => entry.rule === "directory-missing");
  assert.ok(missing, `expected directory-missing, received ${summary.failures.map((f) => f.rule).join(",")}`);
  assert.equal(missing.directory, "src/cli");
  assert.match(run.stderr, /src\/cli produced no coverage records at all/u);
});

test("a cancelled run is an infrastructure failure, not a coverage drop", async () => {
  const { writeFile, mkdtemp } = await import("node:fs/promises");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const directory = await mkdtemp(join(tmpdir(), "ecolab-gate-"));
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");
  const report = join(directory, "coverage-report.txt");
  // The shape observed when a file hits the 600 s budget: tests missing,
  // fail 0, cancelled 2, and coverage far below the baseline.
  await writeFile(report, [
    "\u2139 tests 708",
    "\u2139 pass 705",
    "\u2139 fail 0",
    "\u2139 cancelled 2",
    "\u2139 skipped 1",
  ].join("\n"), "utf8");
  const baseline = join(directory, "baseline.json");
  await writeFile(baseline, JSON.stringify({
    kind: "ecolab.coverage-baseline",
    jitter: 0.2,
    margin: 0.5,
    expectedTests: 720,
    overall: { branch: 99 },
    directories: { "src/analysis": { branch: 99 }, "src/cli": { branch: 99 }, "src/app": { branch: null } },
    files: {},
    unloadedFiles: [],
  }), "utf8");

  const run = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--tests-report", report, "--report-only"]);
  const summary = JSON.parse(run.stdout);
  const rules = summary.failures.map((entry) => entry.rule);
  assert.ok(rules.includes("infrastructure-failure"), `expected infrastructure-failure, received ${rules.join(",")}`);
  // Neither a hit loss, a floor breach nor a duplicate "incomplete" finding:
  // one cause, one finding, and it must not read as a coverage regression.
  assert.ok(!rules.includes("directory-branches-hit-loss"));
  assert.ok(!rules.includes("file-branches-hit-loss"));
  assert.ok(!rules.includes("directory-branch-floor"));
  assert.ok(!rules.includes("overall-branch-floor"));
  assert.ok(!rules.includes("suite-incomplete"));
  assert.match(run.stderr, /infrastructure failure: 2 test file\(s\) were cancelled or timed out/u);
});

// The test count is the one number in the baseline that is expected to change
// often. It gets its own switch so raising it cannot drag the floors along, and
// its own refusal path so a run that lost files cannot lower it by accident.
test("--update-tests raises only expectedTests and leaves every coverage number alone", async () => {
  const { writeFile, mkdtemp, readFile } = await import("node:fs/promises");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const directory = await mkdtemp(join(tmpdir(), "ecolab-gate-"));
  const baseline = join(directory, "baseline.json");
  const before = {
    kind: "ecolab.coverage-baseline",
    schemaVersion: "1.0.0",
    nodeVersion: "v20.19.0",
    expectedTests: 720,
    jitter: 0.2,
    margin: 0.5,
    overall: { directory: "all", line: 92.38, branch: 84.34, function: 95.19 },
    directories: { "src/analysis": { directory: "src/analysis", branch: 83.7 } },
    files: { "src/analysis/metrics.js": { line: 90, branch: 90, function: 90, branchesHit: 9 } },
    unloadedFiles: ["scripts/audit-data.js"],
  };
  await writeFile(baseline, JSON.stringify(before, null, 2), "utf8");
  const report = join(directory, "coverage-report.txt");
  await writeFile(report, ["ℹ tests 725", "ℹ pass 724", "ℹ fail 0", "ℹ cancelled 0", "ℹ skipped 1"].join("\n"), "utf8");

  const run = await spawnGate(["--tests-report", report, "--baseline", baseline, "--update-tests"]);
  assert.equal(run.code, 0);
  assert.match(run.stdout, /expectedTests 720 -> 725/u);
  const after = JSON.parse(await readFile(baseline, "utf8"));
  assert.equal(after.expectedTests, 725);
  assert.deepEqual({ ...after, expectedTests: 720 }, before, "only expectedTests may change");
});

test("--update-tests refuses to record the test count of an incomplete run", async () => {
  const { writeFile, mkdtemp, readFile } = await import("node:fs/promises");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const directory = await mkdtemp(join(tmpdir(), "ecolab-gate-"));
  const baseline = join(directory, "baseline.json");
  const original = `${JSON.stringify({ expectedTests: 720, jitter: 0.2, margin: 0.5 }, null, 2)}\n`;
  await writeFile(baseline, original, "utf8");
  const report = join(directory, "coverage-report.txt");
  await writeFile(report, ["ℹ tests 708", "ℹ pass 705", "ℹ fail 0", "ℹ cancelled 2", "ℹ skipped 1"].join("\n"), "utf8");

  const run = await spawnGate(["--tests-report", report, "--baseline", baseline, "--update-tests"]);
  assert.equal(run.code, 2);
  assert.match(run.stderr, /refusing to record 708 tests/u);
  assert.equal(await readFile(baseline, "utf8"), original, "the baseline must be untouched");
});

test("--update-tests without a readable test report exits instead of writing null", async () => {
  const { writeFile, mkdtemp, readFile } = await import("node:fs/promises");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const directory = await mkdtemp(join(tmpdir(), "ecolab-gate-"));
  const baseline = join(directory, "baseline.json");
  const original = `${JSON.stringify({ expectedTests: 720 }, null, 2)}\n`;
  await writeFile(baseline, original, "utf8");

  const run = await spawnGate(["--baseline", baseline, "--update-tests"]);
  assert.equal(run.code, 2);
  assert.match(run.stderr, /needs --tests-report/u);
  assert.equal(await readFile(baseline, "utf8"), original);
});

test("a suite larger than the baseline warns and asks for --update-tests instead of failing", async () => {
  const { writeFile, mkdtemp } = await import("node:fs/promises");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const directory = await mkdtemp(join(tmpdir(), "ecolab-gate-"));
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");
  const baseline = join(directory, "baseline.json");
  await writeFile(baseline, JSON.stringify({
    kind: "ecolab.coverage-baseline",
    expectedTests: 720,
    jitter: 0,
    margin: 0,
    overall: { branch: 33.33 },
    directories: { "src/analysis": { branch: 50 }, "src/cli": { branch: 25 }, "src/app": { branch: null } },
    files: {},
    unloadedFiles: [],
  }), "utf8");
  const report = join(directory, "coverage-report.txt");
  await writeFile(report, ["ℹ tests 725", "ℹ pass 724", "ℹ fail 0", "ℹ cancelled 0", "ℹ skipped 1"].join("\n"), "utf8");

  const run = await spawnGate(["--lcov", lcov, "--tests-report", report, "--baseline", baseline, "--report-only"]);
  assert.equal(run.code, 0);
  const summary = JSON.parse(run.stdout);
  // A bigger suite must not be read as an incomplete one; the only complaint it
  // earns is the warning that asks for --update-tests.
  assert.equal(summary.failures.filter((entry) => entry.rule === "suite-incomplete").length, 0);
  assert.equal(summary.warnings.length, 1);
  assert.equal(summary.warnings[0].rule, "tests-exceed-expected");
  assert.match(run.stderr, /warning \(tests-exceed-expected\)/u);
  assert.match(run.stderr, /loss of up to 5 test\(s\) is invisible/u);
});

async function baselineFixture(overrides = {}) {
  const { writeFile, mkdtemp } = await import("node:fs/promises");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const directory = await mkdtemp(join(tmpdir(), "ecolab-gate-"));
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");
  const baseline = join(directory, "baseline.json");
  await writeFile(baseline, JSON.stringify({
    kind: "ecolab.coverage-baseline",
    schemaVersion: "1.1.0",
    jitter: 0,
    margin: 0,
    overall: { branch: 33.33 },
    directories: {
      "src/analysis": { branch: 90, branchesFound: 20, branchesHit: 9 },
      "src/cli": { branch: 25, branchesFound: 4, branchesHit: 1 },
      "src/app": { branch: null, branchesFound: 0, branchesHit: 0 },
    },
    files: { "src/analysis/metrics.js": { branch: 90, branchesHit: 9 } },
    unloadedFiles: [],
    ...overrides,
  }), "utf8");
  return { directory, lcov, baseline };
}

test("--allow-loss accepts a bounded, reasoned loss and records it in the baseline", async () => {
  const { readFile } = await import("node:fs/promises");
  const { lcov, baseline } = await baselineFixture();

  // TRACE has 1 hit where the baseline records 9, so 8 hits were lost.
  const run = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--allow-loss=8", "--reason", "removed the dead fallback in metrics.js"]);
  assert.equal(run.code, 0, run.stderr);
  assert.match(run.stderr + run.stdout, /accepted 8 lost branch hit\(s\) of 8 allowed/u);

  const written = JSON.parse(await readFile(baseline, "utf8"));
  assert.equal(written.schemaVersion, "1.1.0");
  assert.equal(written.generatedBy, "scripts/coverage-gate.js --allow-loss");
  assert.equal(written.lossAllowances.length, 1);
  assert.equal(written.lossAllowances[0].allowed, 8);
  assert.equal(written.lossAllowances[0].lost, 8);
  assert.equal(written.lossAllowances[0].reason, "removed the dead fallback in metrics.js");
  assert.deepEqual(
    written.lossAllowances[0].files.map((entry) => [entry.file, entry.lost]),
    [["src/analysis/metrics.js", 8]],
  );
  // The new hits are recorded, so the next run compares against reality.
  assert.equal(written.files["src/analysis/metrics.js"].branchesHit, 1);
  assert.equal(written.directories["src/analysis"].branchesHit, 1);

  // And the re-recorded baseline now passes.
  const after = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--report-only"]);
  const summary = JSON.parse(after.stdout);
  assert.equal(summary.failures.filter((entry) => entry.rule.endsWith("branches-hit-loss")).length, 0);
});

test("--allow-loss refuses to accept more loss than its ceiling", async () => {
  const { readFile } = await import("node:fs/promises");
  const { lcov, baseline } = await baselineFixture();
  const before = await readFile(baseline, "utf8");

  const run = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--allow-loss=7", "--reason", "underestimated the removal"]);
  assert.equal(run.code, 1);
  assert.match(run.stderr, /8 branch hit\(s\) were lost but --allow-loss is 7/u);
  assert.match(run.stderr, /metrics\.js: 9 -> 1 \(-8\)/u);
  // A refused allowance must not touch the baseline.
  assert.equal(await readFile(baseline, "utf8"), before);
});

test("--allow-loss requires a reason, and will not ride along with --update", async () => {
  const { readFile } = await import("node:fs/promises");
  const { lcov, baseline } = await baselineFixture();
  const before = await readFile(baseline, "utf8");

  const noReason = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--allow-loss=8"]);
  assert.equal(noReason.code, 2);
  assert.match(noReason.stderr, /needs --reason/u);

  const blankReason = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--allow-loss=8", "--reason", "   "]);
  assert.equal(blankReason.code, 2);

  const withUpdate = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--allow-loss=8", "--reason", "x", "--update"]);
  assert.equal(withUpdate.code, 2);
  assert.match(withUpdate.stderr, /do not combine it with --update/u);

  const notAWholeNumber = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--allow-loss=1.5", "--reason", "x"]);
  assert.equal(notAWholeNumber.code, 2);

  assert.equal(await readFile(baseline, "utf8"), before);
});

test("--allow-loss refuses to re-record hits from an incomplete run", async () => {
  const { readFile, writeFile } = await import("node:fs/promises");
  const { join } = await import("node:path");
  const { directory, lcov, baseline } = await baselineFixture();
  const before = await readFile(baseline, "utf8");
  const report = join(directory, "coverage-report.txt");
  await writeFile(report, ["# tests 708", "# pass 705", "# fail 0", "# cancelled 2", "# skipped 1"].join("\n"), "utf8");

  const run = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--allow-loss=8", "--reason", "x", "--tests-report", report]);
  assert.equal(run.code, 2);
  assert.match(run.stderr, /refusing to re-record hits from an incomplete run/u);
  assert.equal(await readFile(baseline, "utf8"), before);
});
