/**
 * Regression tests for the R13 coverage-gate hardening.
 *
 * These pin the defects found in the audit: duplicate lcov records were
 * overwritten instead of merged, --allow-loss could rewrite expectedTests and
 * grow the unloaded allow-list, --update could wipe expectedTests and record an
 * incomplete run, --update-tests could lower the expectation silently, and
 * incomplete runs still emitted zero-coverage/new-unloaded findings.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, readFile, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { aggregate, directoryOf, parseLcov } from "../coverage-gate.js";

const TRACE = [
  "SF:src/analysis/metrics.js",
  "BRF:2",
  "BRH:1",
  "LF:2",
  "LH:1",
  "FNF:1",
  "FNH:1",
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

async function spawnGate(args) {
  const { spawn } = await import("node:child_process");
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

async function fixture(baselineOverrides = {}) {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-r13-gate-"));
  const lcov = join(directory, "coverage.lcov");
  await writeFile(lcov, TRACE, "utf8");
  const baseline = join(directory, "baseline.json");
  await writeFile(baseline, JSON.stringify({
    kind: "ecolab.coverage-baseline",
    schemaVersion: "1.1.0",
    jitter: 0,
    margin: 0,
    expectedTests: 720,
    overall: { branch: 33.33 },
    directories: {
      "src/analysis": { branch: 50, branchesFound: 2, branchesHit: 1 },
      "src/cli": { branch: 25, branchesFound: 4, branchesHit: 1 },
      "src/app": { branch: null, branchesFound: 0, branchesHit: 0 },
    },
    files: { "src/analysis/metrics.js": { branch: 50, branchesHit: 1 } },
    unloadedFiles: [],
    ...baselineOverrides,
  }, null, 2), "utf8");
  return { directory, lcov, baseline };
}

test("parseLcov merges duplicate records with max in either order and normalizes paths", () => {
  const trace = [
    "SF:src/app/version.js", "BRF:3", "BRH:2", "LF:2", "LH:2", "end_of_record",
    "SF:src/app/version.js", "BRF:3", "BRH:1", "LF:2", "LH:2", "end_of_record",
  ].join("\n");
  const files = parseLcov(trace);
  assert.equal(files.get("src/app/version.js").branchesHit, 2);
  assert.equal(files.get("src/app/version.js").branchesFound, 3);

  const absolute = fileURLToPath(new URL("../../src/cli/replay.js", import.meta.url));
  const normalized = parseLcov([
    "SF:./src/analysis/metrics.js", "BRF:2", "BRH:1", "LF:2", "LH:1", "end_of_record",
    `SF:${absolute}`, "BRF:4", "BRH:1", "LF:10", "LH:10", "end_of_record",
  ].join("\n"));
  assert.equal(directoryOf("./src/analysis/metrics.js"), "src/analysis");
  const { directories } = aggregate(normalized);
  assert.equal(directories["src/analysis"].branchesHit, 1);
  assert.equal(directories["src/cli"].branchesHit, 1);
});

test("--allow-loss preserves expectedTests and the unloaded allow-list, and refuses zero loss", async () => {
  const { lcov, baseline } = await fixture({
    expectedTests: 720,
    directories: {
      "src/analysis": { branch: 90, branchesFound: 20, branchesHit: 9 },
      "src/cli": { branch: 25, branchesFound: 4, branchesHit: 1 },
      "src/app": { branch: null, branchesFound: 0, branchesHit: 0 },
    },
    files: { "src/analysis/metrics.js": { branch: 90, branchesHit: 9 } },
    unloadedFiles: ["scripts/audit-data.js"],
  });
  const run = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--allow-loss=8", "--reason", "removed the dead fallback"]);
  assert.equal(run.code, 0, run.stderr);
  const written = JSON.parse(await readFile(baseline, "utf8"));
  assert.equal(written.expectedTests, 720);
  assert.deepEqual(written.unloadedFiles, ["scripts/audit-data.js"]);

  const report = join((await import("node:path")).dirname(baseline), "coverage-report.txt");
  await writeFile(report, ["# tests 700", "# pass 700", "# fail 0", "# cancelled 0", "# skipped 0"].join("\n"), "utf8");
  const before = await readFile(baseline, "utf8");
  const incomplete = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--allow-loss=8", "--reason", "x", "--tests-report", report]);
  assert.equal(incomplete.code, 2);
  assert.match(incomplete.stderr, /refusing to re-record hits from an incomplete run/u);
  assert.equal(await readFile(baseline, "utf8"), before);

  const matched = await fixture();
  const zero = await spawnGate(["--lcov", matched.lcov, "--baseline", matched.baseline, "--allow-loss=0", "--reason", "nothing changed"]);
  assert.equal(zero.code, 2);
  assert.match(zero.stderr, /no branch hits were lost/u);
});

test("--update-tests refuses to lower expectedTests unless explicitly allowed and reasoned", async () => {
  const { directory, baseline } = await fixture({ expectedTests: 720 });
  const report = join(directory, "coverage-report.txt");
  await writeFile(report, ["ℹ tests 700", "ℹ pass 700", "ℹ fail 0", "ℹ cancelled 0", "ℹ skipped 0"].join("\n"), "utf8");
  const before = await readFile(baseline, "utf8");

  const refused = await spawnGate(["--tests-report", report, "--baseline", baseline, "--update-tests"]);
  assert.equal(refused.code, 2);
  assert.match(refused.stderr, /refusing to lower expectedTests from 720 to 700/u);
  assert.equal(await readFile(baseline, "utf8"), before);

  const allowed = await spawnGate(["--tests-report", report, "--baseline", baseline, "--update-tests", "--allow-lower-tests", "--reason", "removed obsolete tests"]);
  assert.equal(allowed.code, 0, allowed.stderr);
  const written = JSON.parse(await readFile(baseline, "utf8"));
  assert.equal(written.expectedTests, 700);
  assert.equal(written.testCountAllowances.length, 1);
  assert.deepEqual(
    { from: written.testCountAllowances[0].from, to: written.testCountAllowances[0].to, reason: written.testCountAllowances[0].reason },
    { from: 720, to: 700, reason: "removed obsolete tests" },
  );

  const stray = await spawnGate(["--baseline", baseline, "--allow-lower-tests"]);
  assert.equal(stray.code, 2);
  assert.match(stray.stderr, /only applies with --update-tests/u);
});

test("--update preserves expectedTests and lossAllowances and refuses incomplete runs", async () => {
  const { directory, lcov, baseline } = await fixture({
    expectedTests: 720,
    lossAllowances: [{ allowed: 8, lost: 8, reason: "earlier removal", files: [] }],
  });
  const updated = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--update"]);
  assert.equal(updated.code, 0, updated.stderr);
  const written = JSON.parse(await readFile(baseline, "utf8"));
  assert.equal(written.expectedTests, 720);
  assert.equal(written.lossAllowances.length, 1);
  assert.equal(written.lossAllowances[0].reason, "earlier removal");

  const report = join(directory, "coverage-report.txt");
  await writeFile(report, ["ℹ tests 725", "ℹ pass 724", "ℹ fail 1", "ℹ cancelled 0", "ℹ skipped 0"].join("\n"), "utf8");
  const before = await readFile(baseline, "utf8");
  const incomplete = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--update", "--tests-report", report]);
  assert.equal(incomplete.code, 2);
  assert.match(incomplete.stderr, /refusing to record coverage from an incomplete run/u);
  assert.equal(await readFile(baseline, "utf8"), before);

  await writeFile(report, ["ℹ tests 700", "ℹ pass 700", "ℹ fail 0", "ℹ cancelled 0", "ℹ skipped 0"].join("\n"), "utf8");
  const shrunk = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--update", "--tests-report", report]);
  assert.equal(shrunk.code, 2);
  assert.match(shrunk.stderr, /below the baseline's 720/u);

  await writeFile(report, ["ℹ tests 725", "ℹ pass 724", "ℹ fail 0", "ℹ cancelled 0", "ℹ skipped 1"].join("\n"), "utf8");
  const grown = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--update", "--tests-report", report]);
  assert.equal(grown.code, 0, grown.stderr);
  assert.equal(JSON.parse(await readFile(baseline, "utf8")).expectedTests, 720);
});

test("argument validation rejects unknown options, missing values and unreadable test reports", async () => {
  const { directory, lcov, baseline } = await fixture();
  const unknown = await spawnGate(["--update-test"]);
  assert.equal(unknown.code, 2);
  assert.match(unknown.stderr, /unknown option: --update-test/u);

  const missingValue = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--reason", "--allow-loss=8"]);
  assert.equal(missingValue.code, 2);
  assert.match(missingValue.stderr, /--reason needs a value/u);

  const missingReport = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--tests-report", join(directory, "absent.txt")]);
  assert.equal(missingReport.code, 2);
  assert.match(missingReport.stderr, /tests report not found/u);

  const emptyReport = join(directory, "empty.txt");
  await writeFile(emptyReport, "", "utf8");
  const unparsed = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--tests-report", emptyReport]);
  assert.equal(unparsed.code, 2);
  assert.match(unparsed.stderr, /could not parse a test summary/u);

  const combined = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--allow-loss=8", "--reason", "x", "--update-tests"]);
  assert.equal(combined.code, 2);
  assert.match(combined.stderr, /do not combine it with --update or --update-tests/u);

  const reportOnlyUpdate = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--report-only", "--update"]);
  assert.equal(reportOnlyUpdate.code, 2);
  assert.match(reportOnlyUpdate.stderr, /report-only cannot be combined/u);
});

test("incomplete runs skip zero-coverage and new-unloaded rules, and stale allow-list entries warn", async () => {
  const { directory, lcov, baseline } = await fixture({ expectedTests: 650 });
  const report = join(directory, "coverage-report.txt");
  await writeFile(report, ["ℹ tests 637", "ℹ pass 634", "ℹ fail 2", "ℹ cancelled 0", "ℹ skipped 1"].join("\n"), "utf8");
  const incomplete = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--tests-report", report, "--report-only"]);
  assert.equal(incomplete.code, 0);
  const summary = JSON.parse(incomplete.stdout);
  const rules = summary.failures.map((entry) => entry.rule);
  assert.ok(rules.includes("suite-incomplete"));
  assert.ok(!rules.includes("new-unloaded-file"));
  assert.ok(!rules.includes("zero-coverage-file"));

  const stale = await fixture({ unloadedFiles: ["src/cli/replay.js"] });
  const staleRun = await spawnGate(["--lcov", stale.lcov, "--baseline", stale.baseline, "--report-only"]);
  assert.equal(staleRun.code, 0);
  const staleSummary = JSON.parse(staleRun.stdout);
  assert.ok(staleSummary.warnings.some((entry) => entry.rule === "stale-unloaded-allowlist" && entry.file === "src/cli/replay.js"));
});
