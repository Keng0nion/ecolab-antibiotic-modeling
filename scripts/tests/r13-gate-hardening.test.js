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
import { chmod, mkdtemp, readFile, symlink, writeFile } from "node:fs/promises";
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

async function spawnScript(script, args) {
  const { spawn } = await import("node:child_process");
  const root = fileURLToPath(new URL("../../", import.meta.url));
  return new Promise((resolveRun) => {
    const child = spawn(process.execPath, [script, ...args], { cwd: root });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (chunk) => { stdout += chunk; });
    child.stderr.on("data", (chunk) => { stderr += chunk; });
    child.on("close", (code) => resolveRun({ code, stdout, stderr }));
  });
}

async function spawnGate(args) {
  const gate = fileURLToPath(new URL("../coverage-gate.js", import.meta.url));
  return spawnScript(gate, args);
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

test("parseLcov deduplicates normalized paths and directoryOf strips repeated ./ prefixes", () => {
  const trace = [
    "SF:./src/analysis/metrics.js", "BRF:2", "BRH:1", "LF:2", "LH:1", "end_of_record",
    "SF:src/analysis/metrics.js", "BRF:2", "BRH:1", "LF:2", "LH:1", "end_of_record",
  ].join("\n");
  const files = parseLcov(trace);
  assert.equal(files.size, 1);
  assert.ok(files.has("src/analysis/metrics.js"));
  const { directories, overall } = aggregate(files);
  assert.equal(directories["src/analysis"].files, 1);
  assert.equal(directories["src/analysis"].branchesFound, 2);
  assert.equal(directories["src/analysis"].branchesHit, 1);
  assert.equal(overall.files, 1);
  assert.equal(overall.branchesFound, 2);
  assert.equal(overall.branchesHit, 1);

  const highFirst = parseLcov([
    "SF:./src/analysis/metrics.js", "BRF:2", "BRH:2", "LF:2", "LH:1", "end_of_record",
    "SF:src/analysis/metrics.js", "BRF:2", "BRH:1", "LF:2", "LH:1", "end_of_record",
  ].join("\n"));
  assert.equal(highFirst.size, 1);
  assert.equal(highFirst.get("src/analysis/metrics.js").branchesHit, 2);

  const backslash = parseLcov([
    "SF:src\\analysis\\metrics.js", "BRF:2", "BRH:1", "LF:2", "LH:1", "end_of_record",
    "SF:src/analysis/metrics.js", "BRF:2", "BRH:2", "LF:2", "LH:1", "end_of_record",
  ].join("\n"));
  assert.equal(backslash.size, 1);
  assert.equal(backslash.get("src/analysis/metrics.js").branchesHit, 2);

  const absolute = fileURLToPath(new URL("../../src/cli/replay.js", import.meta.url));
  const mixed = parseLcov([
    "SF:././src/cli/replay.js", "BRF:4", "BRH:1", "LF:10", "LH:10", "end_of_record",
    `SF:${absolute}`, "BRF:4", "BRH:3", "LF:10", "LH:10", "end_of_record",
  ].join("\n"));
  assert.equal(mixed.size, 1);
  assert.equal(mixed.get("src/cli/replay.js").branchesHit, 3);

  const reverse = parseLcov([
    `SF:${absolute}`, "BRF:4", "BRH:3", "LF:10", "LH:10", "end_of_record",
    "SF:././src/cli/replay.js", "BRF:4", "BRH:1", "LF:10", "LH:10", "end_of_record",
  ].join("\n"));
  assert.equal(reverse.size, 1);
  assert.equal(reverse.get("src/cli/replay.js").branchesHit, 3);
  assert.equal(directoryOf("././src/analysis/metrics.js"), "src/analysis");
  assert.equal(directoryOf("./././src/cli/replay.js"), "src/cli");
});

test("unreadable, directory and malformed inputs exit 2 with clear messages", async (t) => {
  const { directory, lcov, baseline } = await fixture();

  const lcovDir = await spawnGate(["--lcov", directory, "--baseline", baseline]);
  assert.equal(lcovDir.code, 2);
  assert.match(lcovDir.stderr, /lcov report is not a regular file/u);
  assert.doesNotMatch(lcovDir.stderr, /EISDIR/u);

  const reportDir = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--tests-report", directory]);
  assert.equal(reportDir.code, 2);
  assert.match(reportDir.stderr, /tests report is not a regular file/u);

  const baselineDir = await spawnGate(["--lcov", lcov, "--baseline", directory]);
  assert.equal(baselineDir.code, 2);
  assert.match(baselineDir.stderr, /baseline is not a regular file/u);

  const badBaseline = join(directory, "bad-baseline.json");
  await writeFile(badBaseline, "{ not json", "utf8");
  const badJson = await spawnGate(["--lcov", lcov, "--baseline", badBaseline]);
  assert.equal(badJson.code, 2);
  assert.match(badJson.stderr, /baseline is not valid JSON/u);
  assert.doesNotMatch(badJson.stderr, /SyntaxError/u);

  const badUpdate = await spawnGate(["--lcov", lcov, "--baseline", badBaseline, "--update"]);
  assert.equal(badUpdate.code, 2);
  assert.match(badUpdate.stderr, /baseline is not valid JSON/u);

  const arrayBaseline = join(directory, "array-baseline.json");
  await writeFile(arrayBaseline, "[]", "utf8");
  const badShape = await spawnGate(["--lcov", lcov, "--baseline", arrayBaseline]);
  assert.equal(badShape.code, 2);
  assert.match(badShape.stderr, /baseline is not a JSON object/u);

  const emptyBaseline = join(directory, "empty-baseline.json");
  await writeFile(emptyBaseline, "{}", "utf8");
  const emptyRun = await spawnGate(["--lcov", lcov, "--baseline", emptyBaseline, "--report-only"]);
  assert.equal(emptyRun.code, 0, emptyRun.stderr);
  assert.doesNotMatch(emptyRun.stderr, /TypeError/u);
  assert.equal(JSON.parse(emptyRun.stdout).kind, "ecolab.coverage-gate");

  const missingLcov = await spawnGate(["--lcov", join(directory, "absent.lcov"), "--baseline", baseline]);
  assert.equal(missingLcov.code, 2);
  assert.match(missingLcov.stderr, /lcov report not found/u);

  const writeDenied = await spawnGate(["--lcov", lcov, "--baseline", join(directory, "missing-dir", "baseline.json"), "--update"]);
  assert.equal(writeDenied.code, 2);
  assert.match(writeDenied.stderr, /could not write baseline/u);

  const report = join(directory, "coverage-report.txt");
  await writeFile(report, ["ℹ tests 725", "ℹ pass 725", "ℹ fail 0", "ℹ cancelled 0"].join("\n"), "utf8");
  const badUpdateTests = await spawnGate(["--tests-report", report, "--baseline", directory, "--update-tests"]);
  assert.equal(badUpdateTests.code, 2);
  assert.match(badUpdateTests.stderr, /baseline is not a regular file/u);

  if (process.getuid?.() === 0) {
    t.diagnostic("running as root; skipping mode-000 readability checks");
    return;
  }
  const unreadableLcov = join(directory, "unreadable.lcov");
  const unreadableBaseline = join(directory, "unreadable.json");
  const unreadableReport = join(directory, "unreadable-report.txt");
  await writeFile(unreadableLcov, TRACE, "utf8");
  await writeFile(unreadableBaseline, "{}", "utf8");
  await writeFile(unreadableReport, ["ℹ tests 725", "ℹ pass 725", "ℹ fail 0", "ℹ cancelled 0"].join("\n"), "utf8");
  await chmod(unreadableLcov, 0o000);
  await chmod(unreadableBaseline, 0o000);
  await chmod(unreadableReport, 0o000);
  try {
    const deniedLcov = await spawnGate(["--lcov", unreadableLcov, "--baseline", baseline]);
    assert.equal(deniedLcov.code, 2);
    assert.match(deniedLcov.stderr, /lcov report could not be read/u);

    const deniedBaseline = await spawnGate(["--lcov", lcov, "--baseline", unreadableBaseline]);
    assert.equal(deniedBaseline.code, 2);
    assert.match(deniedBaseline.stderr, /baseline could not be read/u);

    const deniedReport = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--tests-report", unreadableReport]);
    assert.equal(deniedReport.code, 2);
    assert.match(deniedReport.stderr, /tests report could not be read/u);
  } finally {
    await chmod(unreadableLcov, 0o600);
    await chmod(unreadableBaseline, 0o600);
    await chmod(unreadableReport, 0o600);
  }
});

test("--update validates jitter and margin before writing the baseline", async () => {
  const { directory, lcov, baseline } = await fixture();
  const before = await readFile(baseline, "utf8");
  for (const args of [
    ["--jitter", "abc"],
    ["--jitter=abc"],
    ["--margin", "-1"],
    ["--jitter", "-0.1"],
    ["--margin", "Infinity"],
  ]) {
    const run = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--update", ...args]);
    assert.equal(run.code, 2, `${args.join(" ")}: ${run.stderr}`);
    assert.match(run.stderr, /--jitter and --margin must be non-negative numbers/u);
    assert.equal(await readFile(baseline, "utf8"), before);
  }

  const badBaseline = join(directory, "bad-jitter.json");
  await writeFile(badBaseline, JSON.stringify({ jitter: "abc", margin: 0.5 }), "utf8");
  const fromBaseline = await spawnGate(["--lcov", lcov, "--baseline", badBaseline, "--update"]);
  assert.equal(fromBaseline.code, 2);
  assert.match(fromBaseline.stderr, /--jitter and --margin must be non-negative numbers/u);

  const nullJitter = join(directory, "null-jitter.json");
  await writeFile(nullJitter, JSON.stringify({ jitter: null, margin: 0.5 }), "utf8");
  const fromNull = await spawnGate(["--lcov", lcov, "--baseline", nullJitter, "--update"]);
  assert.equal(fromNull.code, 2);
  assert.match(fromNull.stderr, /--jitter and --margin must be non-negative numbers/u);

  const negativeMargin = join(directory, "negative-margin.json");
  await writeFile(negativeMargin, JSON.stringify({ jitter: 0.2, margin: -1 }), "utf8");
  const fromNegative = await spawnGate(["--lcov", lcov, "--baseline", negativeMargin, "--update"]);
  assert.equal(fromNegative.code, 2);
  assert.match(fromNegative.stderr, /--jitter and --margin must be non-negative numbers/u);

  const ok = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--update", "--jitter", "0", "--margin", "0"]);
  assert.equal(ok.code, 0, ok.stderr);
  const written = JSON.parse(await readFile(baseline, "utf8"));
  assert.equal(written.jitter, 0);
  assert.equal(written.margin, 0);
});

test("parseTestSummary rejects reports missing fail or cancelled counts", async () => {
  const { parseTestSummary } = await import("../coverage-gate.js");
  assert.equal(parseTestSummary(["ℹ tests 725", "ℹ pass 725"].join("\n")), null);
  assert.equal(parseTestSummary(["ℹ tests 725", "ℹ pass 725", "ℹ fail 0"].join("\n")), null);
  assert.equal(parseTestSummary(["ℹ tests 725", "ℹ pass 725", "ℹ cancelled 0"].join("\n")), null);
  assert.equal(parseTestSummary(["ℹ pass 725", "ℹ fail 0", "ℹ cancelled 0"].join("\n")), null);
  assert.equal(parseTestSummary(["# tests 725", "# pass 725"].join("\n")), null);
  assert.deepEqual(
    parseTestSummary(["ℹ tests 725", "ℹ pass 725", "ℹ fail 0", "ℹ cancelled 0"].join("\n")),
    { tests: 725, pass: 725, fail: 0, cancelled: 0, skipped: null },
  );

  const { directory, lcov, baseline } = await fixture({ expectedTests: 720 });
  const report = join(directory, "truncated-report.txt");
  await writeFile(report, ["ℹ tests 725", "ℹ pass 725"].join("\n"), "utf8");
  const before = await readFile(baseline, "utf8");
  const update = await spawnGate(["--tests-report", report, "--baseline", baseline, "--update-tests"]);
  assert.equal(update.code, 2);
  assert.match(update.stderr, /could not parse a test summary/u);
  assert.equal(await readFile(baseline, "utf8"), before);

  const gateRun = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--tests-report", report, "--report-only"]);
  assert.equal(gateRun.code, 2);
  assert.match(gateRun.stderr, /could not parse a test summary/u);

  const updateRun = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--update", "--tests-report", report]);
  assert.equal(updateRun.code, 2);
  assert.match(updateRun.stderr, /could not parse a test summary/u);

  const allowRun = await spawnGate(["--lcov", lcov, "--baseline", baseline, "--allow-loss=1", "--reason", "x", "--tests-report", report]);
  assert.equal(allowRun.code, 2);
  assert.match(allowRun.stderr, /could not parse a test summary/u);
});

test("coverage-gate runs when invoked through a symlink", async () => {
  const { directory, lcov, baseline } = await fixture();
  const gate = fileURLToPath(new URL("../coverage-gate.js", import.meta.url));
  const link = join(directory, "coverage-gate-link.js");
  await symlink(gate, link);
  const run = await spawnScript(link, ["--lcov", lcov, "--baseline", baseline, "--report-only"]);
  assert.equal(run.code, 0, run.stderr);
  const summary = JSON.parse(run.stdout);
  assert.equal(summary.kind, "ecolab.coverage-gate");
  assert.equal(summary.mode, "report-only");
});
