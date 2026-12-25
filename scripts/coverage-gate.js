/**
 * Coverage ratchet gate.
 *
 * Reads an lcov report produced by `node --test --experimental-test-coverage
 * --test-reporter=lcov` (Node 20.19.0 supports that reporter; verified, so no
 * text-report parsing and no dependency is needed) and compares per-directory
 * aggregates against a committed baseline.
 *
 * Floors are derived, not chosen by hand: floor = baseline - jitter - margin.
 * `jitter` is the measured run-to-run spread recorded in
 * docs/coverage-report.md; `margin` defaults to 0.5pp. The suggested floors in
 * that document are deliberately NOT used: they sit below most files' current
 * values and would let real regressions through.
 *
 * Rules:
 *   1. Per-directory branch hits must not fall below the baseline.
 *   2. Per-file branch hits must not fall below the baseline.
 *   3. A production file that is loaded must not report 0% line coverage.
 *   4. The set of never-loaded production files must not grow.
 *
 * Rules 1 and 2 count *hit* branches, not percentages. Five runs of one commit
 * keep branch hits fixed while the branch denominator moves by up to 14 slots
 * (docs/coverage-report.md, "分支分母翻转的根因"), so a percentage floor fires
 * on arithmetic the commit did not cause. Percentage and denominator changes
 * are still printed and still recorded, but as information: only a lost hit
 * fails the build.
 *
 * The baseline is only ever rewritten with an explicit --update, so a coverage
 * change is always a reviewed diff rather than an automatic slide. The expected
 * test count has its own switch, --update-tests, which rewrites nothing else:
 * raising it is a separate, reviewable commit, and a suite that grows only warns
 * until someone raises it. A refactor that deletes covered code lowers hits on
 * purpose, and is accepted only through --allow-loss=<n> --reason "<text>",
 * which bounds the loss, requires the reason, and records both in the baseline.
 *
 * Usage:
 *   node scripts/coverage-gate.js --lcov coverage.lcov [--report-only]
 *   node scripts/coverage-gate.js --lcov coverage.lcov --update
 *   node scripts/coverage-gate.js --tests-report coverage-report.txt --update-tests
 *   node scripts/coverage-gate.js --lcov coverage.lcov --allow-loss=12 --reason "removed the dead fallback in export.js"
 */

import { readFile, writeFile, readdir } from "node:fs/promises";
import { realpathSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const projectRoot = fileURLToPath(new URL("../", import.meta.url));
const BASELINE_PATH = path.join(projectRoot, "data/derived/coverage-baseline.json");

/** Directories that get their own floor, in reporting order. */
export const TRACKED_DIRECTORIES = Object.freeze([
  "src/analysis",
  "src/app",
  "src/app/research",
  "src/app/workers",
  "src/cli",
  "src/model",
  "src/registry",
  "src/experiment",
  "src",
  "scripts/benchmarks",
]);

/** Production roots that must be present in the report. */
const PRODUCTION_ROOTS = Object.freeze(["src", "scripts"]);

const VALUE_OPTIONS = new Set([
  "lcov", "baseline", "tests-report", "allow-loss", "reason", "jitter", "margin", "expected-tests",
]);
const FLAG_OPTIONS = new Set(["report-only", "update", "update-tests", "allow-lower-tests"]);

let parsedArguments = null;

function parseArguments(argv) {
  const values = new Map();
  const flags = new Set();
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    if (!argument.startsWith("--")) throw new Error(`unexpected argument: ${argument}`);
    const equals = argument.indexOf("=");
    const name = equals === -1 ? argument.slice(2) : argument.slice(2, equals);
    if (FLAG_OPTIONS.has(name)) {
      if (equals !== -1) throw new Error(`--${name} does not take a value`);
      flags.add(name);
      continue;
    }
    if (!VALUE_OPTIONS.has(name)) throw new Error(`unknown option: --${name}`);
    let value;
    if (equals !== -1) {
      value = argument.slice(equals + 1);
    } else {
      value = argv[index + 1];
      if (value === undefined || value.startsWith("--")) throw new Error(`--${name} needs a value`);
      index += 1;
    }
    if (value === "") throw new Error(`--${name} needs a non-empty value`);
    values.set(name, value);
  }
  return { values, flags };
}

function optionValue(name) {
  return parsedArguments.values.get(name) ?? null;
}

function hasFlag(name) {
  return parsedArguments.flags.has(name);
}

/**
 * Parse an lcov tracefile into per-file records.
 *
 * A file can appear in more than one record — the runner emits
 * `src/app/version.js` twice on every run — and the six totals below are "how
 * many distinct X does this file have", not "how many times was X executed".
 * So a duplicate record is merged with max, not with sum: summing reports more
 * hit branches than exist, and keeping the last record instead would silently
 * retain whichever process finished last. That matters because branch hits are
 * the metric the gate now fails on; an undercount is a false positive.
 */
export function parseLcov(text) {
  const files = new Map();
  const totals = ["linesFound", "linesHit", "branchesFound", "branchesHit", "functionsFound", "functionsHit"];
  let current = null;
  let duplicateOf = null;
  for (const rawLine of text.split("\n")) {
    const line = rawLine.trim();
    if (line === "") continue;
    if (line === "end_of_record") {
      if (current !== null && duplicateOf !== null) {
        for (const key of totals) current[key] = Math.max(current[key], duplicateOf[key]);
      }
      current = null;
      duplicateOf = null;
      continue;
    }
    if (line.startsWith("SF:")) {
      const name = normalize(line.slice(3));
      duplicateOf = files.get(name) ?? null;
      current = { file: name, linesFound: 0, linesHit: 0, branchesFound: 0, branchesHit: 0, functionsFound: 0, functionsHit: 0 };
      files.set(name, current);
      continue;
    }
    if (current === null) continue;
    const colon = line.indexOf(":");
    if (colon === -1) continue;
    const tag = line.slice(0, colon);
    const value = line.slice(colon + 1);
    switch (tag) {
      case "LF": current.linesFound = Number(value); break;
      case "LH": current.linesHit = Number(value); break;
      case "BRF": current.branchesFound = Number(value); break;
      case "BRH": current.branchesHit = Number(value); break;
      case "FNF": current.functionsFound = Number(value); break;
      case "FNH": current.functionsHit = Number(value); break;
      default: break;
    }
  }
  return files;
}

/** Directory a file belongs to, using the longest matching tracked prefix. */
export function directoryOf(file) {
  const normalized = normalize(file);
  let best = null;
  for (const directory of TRACKED_DIRECTORIES) {
    if (normalized === directory || normalized.startsWith(`${directory}/`)) {
      if (best === null || directory.length > best.length) best = directory;
    }
  }
  return best;
}

function percent(hit, found) {
  return found === 0 ? null : (hit / found) * 100;
}

function round(value) {
  return value === null ? null : Math.round(value * 100) / 100;
}

/** Aggregate file records into directory buckets. */
export function aggregate(files) {
  const buckets = new Map();
  const ensure = (directory) => {
    if (!buckets.has(directory)) {
      buckets.set(directory, {
        directory,
        files: 0,
        linesFound: 0, linesHit: 0,
        branchesFound: 0, branchesHit: 0,
        functionsFound: 0, functionsHit: 0,
      });
    }
    return buckets.get(directory);
  };
  for (const record of files.values()) {
    const directory = directoryOf(record.file);
    if (directory === null) continue;
    const bucket = ensure(directory);
    bucket.files += 1;
    bucket.linesFound += record.linesFound;
    bucket.linesHit += record.linesHit;
    bucket.branchesFound += record.branchesFound;
    bucket.branchesHit += record.branchesHit;
    bucket.functionsFound += record.functionsFound;
    bucket.functionsHit += record.functionsHit;
  }
  const totals = {
    directory: "all",
    files: 0,
    linesFound: 0, linesHit: 0,
    branchesFound: 0, branchesHit: 0,
    functionsFound: 0, functionsHit: 0,
  };
  for (const bucket of buckets.values()) {
    for (const key of ["files", "linesFound", "linesHit", "branchesFound", "branchesHit", "functionsFound", "functionsHit"]) {
      totals[key] += bucket[key];
    }
  }
  const describe = (bucket) => ({
    directory: bucket.directory,
    files: bucket.files,
    line: round(percent(bucket.linesHit, bucket.linesFound)),
    branch: round(percent(bucket.branchesHit, bucket.branchesFound)),
    function: round(percent(bucket.functionsHit, bucket.functionsFound)),
    linesFound: bucket.linesFound,
    branchesFound: bucket.branchesFound,
    // Recorded because it, not the percentage, is what the gate fails on: the
    // denominator moves between runs of the same commit while this does not.
    branchesHit: bucket.branchesHit,
  });
  const directories = {};
  for (const directory of TRACKED_DIRECTORIES) {
    if (buckets.has(directory)) directories[directory] = describe(buckets.get(directory));
  }
  return { directories, overall: describe(totals) };
}

/** Every production file on disk, relative to the project root. */
export async function listProductionFiles() {
  const found = [];
  async function walk(relative) {
    const absolute = path.join(projectRoot, relative);
    const entries = await readdir(absolute, { withFileTypes: true });
    for (const entry of entries) {
      const child = `${relative}/${entry.name}`;
      if (entry.isDirectory()) {
        if (entry.name === "tests" || entry.name === "node_modules") continue;
        await walk(child);
        continue;
      }
      if (!entry.name.endsWith(".js")) continue;
      if (entry.name.endsWith(".test.js")) continue;
      found.push(child);
    }
  }
  for (const root of PRODUCTION_ROOTS) await walk(root);
  return found.sort();
}

/**
 * Read the test-run summary that sits next to the lcov file.
 *
 * Coverage is only comparable when the suite actually finished. Under
 * instrumentation `kill-workflow.test.js` and `research-replay.test.js` have
 * been observed to blow the 600 s per-test budget; the run then reports 632
 * instead of 650 tests and coverage collapses to 54% line / 75% branch. That
 * is not a regression, it is an unfinished run, and a gate that cannot tell
 * them apart is worse than no gate.
 */
export function parseTestSummary(text) {
  const summary = { tests: null, pass: null, fail: null, cancelled: null, skipped: null };
  for (const line of text.split("\n")) {
    // The TAP reporter prefixes with "#", the spec reporter with "\u2139".
    // Accept both: the artifact is whatever reporter the workflow chose, and a
    // silent parse failure would disable the suite-completeness rule.
    const match = /^(?:#|\u2139)\s+(tests|pass|fail|cancelled|skipped)\s+(\d+)\s*$/.exec(line.trim());
    if (match) summary[match[1]] = Number(match[2]);
  }
  // A summary without fail/cancelled cannot prove the run finished; treating
  // the missing counts as zero would let a truncated report raise expectedTests.
  if (summary.tests === null || summary.fail === null || summary.cancelled === null) return null;
  return summary;
}

function normalize(file) {
  const normalized = file.replaceAll("\\", "/");
  if (path.isAbsolute(normalized)) return path.relative(projectRoot, normalized).replaceAll("\\", "/");
  return normalized.replace(/^(?:\.\/)+/u, "");
}

function readErrorDetail(error) {
  return error?.code ?? error?.message ?? String(error);
}

async function readInputFile(target, label) {
  let stats;
  try {
    stats = statSync(target);
  } catch (error) {
    if (error?.code === "ENOENT") return { error: `${label} not found: ${target}` };
    return { error: `${label} could not be read: ${target} (${readErrorDetail(error)})` };
  }
  if (!stats.isFile()) return { error: `${label} is not a regular file: ${target}` };
  try {
    return { text: await readFile(target, "utf8") };
  } catch (error) {
    return { error: `${label} could not be read: ${target} (${readErrorDetail(error)})` };
  }
}

function parseNonNegativeNumber(raw) {
  if (typeof raw === "number") return Number.isFinite(raw) && raw >= 0 ? raw : null;
  if (typeof raw !== "string" || raw.trim() === "") return null;
  const value = Number(raw);
  return Number.isFinite(value) && value >= 0 ? value : null;
}

function baselineNumber(baseline, key, fallback) {
  if (baseline !== null && Object.hasOwn(baseline, key)) return baseline[key];
  return fallback;
}

async function loadBaseline(explicitPath = null) {
  const target = explicitPath ?? BASELINE_PATH;
  let stats;
  try {
    stats = statSync(target);
  } catch (error) {
    if (error?.code === "ENOENT") return { baseline: null, target };
    return { error: `baseline could not be read: ${target} (${readErrorDetail(error)})`, target };
  }
  if (!stats.isFile()) return { error: `baseline is not a regular file: ${target}`, target };
  let text;
  try {
    text = await readFile(target, "utf8");
  } catch (error) {
    return { error: `baseline could not be read: ${target} (${readErrorDetail(error)})`, target };
  }
  try {
    const parsed = JSON.parse(text);
    if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) {
      return { error: `baseline is not a JSON object: ${target}`, target };
    }
    return { baseline: parsed, target };
  } catch (error) {
    return { error: `baseline is not valid JSON: ${target} (${error.message})`, target };
  }
}

async function writeBaselineFile(target, document) {
  try {
    await writeFile(target, `${JSON.stringify(document, null, 2)}\n`, "utf8");
    return null;
  } catch (error) {
    return `could not write baseline ${target}: ${readErrorDetail(error)}`;
  }
}

function floorFor(entry, { jitter, margin }) {
  if (entry === null || entry === undefined || entry.branch === null || entry.branch === undefined) return null;
  return round(entry.branch - jitter - margin);
}

/** Files that contributed the most lost branch hits in a directory. */
function worstContributors(files, directory, baselineFiles) {
  return [...files.values()]
    .filter((record) => directoryOf(normalize(record.file)) === directory)
    .map((record) => {
      const previous = baselineFiles?.[normalize(record.file)];
      const current = percent(record.branchesHit, record.branchesFound);
      return {
        file: normalize(record.file),
        branch: round(current),
        previousBranch: previous?.branch ?? null,
        lostBranches: previous ? previous.branchesHit - record.branchesHit : null,
      };
    })
    .filter((entry) => entry.previousBranch !== null && entry.branch < entry.previousBranch)
    .sort((left, right) => (right.lostBranches ?? 0) - (left.lostBranches ?? 0))
    .slice(0, 5);
}

/**
 * Files that lost branch hits in a directory, largest loss first.
 *
 * This is the message that makes a hit-based failure actionable: it has to name
 * the file and the count, because "the directory dropped 0.11pp" sends the
 * reader looking for a regression that may be a denominator change instead.
 * Files that vanished from the report are included with their full previous
 * count, since a deleted file is the largest possible loss.
 */
function lostHitContributors(currentByFile, directory, baselineFiles) {
  const contributors = [];
  for (const [file, previous] of Object.entries(baselineFiles ?? {})) {
    if (directoryOf(file) !== directory) continue;
    if (typeof previous?.branchesHit !== "number") continue;
    const current = currentByFile.get(file)?.branchesHit ?? 0;
    if (current < previous.branchesHit) {
      contributors.push({ file, branchesHit: current, previousBranchesHit: previous.branchesHit, lost: previous.branchesHit - current });
    }
  }
  return contributors.sort((left, right) => right.lost - left.lost).slice(0, 10);
}

async function main() {
  try {
    parsedArguments = parseArguments(process.argv.slice(2));
  } catch (error) {
    console.error(`coverage-gate: ${error.message}`);
    process.exitCode = 2;
    return;
  }
  const lcovPath = optionValue("lcov") ?? path.join(projectRoot, "coverage.lcov");
  const baselinePath = optionValue("baseline");
  const reportOnly = hasFlag("report-only");
  const update = hasFlag("update");
  const updateTests = hasFlag("update-tests");
  const allowLowerTests = hasFlag("allow-lower-tests");
  const allowLossRaw = optionValue("allow-loss");
  const reason = optionValue("reason");
  const testsReportPath = optionValue("tests-report");
  let runSummary = null;
  if (testsReportPath !== null) {
    const report = await readInputFile(testsReportPath, "tests report");
    if (report.error) {
      console.error(`coverage-gate: ${report.error}`);
      process.exitCode = 2;
      return;
    }
    runSummary = parseTestSummary(report.text);
    if (runSummary === null) {
      console.error(`coverage-gate: could not parse a test summary from ${testsReportPath}; expected tests, fail and cancelled counts from the runner's spec or TAP output.`);
      process.exitCode = 2;
      return;
    }
  }

  // Baseline-writing operations must be explicit and must not ride along with
  // each other or with report-only mode. Checked before any branch returns so
  // --allow-loss --update-tests cannot slip past the guard.
  if (allowLossRaw !== null && (update || updateTests)) {
    console.error("coverage-gate: --allow-loss rewrites the baseline itself; do not combine it with --update or --update-tests.");
    process.exitCode = 2;
    return;
  }
  if (update && updateTests) {
    console.error("coverage-gate: --update and --update-tests must be separate commits; run one at a time.");
    process.exitCode = 2;
    return;
  }
  if (reportOnly && (update || updateTests || allowLossRaw !== null)) {
    console.error("coverage-gate: --report-only cannot be combined with --update, --update-tests or --allow-loss; those rewrite the baseline.");
    process.exitCode = 2;
    return;
  }
  if (allowLowerTests && !updateTests) {
    console.error("coverage-gate: --allow-lower-tests only applies with --update-tests.");
    process.exitCode = 2;
    return;
  }

  // Raising the expected test count is deliberately its own operation and its
  // own commit. Rewriting it through --update would silently move every floor
  // at the same time, which is exactly the change nobody would review.
  if (updateTests) {
    const baselineLoad = await loadBaseline(baselinePath);
    if (baselineLoad.error) {
      console.error(`coverage-gate: ${baselineLoad.error}`);
      process.exitCode = 2;
      return;
    }
    const baseline = baselineLoad.baseline;
    if (baseline === null) {
      console.error("coverage-gate: no baseline committed; nothing to raise.");
      process.exitCode = 2;
      return;
    }
    if (runSummary === null || runSummary.tests === null) {
      console.error("coverage-gate: --update-tests needs --tests-report pointing at the runner's spec output.");
      process.exitCode = 2;
      return;
    }
    // A run that lost files cannot tell us how many tests exist. Recording its
    // count would lower the expectation to the size of the accident.
    if ((runSummary.cancelled ?? 0) > 0 || (runSummary.fail ?? 0) > 0) {
      console.error(`coverage-gate: refusing to record ${runSummary.tests} tests from an incomplete run (fail=${runSummary.fail}, cancelled=${runSummary.cancelled}).`);
      process.exitCode = 2;
      return;
    }
    const previous = baseline.expectedTests ?? null;
    if (previous !== null && runSummary.tests < previous && !allowLowerTests) {
      console.error(`coverage-gate: refusing to lower expectedTests from ${previous} to ${runSummary.tests}; pass --allow-lower-tests --reason "<why tests were removed>" to confirm an intentional removal.`);
      process.exitCode = 2;
      return;
    }
    if (previous !== null && runSummary.tests < previous && allowLowerTests) {
      if (reason === null || reason.trim() === "") {
        console.error("coverage-gate: --allow-lower-tests needs --reason \"<why tests were removed>\".");
        process.exitCode = 2;
        return;
      }
      const allowances = Array.isArray(baseline.testCountAllowances) ? baseline.testCountAllowances : [];
      allowances.push({ from: previous, to: runSummary.tests, reason: reason.trim(), nodeVersion: process.version });
      baseline.testCountAllowances = allowances;
    }
    baseline.expectedTests = runSummary.tests;
    const target = baselineLoad.target;
    const writeError = await writeBaselineFile(target, baseline);
    if (writeError) {
      console.error(`coverage-gate: ${writeError}`);
      process.exitCode = 2;
      return;
    }
    console.log(`coverage-gate: expectedTests ${previous ?? "unset"} -> ${runSummary.tests} in ${path.relative(projectRoot, target)}; coverage numbers untouched.`);
    return;
  }

  const lcov = await readInputFile(lcovPath, "lcov report");
  if (lcov.error) {
    console.error(`coverage-gate: ${lcov.error}`);
    process.exitCode = 2;
    return;
  }
  const files = parseLcov(lcov.text);
  const { directories, overall } = aggregate(files);
  const production = await listProductionFiles();
  const loaded = new Set([...files.keys()].map(normalize));
  const unloaded = production.filter((file) => !loaded.has(file));

  if (update) {
    const baselineLoad = await loadBaseline(baselinePath);
    if (baselineLoad.error) {
      console.error(`coverage-gate: ${baselineLoad.error}`);
      process.exitCode = 2;
      return;
    }
    const baseline = baselineLoad.baseline;
    const jitter = parseNonNegativeNumber(optionValue("jitter") ?? baselineNumber(baseline, "jitter", 0.2));
    const margin = parseNonNegativeNumber(optionValue("margin") ?? baselineNumber(baseline, "margin", 0.5));
    if (jitter === null || margin === null) {
      console.error("coverage-gate: --jitter and --margin must be non-negative numbers.");
      process.exitCode = 2;
      return;
    }
    if (runSummary !== null && ((runSummary.cancelled ?? 0) > 0 || (runSummary.fail ?? 0) > 0)) {
      console.error(`coverage-gate: refusing to record coverage from an incomplete run (fail=${runSummary.fail}, cancelled=${runSummary.cancelled}).`);
      process.exitCode = 2;
      return;
    }
    if (runSummary !== null && baseline?.expectedTests > 0 && runSummary.tests < baseline.expectedTests) {
      console.error(`coverage-gate: refusing to record coverage from a run with ${runSummary.tests} tests, below the baseline's ${baseline.expectedTests}.`);
      process.exitCode = 2;
      return;
    }
    const perFile = {};
    for (const record of files.values()) {
      const name = normalize(record.file);
      if (!production.includes(name)) continue;
      perFile[name] = {
        line: round(percent(record.linesHit, record.linesFound)),
        branch: round(percent(record.branchesHit, record.branchesFound)),
        function: round(percent(record.functionsHit, record.functionsFound)),
        branchesHit: record.branchesHit,
      };
    }
    const document = {
      kind: "ecolab.coverage-baseline",
      // 1.1.0 adds branchesHit to the directory entries. Before that the hit
      // count had to be reconstructed from the percentage, which is exactly the
      // rounding the gate now refuses to depend on.
      schemaVersion: "1.1.0",
      generatedBy: "scripts/coverage-gate.js --update",
      nodeVersion: process.version,
      expectedTests: baseline?.expectedTests ?? runSummary?.tests ?? null,
      note: "Branch hits are the enforced metric (per directory and per file); percentages and branchesFound are recorded for reading only. "
        + "Floors are baseline - jitter - margin and are now informational. Only rewrite with an explicit --update and a reviewed diff. "
        + "overall covers TRACKED_DIRECTORIES only, so it is not the runner's \"all files\" line: "
        + "bin/ and scripts/ outside benchmarks are excluded on purpose.",
      jitter,
      margin,
      overall,
      directories,
      files: perFile,
      unloadedFiles: unloaded,
      ...(Array.isArray(baseline?.lossAllowances) && baseline.lossAllowances.length > 0 ? { lossAllowances: baseline.lossAllowances } : {}),
    };
    const target = baselineLoad.target;
    const writeError = await writeBaselineFile(target, document);
    if (writeError) {
      console.error(`coverage-gate: ${writeError}`);
      process.exitCode = 2;
      return;
    }
    console.log(`coverage-gate: baseline written to ${path.relative(projectRoot, target)}`);
    return;
  }

  // A refactor can delete code that was covered, which lowers branch hits
  // without any test regressing. That is a legitimate loss, but it must be
  // declared, bounded and reasoned — otherwise "hits may not fall" quietly
  // becomes "hits may fall", which is no rule at all. So the loss is accepted
  // only through an explicit ceiling and a written reason, and the ceiling is
  // recorded in the baseline next to the loss it paid for.
  if (allowLossRaw !== null) {
    const allowLoss = Number(allowLossRaw);
    if (!Number.isInteger(allowLoss) || allowLoss < 0) {
      console.error(`coverage-gate: --allow-loss needs a whole number of branch hits, got "${allowLossRaw}".`);
      process.exitCode = 2;
      return;
    }
    if (reason === null || reason.trim() === "") {
      console.error("coverage-gate: --allow-loss needs --reason \"<why the covered code was removed>\".");
      process.exitCode = 2;
      return;
    }
    if (runSummary !== null && ((runSummary.cancelled ?? 0) > 0 || (runSummary.fail ?? 0) > 0)) {
      console.error(`coverage-gate: refusing to re-record hits from an incomplete run (fail=${runSummary.fail}, cancelled=${runSummary.cancelled}).`);
      process.exitCode = 2;
      return;
    }
    const baselineLoad = await loadBaseline(baselinePath);
    if (baselineLoad.error) {
      console.error(`coverage-gate: ${baselineLoad.error}`);
      process.exitCode = 2;
      return;
    }
    const baseline = baselineLoad.baseline;
    if (baseline === null) {
      console.error("coverage-gate: no baseline committed; there is nothing to lose against.");
      process.exitCode = 2;
      return;
    }
    if (runSummary !== null && baseline.expectedTests > 0 && runSummary.tests < baseline.expectedTests) {
      console.error(`coverage-gate: refusing to re-record hits from an incomplete run (tests=${runSummary.tests}, expected=${baseline.expectedTests}).`);
      process.exitCode = 2;
      return;
    }
    const currentByFile = new Map([...files.values()].map((record) => [normalize(record.file), record]));
    const losses = [];
    for (const [file, previous] of Object.entries(baseline.files ?? {})) {
      if (typeof previous?.branchesHit !== "number") continue;
      const current = currentByFile.get(file)?.branchesHit ?? 0;
      if (current < previous.branchesHit) losses.push({ file, previousBranchesHit: previous.branchesHit, branchesHit: current, lost: previous.branchesHit - current });
    }
    // Directory totals include test files, which are not in baseline.files.
    // Counting both and taking the larger bound keeps a test-file loss from
    // slipping past the declared ceiling.
    const directoryLosses = [];
    for (const [directory, previous] of Object.entries(baseline.directories ?? {})) {
      if (typeof previous?.branchesHit !== "number") continue;
      const current = directories[directory]?.branchesHit ?? 0;
      if (current < previous.branchesHit) {
        directoryLosses.push({ directory, previousBranchesHit: previous.branchesHit, branchesHit: current, lost: previous.branchesHit - current });
      }
    }
    const fileLost = losses.reduce((sum, entry) => sum + entry.lost, 0);
    const directoryLost = directoryLosses.reduce((sum, entry) => sum + entry.lost, 0);
    const totalLost = Math.max(fileLost, directoryLost);
    if (totalLost === 0) {
      console.error("coverage-gate: no branch hits were lost; --allow-loss is only for a declared loss (use --update to re-record a changed baseline).");
      process.exitCode = 2;
      return;
    }
    if (totalLost > allowLoss) {
      console.error(`coverage-gate: ${totalLost} branch hit(s) were lost but --allow-loss is ${allowLoss}. Declared loss cannot exceed the ceiling.`);
      for (const entry of losses.sort((left, right) => right.lost - left.lost).slice(0, 10)) {
        console.error(`coverage-gate:   ${entry.file}: ${entry.previousBranchesHit} -> ${entry.branchesHit} (-${entry.lost})`);
      }
      for (const entry of directoryLosses.sort((left, right) => right.lost - left.lost).slice(0, 10)) {
        console.error(`coverage-gate:   ${entry.directory}: ${entry.previousBranchesHit} -> ${entry.branchesHit} (-${entry.lost})`);
      }
      process.exitCode = 1;
      return;
    }

    const perFile = {};
    for (const record of files.values()) {
      const name = normalize(record.file);
      if (!production.includes(name)) continue;
      perFile[name] = {
        line: round(percent(record.linesHit, record.linesFound)),
        branch: round(percent(record.branchesHit, record.branchesFound)),
        function: round(percent(record.functionsHit, record.functionsFound)),
        branchesHit: record.branchesHit,
      };
    }
    const allowances = Array.isArray(baseline.lossAllowances) ? baseline.lossAllowances : [];
    allowances.push({
      allowed: allowLoss,
      lost: totalLost,
      reason: reason.trim(),
      nodeVersion: process.version,
      tests: runSummary?.tests ?? null,
      files: losses.sort((left, right) => right.lost - left.lost),
      directories: directoryLosses.sort((left, right) => right.lost - left.lost),
    });
    const document = {
      ...baseline,
      kind: "ecolab.coverage-baseline",
      schemaVersion: "1.1.0",
      generatedBy: "scripts/coverage-gate.js --allow-loss",
      nodeVersion: process.version,
      expectedTests: baseline.expectedTests ?? null,
      overall,
      directories,
      files: perFile,
      // Never grow the allow-list here: a new unloaded file must stay a
      // failure until a reviewed --update records it. Shrinking is safe.
      unloadedFiles: (baseline.unloadedFiles ?? []).filter((file) => unloaded.includes(file)),
      lossAllowances: allowances,
    };
    const target = baselineLoad.target;
    const writeError = await writeBaselineFile(target, document);
    if (writeError) {
      console.error(`coverage-gate: ${writeError}`);
      process.exitCode = 2;
      return;
    }
    console.log(`coverage-gate: accepted ${totalLost} lost branch hit(s) of ${allowLoss} allowed; reason recorded: ${reason.trim()}`);
    for (const entry of losses.sort((left, right) => right.lost - left.lost)) {
      console.log(`coverage-gate:   ${entry.file}: ${entry.previousBranchesHit} -> ${entry.branchesHit} (-${entry.lost})`);
    }
    return;
  }

  const baselineLoad = await loadBaseline(baselinePath);
  if (baselineLoad.error) {
    console.error(`coverage-gate: ${baselineLoad.error}`);
    process.exitCode = 2;
    return;
  }
  const baseline = baselineLoad.baseline;
  if (baseline === null) {
    if (reportOnly) {
      // Report-only must not turn a missing baseline into a red build: the
      // first lcov-producing CI run is what records it. Be loud about it so it
      // cannot be forgotten.
      console.error("coverage-gate: NO BASELINE COMMITTED. Floors were not evaluated.");
      console.error("coverage-gate: record it once with: node scripts/coverage-gate.js --lcov coverage.lcov --tests-report coverage-report.txt --update");
      console.log(JSON.stringify({ kind: "ecolab.coverage-gate", mode: "report-only", baseline: null, failures: [] }, null, 2));
      return;
    }
    console.error("coverage-gate: no baseline committed; run with --update once and commit the result.");
    process.exitCode = 2;
    return;
  }
  const jitter = parseNonNegativeNumber(optionValue("jitter") ?? baselineNumber(baseline, "jitter", 0));
  const margin = parseNonNegativeNumber(optionValue("margin") ?? baselineNumber(baseline, "margin", 0.5));
  const expectedTests = Number(optionValue("expected-tests") ?? baseline.expectedTests ?? 0);
  if (jitter === null || margin === null) {
    console.error("coverage-gate: --jitter and --margin must be non-negative numbers.");
    process.exitCode = 2;
    return;
  }
  if (!Number.isInteger(expectedTests) || expectedTests < 0) {
    console.error(`coverage-gate: expectedTests must be a non-negative whole number, got "${optionValue("expected-tests") ?? baseline.expectedTests}".`);
    process.exitCode = 2;
    return;
  }
  const failures = [];

  // The test-count check is one-sided on its own: it can see a suite that
  // shrank, never one that grew. A suite that grew is not a failure — new tests
  // are the point — but it silently widens the gap the next shrink has to cross,
  // so say it out loud and ask for --update-tests.
  const warnings = [];
  if (runSummary !== null && runSummary.tests !== null && expectedTests > 0 && runSummary.tests > expectedTests) {
    warnings.push({
      rule: "tests-exceed-expected",
      message: `the suite ran ${runSummary.tests} tests but the baseline records ${expectedTests}. `
        + `Raise it with --update-tests; until then a loss of up to ${runSummary.tests - expectedTests} test(s) is invisible.`,
    });
  }
  const allowedUnloaded = new Set(baseline.unloadedFiles ?? []);
  for (const file of allowedUnloaded) {
    if (!unloaded.includes(file)) {
      warnings.push({
        rule: "stale-unloaded-allowlist",
        file,
        message: `${file} is listed in the baseline unloaded allow-list but is now loaded; remove it with --update.`,
      });
    }
  }

  // Cancelled and timed-out work is an infrastructure failure, not a coverage
  // regression. A file that is cancelled stops contributing coverage, so its
  // numbers are not comparable with a complete run; reporting a floor breach on
  // top of it would be a second, louder false alarm. Keep the two apart.
  const infrastructureFailure = runSummary !== null && runSummary.cancelled !== null && runSummary.cancelled > 0;
  const incomplete = runSummary !== null && (
    (runSummary.fail !== null && runSummary.fail > 0)
    || (expectedTests > 0 && runSummary.tests !== null && runSummary.tests < expectedTests)
  );
  if (infrastructureFailure) {
    failures.push({
      rule: "infrastructure-failure",
      directory: "all",
      message: `${runSummary.cancelled} test file(s) were cancelled or timed out (tests=${runSummary.tests}, fail=${runSummary.fail}). `
        + "This is an infrastructure failure: coverage is not comparable and no floor was evaluated.",
    });
  }
  if (incomplete && !infrastructureFailure) {
    failures.push({
      rule: "suite-incomplete",
      directory: "all",
      message: `the suite did not finish: tests=${runSummary.tests}, fail=${runSummary.fail}, expected=${expectedTests || "unset"}. `
        + "Coverage is not comparable with the baseline; fix the timeout before reading any floor.",
    });
  }

  const skipFloors = incomplete || infrastructureFailure;
  const currentByFile = new Map([...files.values()].map((record) => [normalize(record.file), record]));
  // Percentages and denominators are reported, never enforced. Five runs of the
  // same commit keep branch hits fixed while the branch denominator moves by up
  // to 14 slots, so a percentage threshold fires on arithmetic the commit did
  // not cause. The hit count is the part that only moves when coverage does.
  const informational = [];

  for (const [directory, current] of Object.entries(directories)) {
    const previous = baseline.directories?.[directory] ?? null;
    if (skipFloors) continue;
    if (previous === null) {
      failures.push({ rule: "new-directory", directory, message: `directory ${directory} has no baseline; record it with --update` });
      continue;
    }

    const floor = floorFor(previous, { jitter, margin });
    if (floor !== null && current.branch !== null && current.branch < floor) {
      informational.push({
        rule: "directory-branch-floor",
        directory,
        branch: current.branch,
        floor,
        delta: round(current.branch - (previous.branch ?? 0)),
        branchesFound: current.branchesFound,
        previousBranchesFound: previous.branchesFound ?? null,
        contributors: worstContributors(files, directory, baseline.files),
        note: "informational only: the denominator moved, the hit count did not",
      });
    } else if (previous.branch !== null && previous.branch !== undefined && current.branch !== null && current.branch !== previous.branch) {
      informational.push({
        rule: "directory-branch-percent",
        directory,
        branch: current.branch,
        previousBranch: previous.branch,
        branchesFound: current.branchesFound,
        previousBranchesFound: previous.branchesFound ?? null,
        delta: round(current.branch - previous.branch),
      });
    }

    if (typeof previous.branchesHit === "number" && current.branchesHit < previous.branchesHit) {
      failures.push({
        rule: "directory-branches-hit-loss",
        directory,
        branchesHit: current.branchesHit,
        previousBranchesHit: previous.branchesHit,
        lost: previous.branchesHit - current.branchesHit,
        branchesFound: current.branchesFound,
        previousBranchesFound: previous.branchesFound ?? null,
        contributors: lostHitContributors(currentByFile, directory, baseline.files),
        message: `${directory} hit ${current.branchesHit} branches, down from ${previous.branchesHit} (-${previous.branchesHit - current.branchesHit}).`,
      });
    }
  }

  // The same rule one level down, because a directory total can hide a file
  // that lost hits while another file gained them.
  for (const [file, previous] of Object.entries(baseline.files ?? {})) {
    if (skipFloors) break;
    if (typeof previous?.branchesHit !== "number") continue;
    const currentHits = currentByFile.get(file)?.branchesHit ?? 0;
    if (currentHits < previous.branchesHit) {
      failures.push({
        rule: "file-branches-hit-loss",
        directory: directoryOf(file) ?? "all",
        file,
        branchesHit: currentHits,
        previousBranchesHit: previous.branchesHit,
        lost: previous.branchesHit - currentHits,
        message: `${file} hit ${currentHits} branches, down from ${previous.branchesHit} (-${previous.branchesHit - currentHits}).`,
      });
    }
  }

  // A directory that disappears from the report is a regression too: its tests
  // either failed or stopped being discovered. Silence here would let the
  // weakest directory vanish without a trace.
  for (const directory of Object.keys(baseline.directories ?? {})) {
    if (skipFloors) break;
    if (!(directory in directories)) {
      failures.push({
        rule: "directory-missing",
        directory,
        message: `${directory} produced no coverage records at all; its tests did not run or were not discovered`,
      });
    }
  }

  const overallFloor = floorFor(baseline.overall, { jitter, margin });
  if (!skipFloors && overallFloor !== null && overall.branch !== null && overall.branch < overallFloor) {
    informational.push({
      rule: "overall-branch-floor",
      directory: "all",
      branch: overall.branch,
      floor: overallFloor,
      delta: round(overall.branch - (baseline.overall?.branch ?? 0)),
      branchesFound: overall.branchesFound,
      previousBranchesFound: baseline.overall?.branchesFound ?? null,
      note: "informational only: the denominator moved, the hit count did not",
    });
  }

  if (!skipFloors) {
    for (const record of files.values()) {
      const name = normalize(record.file);
      if (!production.includes(name)) continue;
      if (record.linesFound > 0 && record.linesHit === 0) {
        failures.push({ rule: "zero-coverage-file", directory: directoryOf(name) ?? "all", file: name, message: `${name} is loaded but reports 0% line coverage` });
      }
    }

    for (const file of unloaded) {
      if (!allowedUnloaded.has(file)) {
        failures.push({ rule: "new-unloaded-file", directory: directoryOf(file) ?? "all", file, message: `${file} is not loaded by any test and is not in the baseline allow-list` });
      }
    }
  }

  const summary = {
    kind: "ecolab.coverage-gate",
    mode: reportOnly ? "report-only" : "enforcing",
    nodeVersion: process.version,
    jitter,
    margin,
    overall,
    directories,
    unloadedFiles: unloaded,
    testSummary: runSummary,
    warnings,
    informational,
    failures,
  };
  console.log(JSON.stringify(summary, null, 2));

  for (const warning of warnings) {
    console.error(`coverage-gate: warning (${warning.rule}): ${warning.message}`);
  }

  // Printed so a reader can see that the old percentage rule would have fired
  // here and that the new rule did not. Silence would look like the check was
  // removed rather than replaced.
  for (const entry of informational) {
    if (entry.rule === "directory-branch-floor" || entry.rule === "overall-branch-floor") {
      const sign = entry.delta >= 0 ? "+" : "";
      console.error(`coverage-gate: info (${entry.rule}): ${entry.directory} branch ${entry.branch.toFixed(2)}% < floor ${entry.floor.toFixed(2)}% `
        + `(${sign}${entry.delta.toFixed(2)}pp vs baseline, branchesFound ${entry.previousBranchesFound} -> ${entry.branchesFound}). Not a failure: hits decide.`);
    }
  }

  if (failures.length === 0) {
    console.error("coverage-gate: OK — no branch-hit, file or unloaded-set regression.");
    return;
  }
  console.error(`coverage-gate: ${failures.length} failure(s)`);
  for (const failure of failures) {
    if (failure.rule === "directory-branches-hit-loss") {
      console.error(`  ${failure.directory}: ${failure.branchesHit} branch hits, down from ${failure.previousBranchesHit} (-${failure.lost}); `
        + `branchesFound ${failure.previousBranchesFound} -> ${failure.branchesFound}`);
      for (const contributor of failure.contributors ?? []) {
        console.error(`    ${contributor.file}: ${contributor.previousBranchesHit} -> ${contributor.branchesHit} (-${contributor.lost})`);
      }
    } else if (failure.rule === "file-branches-hit-loss") {
      console.error(`  ${failure.file}: ${failure.branchesHit} branch hits, down from ${failure.previousBranchesHit} (-${failure.lost})`);
    } else if (failure.rule === "infrastructure-failure") {
      console.error(`  infrastructure failure: ${failure.message}`);
    } else if (failure.rule === "suite-incomplete") {
      console.error(`  suite incomplete: ${failure.message}`);
    } else {
      console.error(`  ${failure.message}`);
    }
  }
  if (!reportOnly) {
    // Set the code and return rather than calling process.exit(): exiting
    // mid-write truncates the JSON summary on a pipe (8192-byte boundary),
    // which would hide the very diagnostics the gate exists to print.
    process.exitCode = 1;
    return;
  }
  console.error("coverage-gate: report-only, not failing the build.");
}

function isMainModule() {
  if (!process.argv[1]) return false;
  try {
    return realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url));
  } catch {
    return false;
  }
}

if (isMainModule()) {
  await main();
}
