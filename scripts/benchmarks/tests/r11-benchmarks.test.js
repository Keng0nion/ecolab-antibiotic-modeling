/**
 * R11 benchmark invariant tests.
 *
 * Each benchmark script is run at most once at a minimal budget and cached, so
 * this file checks report contracts and CLI error paths without repeating the
 * full studies. All output goes to a mkdtemp directory; no repository file is
 * written.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync } from "node:fs";
import { copyFile, mkdir, mkdtemp, readFile, realpath, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { buildXlsx, columnLetters, workbookEntries } from "../../../src/app/tests/xlsx-fixture.js";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const benchmark = (name) => resolve(rootPath, "scripts/benchmarks", name);
const workspace = await realpath(await mkdtemp(join(tmpdir(), "ecolab-r11-benchmarks-")));

test.after(async () => {
  await rm(workspace, { recursive: true, force: true });
});

function runCli(scriptPath, args) {
  const result = spawnSync(process.execPath, [scriptPath, ...args], {
    cwd: rootPath,
    encoding: "utf8",
    maxBuffer: 16 * 1024 * 1024,
    timeout: 180_000,
  });
  return {
    status: result.status,
    signal: result.signal,
    stdout: result.stdout ?? "",
    stderr: result.stderr ?? "",
    error: result.error,
  };
}

const cliCache = new Map();
function runCliCached(scriptPath, args) {
  const key = `${scriptPath}\0${args.join("\0")}`;
  if (!cliCache.has(key)) cliCache.set(key, runCli(scriptPath, args));
  return cliCache.get(key);
}

async function runBenchmark(scriptName, args, outputName) {
  const outputPath = join(workspace, outputName);
  const result = runCli(benchmark(scriptName), [...args, "--json-out", outputPath]);
  assert.equal(result.error, undefined, `${scriptName} failed to start: ${result.error}`);
  assert.equal(result.status, 0, `${scriptName} exited ${result.status}: ${result.stderr}`);
  const text = await readFile(outputPath, "utf8");
  return { text, report: JSON.parse(text), outputPath };
}

const fileTextCache = new Map();
async function fileText(relativePath) {
  if (!fileTextCache.has(relativePath)) {
    fileTextCache.set(relativePath, readFile(resolve(rootPath, relativePath), "utf8"));
  }
  return fileTextCache.get(relativePath);
}

const fileShaCache = new Map();
async function fileSha256(relativePath) {
  if (!fileShaCache.has(relativePath)) {
    fileShaCache.set(relativePath, fileText(relativePath)
      .then((text) => createHash("sha256").update(text).digest("hex")));
  }
  return fileShaCache.get(relativePath);
}

let validateModule;
async function getValidateModule() {
  validateModule ??= import("../validate-bw25113-expanded.js");
  return validateModule;
}

function makeCurve(label, conditionId, qualityPass, times, values = times.map((_, index) => index / 100)) {
  return {
    label,
    conditionId,
    qualityPass,
    points: times.map((timeHours, index) => ({ timeHours, value: values[index] })),
  };
}

function escapeXml(value) {
  return String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

function sheetXmlFromRows(rows) {
  const rowXml = rows.map((row, rowIndex) => {
    const cells = row.map((value, columnIndex) => {
      if (value === null || value === undefined || value === "") return "";
      const reference = `${columnLetters(columnIndex)}${rowIndex + 1}`;
      return `<c r="${reference}" t="inlineStr"><is><t>${escapeXml(value)}</t></is></c>`;
    }).join("");
    return `<row r="${rowIndex + 1}">${cells}</row>`;
  }).join("");
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>`
    + `<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>${rowXml}</sheetData></worksheet>`;
}

async function writeWorkbook(filePath, rows) {
  const entries = workbookEntries({ sheetXml: sheetXmlFromRows(rows), sheetNames: ["Sheet1"] });
  await writeFile(filePath, buildXlsx(entries));
}

const evaluationRows = [
  ["Label", "Assay ID", "Condition ID", "K", "r", "K_info", "r_info", "", "", ""],
  ["", "", "", "", "", "", "", "", "K_info", ""],
  ["", "", "", "", "", "", "", "", "0", "highly reliable and used in the study"],
  ["", "", "", "", "", "", "", "", "1", "reliable with caveat"],
  ["", "", "", "", "", "", "", "", "r_info", ""],
  ["", "", "", "", "", "", "", "", "0", "reliable"],
  ["", "", "", "", "", "", "", "", "1", "unreliable"],
  ["Curve00001", "Round01_0001", "CondA", 1, 0.5, 0, 0],
  ["Curve00002", "Round01_0002", "CondA", 1, 0.4, 0, 1],
  ["Curve00003", "Round02_0001", "CondB", 1, 0.6, 0, 0],
  ["Curve00004", "Round02_0002", "CondC", 1, -0.2, 0, 0],
  ["Curve00005", "Round02_0003", "CondD", 1, 0.3, 0, 0],
  ["Curve00006", "Round03_0001", "CondA", 1, 0.7, 0, 0],
  ["Curve00007", "Round03_0002", "CondE", 1, 0.8, 0, 0],
];

const compositionRows = [
  ["Label", "Assay ID", "Condition ID", "Glucose", "NaCl", "MgSO4"],
  ["Curve00001", "Round01_0001", "CondA", 10, 0, 1],
  ["Curve00002", "Round01_0002", "CondB", 10, 0, 1],
  ["Curve00003", "Round02_0001", "CondC", 20, 0, 1],
  ["Curve00004", "Round02_0002", "CondD", 10, 5, 1],
  ["Curve00005", "Round02_0003", "CondE", 20, 5, 1],
  ["Curve00006", "Round03_0001", "CondF", 10, 0, 2],
];

let depositFixture;
async function getDepositFixture() {
  depositFixture ??= (async () => {
    const directory = join(workspace, "deposit-fixture");
    const scriptPath = join(directory, "scripts/benchmarks/deposit-structure.js");
    const rawDirectory = join(directory, "data/raw/figshare-bw25113-growth-v1");
    await mkdir(join(directory, "scripts/benchmarks"), { recursive: true });
    await mkdir(join(directory, "src/app/research"), { recursive: true });
    await mkdir(rawDirectory, { recursive: true });
    await mkdir(join(directory, "data/derived"), { recursive: true });
    await copyFile(benchmark("deposit-structure.js"), scriptPath);
    await copyFile(resolve(rootPath, "src/app/research/xlsx-import.js"), join(directory, "src/app/research/xlsx-import.js"));
    await writeWorkbook(join(rawDirectory, "BW25113_GrowthDataEvaluation.xlsx"), evaluationRows);
    await writeWorkbook(join(rawDirectory, "BW25113_Medium composition.xlsx"), compositionRows);
    const write = runCli(scriptPath, []);
    assert.equal(write.error, undefined, `deposit-structure failed to start: ${write.error}`);
    assert.equal(write.status, 0, `deposit-structure exited ${write.status}: ${write.stderr}`);
    const outputPath = join(directory, "data/derived/accuracy-deposit-structure.json");
    const text = await readFile(outputPath, "utf8");
    return { directory, scriptPath, outputPath, write, text, structure: JSON.parse(text) };
  })();
  return depositFixture;
}

test("validate-bw25113-expanded: selectEvenlySpaced and splitCurveLabels boundaries", async () => {
  const { selectEvenlySpaced, splitCurveLabels } = await getValidateModule();
  const odd = ["a", "b", "c", "d", "e", "f", "g"];
  assert.deepEqual(selectEvenlySpaced(odd, 3), ["a", "d", "g"]);
  assert.deepEqual(selectEvenlySpaced(odd, 2), ["a", "g"]);
  assert.deepEqual(selectEvenlySpaced(odd, 1), ["d"]);
  assert.deepEqual(selectEvenlySpaced(odd, 7), odd);
  const even = ["a", "b", "c", "d", "e", "f"];
  assert.deepEqual(selectEvenlySpaced(even, 3), ["a", "c", "f"]);
  assert.deepEqual(selectEvenlySpaced(even, 1), ["c"]);
  assert.deepEqual(selectEvenlySpaced(even, 6), even);
  const frozen = Object.freeze([...odd]);
  assert.deepEqual(selectEvenlySpaced(frozen, 3), ["a", "d", "g"]);
  for (const badItems of [null, "abc", {}, 3]) {
    assert.throws(() => selectEvenlySpaced(badItems, 1), TypeError);
  }
  for (const badCount of [0, -1, 1.5, NaN, Infinity, "2"]) {
    assert.throws(() => selectEvenlySpaced(odd, badCount), TypeError);
  }
  assert.throws(() => selectEvenlySpaced(odd, 8), RangeError);
  assert.throws(() => selectEvenlySpaced([], 1), RangeError);

  const labels = Array.from({ length: 12 }, (_, index) => `Curve${String(index + 1).padStart(5, "0")}`);
  const original = [...labels];
  const frozenLabels = Object.freeze([...labels]);
  const first = splitCurveLabels(frozenLabels, 8, 3817, "Cond00042");
  const second = splitCurveLabels(labels, 8, 3817, "Cond00042");
  assert.deepEqual(first, second);
  assert.equal(first.training.length, 8);
  assert.equal(first.development.length, 4);
  assert.equal(new Set([...first.training, ...first.development]).size, 12);
  assert.deepEqual([...first.training, ...first.development].sort(), [...labels].sort());
  const compareText = (left, right) => left.localeCompare(right, "en", { numeric: true });
  assert.deepEqual(first.training, [...first.training].sort(compareText));
  assert.deepEqual(first.development, [...first.development].sort(compareText));
  assert.deepEqual(labels, original);
  assert.deepEqual(frozenLabels, original);

  const one = splitCurveLabels(labels, 1, 0, "split-a");
  assert.equal(one.training.length, 1);
  assert.equal(one.development.length, 11);
  const almost = splitCurveLabels(labels, 11, 0xffff_ffff, "split-b");
  assert.equal(almost.training.length, 11);
  assert.equal(almost.development.length, 1);
  assert.notDeepEqual(first, splitCurveLabels(labels, 8, 3818, "Cond00042"));
  assert.notDeepEqual(first, splitCurveLabels(labels, 8, 3817, "Cond00043"));

  for (const badLabels of [null, "abc", ["a", "a"], ["a", ""], ["a", 1]]) {
    assert.throws(() => splitCurveLabels(badLabels, 1, 1, "s"), TypeError);
  }
  assert.throws(() => splitCurveLabels([], 1, 1, "s"), RangeError);
  for (const badCount of [0, -1, 1.5, 12, 13, NaN]) {
    assert.throws(() => splitCurveLabels(labels, badCount, 1, "s"), RangeError);
  }
  for (const badSeed of [-1, 0x1_0000_0000, 1.5, NaN, "1"]) {
    assert.throws(() => splitCurveLabels(labels, 8, badSeed, "s"), TypeError);
  }
  for (const badSplitId of ["", null, 1, undefined]) {
    assert.throws(() => splitCurveLabels(labels, 8, 1, badSplitId), TypeError);
  }
});

test("validate-bw25113-expanded: selectEligibleConditionCohorts validation and edge cases", async () => {
  const { selectEligibleConditionCohorts } = await getValidateModule();
  const times = [0.5, 1.5, 2.5, 3.5, 4.5];
  const baseCurves = [
    makeCurve("Curve00001", "Cond1", true, times),
    makeCurve("Curve00002", "Cond1", true, times),
    makeCurve("Curve00003", "Cond2", true, times),
    makeCurve("Curve00004", "Cond2", true, times),
    makeCurve("Curve00005", "Cond10", true, times),
    makeCurve("Curve00006", "Cond10", true, times),
  ];
  for (const badOptions of [
    { conditionsToSelect: 0 },
    { conditionsToSelect: 1.5 },
    { conditionsToSelect: "2" },
    { replicateCount: 0 },
    { replicateCount: -1 },
    { minimumCommonTimepoints: 0 },
    { minimumCommonTimepoints: 2.5 },
  ]) {
    assert.throws(() => selectEligibleConditionCohorts(baseCurves, badOptions), TypeError);
  }
  assert.throws(() => selectEligibleConditionCohorts(null, {}), TypeError);
  assert.throws(() => selectEligibleConditionCohorts(baseCurves, { excludedConditionIds: "Cond1" }), TypeError);
  assert.throws(() => selectEligibleConditionCohorts(baseCurves, { excludedLabels: "Curve00001" }), TypeError);

  for (const badCurve of [
    null,
    { label: "", conditionId: "Cond1", qualityPass: true, points: [] },
    { label: "Curve00001", conditionId: "", qualityPass: true, points: [] },
    { label: "Curve00001", conditionId: "Cond1", qualityPass: "yes", points: [] },
    { label: "Curve00001", conditionId: "Cond1", qualityPass: true, points: null },
    { conditionId: "Cond1", qualityPass: true, points: [] },
  ]) {
    assert.throws(() => selectEligibleConditionCohorts([badCurve], {
      conditionsToSelect: 1, replicateCount: 1, minimumCommonTimepoints: 1,
    }), TypeError);
  }
  const duplicateTime = makeCurve("Curve00001", "Cond1", true, [0.5, 0.5, 1.5]);
  assert.throws(() => selectEligibleConditionCohorts([duplicateTime], {
    conditionsToSelect: 1, replicateCount: 1, minimumCommonTimepoints: 1,
  }), /must contain finite values at unique times/);
  const nonFiniteValue = {
    label: "Curve00001", conditionId: "Cond1", qualityPass: true,
    points: [{ timeHours: 0.5, value: NaN }],
  };
  assert.throws(() => selectEligibleConditionCohorts([nonFiniteValue], {
    conditionsToSelect: 1, replicateCount: 1, minimumCommonTimepoints: 1,
  }), TypeError);
  const nonFiniteTime = {
    label: "Curve00001", conditionId: "Cond1", qualityPass: true,
    points: [{ timeHours: Infinity, value: 1 }],
  };
  assert.throws(() => selectEligibleConditionCohorts([nonFiniteTime], {
    conditionsToSelect: 1, replicateCount: 1, minimumCommonTimepoints: 1,
  }), TypeError);

  const sorted = selectEligibleConditionCohorts(baseCurves, {
    conditionsToSelect: 2, replicateCount: 2, minimumCommonTimepoints: 3,
  });
  assert.deepEqual(sorted.map(({ conditionId }) => conditionId), ["Cond1", "Cond10"]);
  for (const cohort of sorted) {
    assert.deepEqual(cohort.timeHours, [0.5, 1.5, 2.5]);
    assert.equal(cohort.curves.length, 2);
    for (const curve of cohort.curves) {
      assert.deepEqual(curve.points.map(({ timeHours }) => timeHours), [0.5, 1.5, 2.5]);
    }
  }
  const allThree = selectEligibleConditionCohorts(baseCurves, {
    conditionsToSelect: 3, replicateCount: 2, minimumCommonTimepoints: 3,
  });
  assert.deepEqual(allThree.map(({ conditionId }) => conditionId), ["Cond1", "Cond2", "Cond10"]);

  const unsorted = [
    makeCurve("Curve00001", "CondU", true, [4.5, 3.5, 2.5, 1.5, 0.5]),
    makeCurve("Curve00002", "CondU", true, [0.5, 1.5, 2.5, 3.5, 4.5]),
  ];
  const trimmed = selectEligibleConditionCohorts(unsorted, {
    conditionsToSelect: 1, replicateCount: 2, minimumCommonTimepoints: 3,
  });
  assert.deepEqual(trimmed[0].timeHours, [0.5, 1.5, 2.5]);
  for (const curve of trimmed[0].curves) {
    assert.deepEqual(curve.points.map(({ timeHours }) => timeHours), [0.5, 1.5, 2.5]);
  }

  const excluded = selectEligibleConditionCohorts(baseCurves, {
    conditionsToSelect: 1,
    replicateCount: 2,
    minimumCommonTimepoints: 3,
    excludedConditionIds: ["Cond2"],
    excludedLabels: ["Curve00001"],
  });
  assert.deepEqual(excluded.map(({ conditionId }) => conditionId), ["Cond10"]);

  const sliced = selectEligibleConditionCohorts([
    makeCurve("Curve00002", "CondSlice", true, [0.5, 1.5, 2.5]),
    makeCurve("Curve00001", "CondSlice", true, [0.5, 1.5, 2.5]),
    makeCurve("Curve00003", "CondSlice", true, [9.5, 10.5, 11.5]),
  ], { conditionsToSelect: 1, replicateCount: 2, minimumCommonTimepoints: 3 });
  assert.deepEqual(sliced[0].curves.map(({ label }) => label), ["Curve00001", "Curve00002"]);

  const partial = selectEligibleConditionCohorts([
    makeCurve("Curve00001", "CondP", true, [0.5, 1.5, 2.5, 3.5]),
    makeCurve("Curve00002", "CondP", true, [1.5, 2.5, 3.5, 4.5]),
  ], { conditionsToSelect: 1, replicateCount: 2, minimumCommonTimepoints: 3 });
  assert.deepEqual(partial[0].timeHours, [1.5, 2.5, 3.5]);

  const disjoint = [
    makeCurve("Curve00001", "CondX", true, [0.5, 1.5, 2.5]),
    makeCurve("Curve00002", "CondX", true, [3.5, 4.5, 5.5]),
  ];
  assert.throws(() => selectEligibleConditionCohorts(disjoint, {
    conditionsToSelect: 1, replicateCount: 2, minimumCommonTimepoints: 2,
  }), /Only 0 eligible conditions/);
  const short = [
    makeCurve("Curve00001", "CondShort", true, [0.5, 1.5]),
    makeCurve("Curve00002", "CondShort", true, [0.5, 1.5]),
  ];
  assert.throws(() => selectEligibleConditionCohorts(short, {
    conditionsToSelect: 1, replicateCount: 2, minimumCommonTimepoints: 3,
  }), /Only 0 eligible conditions/);
  const lowQuality = [
    makeCurve("Curve00001", "CondQ", false, [0.5, 1.5, 2.5]),
    makeCurve("Curve00002", "CondQ", true, [0.5, 1.5, 2.5]),
  ];
  assert.throws(() => selectEligibleConditionCohorts(lowQuality, {
    conditionsToSelect: 1, replicateCount: 2, minimumCommonTimepoints: 3,
  }), /Only 0 eligible conditions/);
});

test("validate-bw25113-expanded: growthComparisonOptions overrides and clone isolation", async () => {
  const { growthComparisonOptions } = await getValidateModule();
  const normalized = {
    dataset: { kind: "observation-dataset" },
    split: { kind: "observation-dataset-split" },
    observations: [{ value: 1 }],
  };
  const defaults = growthComparisonOptions(normalized);
  assert.equal(defaults.dataset, normalized.dataset);
  assert.equal(defaults.split, normalized.split);
  assert.equal(defaults.seed, 3817);
  assert.deepEqual(defaults.bootstrap, { samples: 0, intervalLevel: 0.95 });
  assert.equal(typeof defaults.runtime.yieldControl, "function");
  assert.equal(await defaults.runtime.yieldControl(), undefined);
  assert.deepEqual(defaults.bounds, {
    baselineOd: [0, 0.3],
    amplitudeOd: [0.001, 1],
    ratePerHour: [0.001, 4],
    timingHours: [0, 30],
  });
  assert.deepEqual(defaults.optimizer, {
    restarts: 1,
    populationSize: 64,
    differentialEvolutionMaxEvaluations: 1200,
    nelderMeadMaxEvaluations: 1200,
    tolerance: 1e-7,
    objectiveTolerance: 1e-12,
  });
  assert.equal(Object.hasOwn(defaults, "crossValidation"), false);

  const optimizerOverride = {
    restarts: 2,
    populationSize: 8,
    differentialEvolutionMaxEvaluations: 10,
    nelderMeadMaxEvaluations: 10,
    tolerance: 1e-5,
    objectiveTolerance: 1e-9,
  };
  const folds = [["Curve00001"], ["Curve00002"]];
  const overridden = growthComparisonOptions(normalized, { seed: 17, optimizer: optimizerOverride, folds });
  assert.equal(overridden.seed, 17);
  assert.deepEqual(overridden.optimizer, optimizerOverride);
  assert.deepEqual(overridden.crossValidation, { folds });
  assert.equal(growthComparisonOptions(normalized, { seed: 0 }).seed, 0);

  defaults.bounds.baselineOd[0] = 99;
  defaults.optimizer.restarts = 99;
  optimizerOverride.restarts = 77;
  const fresh = growthComparisonOptions(normalized);
  assert.equal(fresh.bounds.baselineOd[0], 0);
  assert.equal(fresh.optimizer.restarts, 1);
  assert.equal(overridden.optimizer.restarts, 2);
  assert.notEqual(fresh.bounds, defaults.bounds);
  assert.notEqual(fresh.optimizer, defaults.optimizer);
});

test("validate-bw25113-expanded CLI: --help, unknown argument and missing value", () => {
  const scriptPath = benchmark("validate-bw25113-expanded.js");
  const help = runCli(scriptPath, ["--help"]);
  assert.equal(help.status, 0, help.stderr);
  assert.match(help.stdout, /Usage:/);
  const unknown = runCli(scriptPath, ["--unknown"]);
  assert.equal(unknown.status, 1);
  assert.match(unknown.stderr, /Unknown argument: --unknown/);
  for (const flag of ["--source-dir", "--output-dir"]) {
    const missing = runCli(scriptPath, [flag]);
    assert.equal(missing.status, 1);
    assert.match(missing.stderr, new RegExp(`${flag} requires a path\\.`));
  }
  const flagAsValue = runCli(scriptPath, ["--source-dir", "--output-dir", "x"]);
  assert.equal(flagAsValue.status, 1);
  assert.match(flagAsValue.stderr, /--source-dir requires a path\./);
});

test("benchmark CLI: numeric option validation across seven scripts", () => {
  const scripts = [
    ["time-weighted-band.js", /--replicates must be an integer of at least two/, "1"],
    ["prediction-band-coverage.js", /--replicates must be a positive integer/, "0"],
    ["conformal-cross-condition.js", /--replicates must be an integer of at least two/, "1"],
    ["conformal-marginal-coverage.js", /--replicates must be an integer of at least two/, "1"],
    ["conformal-round-aware.js", /--replicates must be an integer of at least two/, "1"],
    ["conformal-round-transfer.js", /--replicates must be an integer of at least two/, "1"],
    ["conformal-selection-transfer.js", /--replicates must be an integer of at least two/, "1"],
  ];
  for (const [index, [name, pattern, boundary]] of scripts.entries()) {
    for (const [kind, value] of [["boundary", boundary], ["text", "abc"]]) {
      const outputPath = join(workspace, `no-write-numeric-${index}-${kind}.json`);
      const result = runCli(benchmark(name), ["--replicates", value, "--json-out", outputPath]);
      assert.equal(result.status, 1, `${name} --replicates ${value}`);
      assert.match(result.stderr, pattern, `${name} --replicates ${value}`);
      assert.equal(result.stdout, "", `${name} --replicates ${value}`);
      assert.equal(existsSync(outputPath), false, `${name} must not write output`);
    }
  }
});

test("benchmark CLI: missing values, unknown options and extra options", () => {
  const seven = [
    "time-weighted-band.js",
    "prediction-band-coverage.js",
    "conformal-cross-condition.js",
    "conformal-marginal-coverage.js",
    "conformal-round-aware.js",
    "conformal-round-transfer.js",
    "conformal-selection-transfer.js",
  ];
  for (const [index, name] of seven.entries()) {
    const scriptPath = benchmark(name);
    const outputPath = join(workspace, `no-write-missing-${index}.json`);
    const missingReplicates = runCliCached(scriptPath, ["--replicates", "--json-out", outputPath]);
    assert.equal(missingReplicates.status, 1, `${name} missing --replicates`);
    assert.match(missingReplicates.stderr, /--replicates requires a value\./, name);
    assert.equal(missingReplicates.stdout, "", name);
    assert.equal(existsSync(outputPath), false, `${name} must not write output`);

    const missingJsonOut = runCliCached(scriptPath, ["--json-out"]);
    assert.equal(missingJsonOut.status, 1, `${name} missing --json-out`);
    assert.match(missingJsonOut.stderr, /--json-out requires a path\./, name);
    assert.equal(missingJsonOut.stdout, "", name);

    const unknown = runCliCached(scriptPath, ["--unknown", "1", "--json-out", outputPath]);
    assert.equal(unknown.status, 1, `${name} unknown option`);
    assert.match(unknown.stderr, /Unknown option: --unknown/, name);
    assert.equal(unknown.stdout, "", name);
    assert.equal(existsSync(outputPath), false, `${name} must not write output`);
  }

  for (const name of ["parameter-precision.js", "external-model-test.js"]) {
    const scriptPath = benchmark(name);
    const unknown = runCliCached(scriptPath, ["--unknown", "1"]);
    assert.equal(unknown.status, 1, `${name} unknown option`);
    assert.match(unknown.stderr, /Unknown option: --unknown/, name);
    assert.equal(unknown.stdout, "", name);
    const missingJsonOut = runCliCached(scriptPath, ["--json-out"]);
    assert.equal(missingJsonOut.status, 1, `${name} missing --json-out`);
    assert.match(missingJsonOut.stderr, /--json-out requires a path\./, name);
    assert.equal(missingJsonOut.stdout, "", name);
  }

  const crossOutput = join(workspace, "no-write-cross-extra.json");
  const sourceConditions = runCliCached(benchmark("conformal-cross-condition.js"), [
    "--source-conditions", "1", "--json-out", crossOutput,
  ]);
  assert.equal(sourceConditions.status, 1);
  assert.match(sourceConditions.stderr, /--source-conditions must be an integer of at least two/);
  assert.equal(existsSync(crossOutput), false);
  const targetCurves = runCliCached(benchmark("conformal-cross-condition.js"), [
    "--target-curves", "0", "--json-out", crossOutput,
  ]);
  assert.equal(targetCurves.status, 1);
  assert.match(targetCurves.stderr, /--target-curves must be a positive integer/);
  assert.equal(existsSync(crossOutput), false);

  const marginalOutput = join(workspace, "no-write-marginal-extra.json");
  const testCurves = runCliCached(benchmark("conformal-marginal-coverage.js"), [
    "--test-curves", "0", "--json-out", marginalOutput,
  ]);
  assert.equal(testCurves.status, 1);
  assert.match(testCurves.stderr, /--test-curves must be a positive integer/);
  assert.equal(existsSync(marginalOutput), false);
});

let timeWeightedCache;
async function timeWeightedReport() {
  timeWeightedCache ??= runBenchmark("time-weighted-band.js", ["--replicates", "10"], "time-weighted-band.json");
  return timeWeightedCache;
}

test("time-weighted-band report invariants", async () => {
  const { report } = await timeWeightedReport();
  assert.equal(report.kind, "ecolab.time-weighted-band-evaluation");
  assert.equal(report.replicates, 10);
  assert.equal(report.level, 0.8);
  assert.equal(report.calibrationUnits, 4);
  assert.equal(report.orderStatistic, 4);
  assert.equal(report.exactTarget, 0.8);
  assert.equal(report.epsilon, 0.02);
  assert.deepEqual(report.epsilonSensitivity, [0.01, 0.02, 0.05]);
  assert.deepEqual(report.results.map(({ name }) => name).sort(), [
    "cond00007_round04",
    "leave_one_round_out",
    "round02_panel",
  ]);
  assert.equal(report.thresholds.length, report.results.length);

  const thresholdKeys = [
    "coverageWithinTwoStandardErrors",
    "bandwidthRatioAtMost085",
    "pointRangeNarrowerThanConstant",
    "floorFractionAtMost025",
    "floorCoverageAtLeast95PercentOfNominal",
    "epsilonArmsAtMost090AndWithinTwoStandardErrors",
  ];
  for (const entry of report.thresholds) {
    assert.equal(Object.keys(entry).filter((key) => key !== "name" && key !== "passed").length, 6);
    for (const key of thresholdKeys) assert.equal(typeof entry[key], "boolean", `${entry.name}.${key}`);
    assert.equal(entry.passed, thresholdKeys.every((key) => entry[key] === true), entry.name);
  }

  for (const result of report.results) {
    assert.equal(result.replicates, 10);
    assert.ok(result.testUnitsPerReplicate > 0);
    assert.ok(result.coverage >= 0 && result.coverage <= 1);
    assert.ok(result.standardError >= 0);
    assert.ok(result.pooledPairInterval95.lower <= result.coverage
      && result.coverage <= result.pooledPairInterval95.upper, `${result.name} pooled interval`);
    assert.ok(result.radius.mean > 0);
    assert.ok(result.radius.standardDeviation > 0);
    assert.ok(result.floor.fractionOfPoints >= 0 && result.floor.fractionOfPoints <= 1);
    assert.ok(result.floor.coverageAtFloorPoints >= 0 && result.floor.coverageAtFloorPoints <= 1);
    assert.ok(result.bandwidthRatio > 0);
    assert.ok(result.constantBandCoverage >= 0 && result.constantBandCoverage <= 1);
    assert.equal(result.pointCoverage.range, result.pointCoverage.max - result.pointCoverage.min);
    assert.equal(result.pointCoverage.constantRange,
      result.pointCoverage.constantMax - result.pointCoverage.constantMin);
    assert.deepEqual(Object.keys(result.epsilonSensitivity).sort(), [
      "epsilon_0.01", "epsilon_0.02", "epsilon_0.05",
    ]);
    for (const arm of Object.values(result.epsilonSensitivity)) {
      assert.ok(Number.isFinite(arm.coverage));
      assert.ok(Number.isFinite(arm.standardError));
      assert.ok(Number.isFinite(arm.gapFromExactTarget));
      assert.ok(arm.gapInStandardErrors === null || Number.isFinite(arm.gapInStandardErrors));
      assert.ok(arm.bandwidthRatio > 0);
    }
  }

  const { panel, crossRound } = report.datasets;
  for (const dataset of [panel, crossRound]) assert.match(dataset.sha256, /^[0-9a-f]{64}$/);
  assert.ok(panel.units >= panel.conditions && panel.conditions >= panel.usedConditions && panel.usedConditions > 0);
  assert.equal(Object.values(crossRound.rounds).reduce((sum, count) => sum + count, 0), crossRound.units);
  assert.deepEqual(crossRound.loroRounds, Object.keys(crossRound.rounds).sort());
  assert.ok(crossRound.loroRounds.length >= 2);
});

let predictionBandCache;
async function predictionBandReport() {
  predictionBandCache ??= runBenchmark(
    "prediction-band-coverage.js",
    ["--replicates", "10", "--calibration-replicates", "4", "--future-replicates", "4"],
    "prediction-band-coverage.json",
  );
  return predictionBandCache;
}

test("prediction-band-coverage report invariants", async () => {
  const { report } = await predictionBandReport();
  assert.equal(report.kind, "ecolab.prediction-band-coverage");
  assert.equal(report.schemaVersion, "2.0.0");
  assert.equal(report.preset, "small");
  assert.equal(report.rootSeed, 123456789);
  assert.equal(report.band.level, 0.8);
  assert.equal(report.band.predictionTimeCount, 44);
  assert.ok(report.band.radius > 0);
  assert.equal(report.band.method, "split_conformal_max_absolute_trajectory_residual");
  assert.equal(report.band.model, "training_mean");
  assert.equal(report.calibrationUnits.available, report.band.calibrationUnitCount);
  assert.deepEqual(report.calibrationUnits.required, { "0.8": 4, "0.9": 9, "0.95": 19 });
  assert.deepEqual(report.calibrationUnits.requiredTrainingCurvesAtFortyPercentCalibration, {
    "0.8": 8, "0.9": 21, "0.95": 46,
  });

  const examples = report.exactLevelGrid.examples;
  assert.equal(examples.length, 3);
  assert.deepEqual(examples.map(({ exactTarget }) => exactTarget), [4 / 5, 19 / 21, 20 / 21]);
  assert.deepEqual(examples.map(({ calibrationUnits, level, orderStatistic }) => [
    calibrationUnits, level, orderStatistic,
  ]), [[4, 0.8, 4], [20, 0.9, 19], [20, 0.95, 20]]);

  for (const key of ["slopeSd", "timeShiftSd", "offsetSigma"]) {
    assert.ok(report.calibrationStudy.observedShape[key] > 0, key);
  }
  assert.deepEqual(report.calibrationStudy.calibrationCountSweep.map(({ calibrationUnits }) => calibrationUnits), [4, 9, 19]);
  for (const entry of report.calibrationStudy.calibrationCountSweep) {
    assert.equal(entry.level, 0.8);
    assert.equal(entry.achievedMarginalLevel, 0.8);
    assert.equal(entry.oneBasedOrderStatistic, Math.ceil((entry.calibrationUnits + 1) * entry.level));
  }
  assert.equal(report.interpretation.length, 5);
  assert.ok(report.interpretation.some((line) => line.includes("fixedRadiusScenarios")));
  assert.ok(report.interpretation.some((line) => line.includes("calibrationStudy")));
  assert.ok(typeof report.coverageSemantics.note === "string" && report.coverageSemantics.note.length > 0);
  assert.deepEqual(report.fixedRadiusScenarios.map(({ name }) => name), [
    "iid_training_sigma",
    "iid_calibration_sigma",
    "ar1_phi_0_8_calibration_sigma",
    "curve_offset_1x_plus_iid",
    "curve_offset_2x_plus_iid",
    "curve_offset_4x_plus_iid",
  ]);
  assert.deepEqual(report.calibrationStudy.scenarios.map(({ name }) => name), [
    "iid_exchangeable",
    "ar1_phi_0_8_exchangeable",
    "offset_observed_exchangeable",
    "slope_observed_exchangeable",
    "timing_observed_exchangeable",
    "shape_combined_exchangeable",
    "future_offset_2x_violation",
    "future_offset_4x_violation",
    "future_shape_2x_violation",
    "future_shape_4x_violation",
  ]);
  for (const key of ["trainingPooledRmse", "calibrationPooledRmse", "betweenCurveMeanResidualSd"]) {
    assert.ok(report.residualScales[key] > 0, key);
  }
  assert.deepEqual(report.calibrationStudy.settings, {
    calibrationReplicates: 4, futureReplicates: 4, level: 0.8, calibrationUnits: 4,
  });
  for (const scenario of report.fixedRadiusScenarios) {
    assert.ok(scenario.coverage >= 0 && scenario.coverage <= 1);
    const tolerance = 1e-9;
    assert.ok(scenario.coverageInterval95.lower <= scenario.coverage + tolerance
      && scenario.coverage <= scenario.coverageInterval95.upper + tolerance);
  }
  for (const scenario of report.calibrationStudy.scenarios) {
    assert.equal(scenario.achievedMarginalLevel, 0.8);
    assert.ok(scenario.marginal.coverage >= 0 && scenario.marginal.coverage <= 1);
  }
});

let crossConditionCache;
async function crossConditionReport() {
  crossConditionCache ??= runBenchmark(
    "conformal-cross-condition.js",
    ["--replicates", "10"],
    "conformal-cross-condition.json",
  );
  return crossConditionCache;
}

test("conformal-cross-condition report invariants", async () => {
  const { report } = await crossConditionReport();
  assert.equal(report.kind, "ecolab.conformal-cross-condition");
  assert.equal(report.schemaVersion, "1.0.0");
  assert.equal(report.rootSeed, 20261211);
  assert.deepEqual(report.levelSupport.requiredCalibrationUnits, { "0.8": 4, "0.9": 9, "0.95": 19 });
  assert.deepEqual(report.levelSupport.perConditionLevels, [0.8]);
  assert.deepEqual(report.levelSupport.pooledLevels, [0.8, 0.9, 0.95]);
  assert.equal(report.levelSupport.maximumCalibrationUnitsPerCondition, 8);

  assert.equal(report.dataset.sha256, await fileSha256(report.dataset.path));
  const dataset = JSON.parse(await fileText(report.dataset.path));
  const unitIds = new Set(dataset.observations.map(({ independentUnitId }) => independentUnitId));
  assert.equal(report.dataset.curveCount + report.dataset.excludedCurveCount, unitIds.size);
  assert.equal(report.dataset.completeCurveCount, report.dataset.curveCount);
  assert.equal(report.dataset.conditionIds.length, report.dataset.conditionCount);
  assert.equal(report.dataset.curveCount, report.dataset.conditionCount * report.settings.targetCurveCount);
  assert.deepEqual(report.dataset.conditionIds, [...report.dataset.conditionIds].sort());
  assert.equal(report.dataset.timePointCount, 44);
  assert.deepEqual(report.dataset.timeWindowHours, [0.5, 22]);
  assert.equal(report.exchangeability.label, "within_round_across_conditions");
  assert.equal(report.withinCondition.length, 1);
  assert.equal(report.crossCondition.length, 1);
  assert.equal(report.mixedPool.length, 3);
  assert.equal(report.calibrationCountSweep.length, 3);
  assert.equal(report.withinCondition[0].betaReference.mean, 0.8);
  assert.equal(report.withinCondition[0].betaReference.alpha, 4);
  assert.equal(report.withinCondition[0].betaReference.beta, 1);

  const conditionalKeys = ["0.05", "0.25", "0.5", "0.75", "0.95"];
  const radiusKeys = ["0.05", "0.5", "0.95"];
  const blocks = [
    ...report.withinCondition,
    ...report.crossCondition,
    ...report.mixedPool,
    ...report.calibrationCountSweep,
  ];
  for (const block of blocks) {
    assert.equal(typeof block.nominalReached, "boolean");
    assert.deepEqual(Object.keys(block.conditional.quantiles).sort(), [...conditionalKeys].sort());
    assert.deepEqual(Object.keys(block.radius.quantiles).sort(), [...radiusKeys].sort());
    assert.ok(block.radius.mean > 0);
    assert.ok(block.standardError >= 0);
    assert.ok(block.interval95.lower <= block.interval95.upper);
    assert.ok(block.coverage >= 0 && block.coverage <= 1);
    assert.ok(block.betaReference.mean > 0 && block.betaReference.mean < 1);
  }
  assert.deepEqual(report.mixedPool.map(({ level }) => level), [0.8, 0.9, 0.95]);
  assert.deepEqual(report.calibrationCountSweep.map(({ calibrationUnits }) => calibrationUnits), [4, 9, 19]);
  for (const block of report.calibrationCountSweep) assert.equal(block.level, 0.8);
  for (const block of report.mixedPool) {
    assert.equal(block.sourceConditionCount, report.settings.sourceConditionCount);
  }

  const perTarget = report.crossCondition[0].perTargetCondition;
  assert.equal(perTarget.length, report.dataset.conditionCount);
  assert.deepEqual(perTarget.map(({ conditionId }) => conditionId), [...perTarget.map(({ conditionId }) => conditionId)].sort());
  for (const entry of perTarget) {
    if (entry.pairs === 0) assert.equal(entry.coverage, null);
    else assert.ok(entry.coverage >= 0 && entry.coverage <= 1);
  }
  assert.equal(perTarget.reduce((sum, { pairs }) => sum + pairs, 0),
    report.crossCondition[0].replicates * report.settings.targetCurveCount);
  assert.ok(report.crossCondition[0].requiredRadiusMultiplier > 0);
});

let roundAwareCache;
async function roundAwareReport() {
  roundAwareCache ??= runBenchmark(
    "conformal-round-aware.js",
    ["--replicates", "10"],
    "conformal-round-aware.json",
  );
  return roundAwareCache;
}

let roundTransferCache;
async function roundTransferReport() {
  roundTransferCache ??= runBenchmark(
    "conformal-round-transfer.js",
    ["--replicates", "10"],
    "conformal-round-transfer.json",
  );
  return roundTransferCache;
}

test("conformal-round-aware and round-transfer report invariants", async () => {
  const aware = (await roundAwareReport()).report;
  assert.equal(aware.kind, "ecolab.conformal-round-aware");
  assert.equal(aware.schemaVersion, "1.0.0");
  assert.equal(aware.rootSeed, 20261213);
  assert.equal(aware.dataset.sha256, await fileSha256(aware.dataset.path));
  assert.equal(aware.dataset.timePointCount, 44);
  assert.equal(aware.dataset.curveCount, 372);
  assert.equal(aware.dataset.excludedCurveCount, 192);
  assert.equal(aware.dataset.completeCurveCount, 372);
  assert.deepEqual(aware.dataset.roundIds, ["Round01", "Round03", "Round04"]);
  assert.equal(aware.settings.level, 0.8);
  assert.equal(aware.settings.fitUnits, 4);
  assert.equal(aware.settings.calibrationUnits, 4);
  assert.equal(aware.settings.replicates, 10);
  assert.ok(aware.settings.bandwidth > 0);
  assert.equal(aware.settings.covariate, "22 h OD600");
  assert.equal(aware.settings.weightCap, 10);
  assert.deepEqual(Object.keys(aware.variants).sort(), ["leaveOneRoundOut", "mondrian", "weighted"]);
  assert.deepEqual(Object.keys(aware.results).sort(), [...aware.dataset.roundIds].sort());
  for (const roundId of aware.dataset.roundIds) {
    const entry = aware.results[roundId];
    assert.ok(entry.curveCount >= 9);
    for (const mode of ["leaveOneRoundOut", "mondrian", "weighted"]) {
      const block = entry[mode];
      assert.ok(block.coverage >= 0 && block.coverage <= 1);
      assert.ok(block.radius.mean > 0);
      assert.ok(block.radius.standardDeviation >= 0);
      assert.ok(block.standardError >= 0);
      assert.ok(block.pooledPairInterval95.lower <= block.coverage
        && block.coverage <= block.pooledPairInterval95.upper, `${roundId}.${mode}`);
      assert.equal(block.pairs % entry.curveCount, 0);
    }
    assert.ok(entry.weighted.meanTotalWeightBeforeRadius > 0
      && entry.weighted.meanTotalWeightBeforeRadius <= 10);
    assert.equal(entry.weighted.weightCap, 10);
  }

  const transfer = (await roundTransferReport()).report;
  assert.equal(transfer.kind, "ecolab.conformal-round-transfer");
  assert.equal(transfer.schemaVersion, "1.0.0");
  assert.equal(transfer.rootSeed, 20261210);
  assert.equal(transfer.dataset.sha256, await fileSha256(transfer.dataset.path));
  assert.equal(transfer.dataset.timePointCount, 44);
  assert.deepEqual(transfer.dataset.timeWindowHours, [0.5, 22]);
  assert.equal(transfer.exchangeability.label, "within_condition_across_rounds");
  assert.equal(transfer.summary.nominalLevel, 0.8);
  assert.equal(transfer.settings.level, 0.8);
  assert.equal(transfer.settings.fitUnits, 4);
  assert.equal(transfer.settings.calibrationUnits, 4);
  assert.equal(transfer.settings.replicates, 10);
  assert.equal(transfer.results.length, transfer.dataset.rounds.length);
  assert.equal(transfer.dataset.rounds.length, 3);
  for (const entry of transfer.results) {
    assert.ok(entry.withinRound.radius.standardDeviation > 0);
    assert.ok(entry.withinRound.pooledPairInterval95.lower <= entry.withinRound.coverage
      && entry.withinRound.coverage <= entry.withinRound.pooledPairInterval95.upper);
    assert.equal(entry.crossRound.length, transfer.dataset.rounds.length - 1);
    for (const cross of entry.crossRound) {
      assert.notEqual(cross.targetRound, entry.sourceRound);
      assert.ok(cross.radius.standardDeviation > 0);
      assert.ok(cross.pooledPairInterval95.lower <= cross.coverage
        && cross.coverage <= cross.pooledPairInterval95.upper);
    }
  }
  assert.equal(transfer.mixedPool.length, 3);
  for (const entry of transfer.mixedPool) {
    assert.equal(entry.rounds.length, 2);
    assert.deepEqual(entry.rounds, [...entry.rounds].sort());
    assert.ok(entry.mixedPool.radius.standardDeviation > 0);
    assert.ok(entry.mixedPool.pooledPairInterval95.lower <= entry.mixedPool.coverage
      && entry.mixedPool.coverage <= entry.mixedPool.pooledPairInterval95.upper);
  }
  const withinPairs = transfer.results.reduce((sum, entry) => sum + entry.withinRound.pairs, 0);
  const crossPairs = transfer.results.reduce((sum, entry) => sum
    + entry.crossRound.reduce((inner, cross) => inner + cross.pairs, 0), 0);
  assert.equal(transfer.summary.withinRoundCoverage.pairs, withinPairs);
  assert.equal(transfer.summary.crossRoundCoverage.pairs, crossPairs);
});

let selectionTransferCache;
async function selectionTransferReport() {
  selectionTransferCache ??= runBenchmark(
    "conformal-selection-transfer.js",
    ["--replicates", "10"],
    "conformal-selection-transfer.json",
  );
  return selectionTransferCache;
}

let marginalCoverageCache;
async function marginalCoverageReport() {
  marginalCoverageCache ??= runBenchmark(
    "conformal-marginal-coverage.js",
    ["--replicates", "10", "--test-curves", "5"],
    "conformal-marginal-coverage.json",
  );
  return marginalCoverageCache;
}

test("conformal-selection-transfer and marginal-coverage report invariants", async () => {
  const selection = (await selectionTransferReport()).report;
  assert.equal(selection.kind, "ecolab.conformal-selection-transfer");
  assert.equal(selection.schemaVersion, "1.0.0");
  assert.equal(selection.rootSeed, 20261212);
  assert.equal(selection.settings.selectedCount, 12);
  assert.equal(selection.settings.replicates, 10);
  assert.deepEqual(Object.keys(selection.datasets).sort(), ["round02", "round04", "training"]);
  for (const [name, dataset] of Object.entries(selection.datasets)) {
    assert.equal(dataset.sha256, await fileSha256(dataset.path), name);
  }
  const bundledPrefixes = Array.from({ length: 12 }, (_, index) => `Curve${String(index + 25).padStart(5, "0")}`);
  assert.deepEqual(selection.selectionRule.contiguousLabels, bundledPrefixes.map((label) => `${label}|Round01`));
  assert.deepEqual(selection.selectionRule.contiguousLabels.map((label) => label.split("|")[0]), bundledPrefixes);
  assert.equal(selection.selectionRule.stratifiedLabels.length, 12);
  assert.equal(new Set(selection.selectionRule.stratifiedLabels).size, 12);
  for (const armName of ["contiguous", "stratified"]) {
    const arm = selection.arms[armName];
    assert.equal(arm.selectedCount, 12);
    assert.ok(arm.radius.mean > 0);
    assert.ok(arm.radius.standardDeviation > 0);
  }
  assert.equal(selection.interpretation.length, 3);

  const marginal = (await marginalCoverageReport()).report;
  assert.equal(marginal.kind, "ecolab.conformal-marginal-coverage");
  assert.equal(marginal.schemaVersion, "1.0.0");
  assert.equal(marginal.rootSeed, 20261209);
  assert.equal(marginal.dataset.sha256, await fileSha256(marginal.dataset.path));
  assert.equal(marginal.dataset.timePointCount, 44);
  assert.equal(marginal.dataset.curveCount, 312);
  assert.equal(marginal.dataset.excludedCurveCount, 192);
  assert.equal(marginal.exchangeability.label, "same_round_same_condition_diagnostic");
  assert.equal(typeof marginal.empiricalShape.method, "string");
  assert.ok(marginal.empiricalShape.method.length > 0);
  assert.ok(marginal.empiricalShape.curveCount > 0);
  assert.ok(marginal.empiricalShape.offsetSd > 0);
  assert.ok(marginal.empiricalShape.timeShiftSdHours > 0);
  assert.ok(marginal.empiricalShape.slopeRelativeSd > 0);
  assert.equal(marginal.configurations.length, 3);
  assert.deepEqual(marginal.configurations.map(({ level }) => level), [0.8, 0.9, 0.95]);
  for (const configuration of marginal.configurations) {
    assert.equal(configuration.fitUnits, 4);
    assert.ok(configuration.testUnits > 0);
    assert.equal(typeof configuration.nominalReached, "boolean");
    assert.ok(configuration.radius.mean > 0);
    assert.ok(configuration.radius.standardDeviation > 0);
    assert.ok(configuration.marginal.coverage >= 0 && configuration.marginal.coverage <= 1);
    assert.ok(configuration.conditional.standardDeviation > 0);
  }
  assert.equal(marginal.selection.contiguous.selectedCount, 12);
  assert.equal(marginal.selection.stratified.selectedCount, 12);
  const timeWeighted = marginal.bandShape.timeWeighted;
  assert.ok(timeWeighted.widthRatioToConstant > 0 && timeWeighted.widthRatioToConstant < 1);
  assert.equal(timeWeighted.pointwiseCoverage.profile.length, 44);
  assert.ok(timeWeighted.pointwiseCoverage.minimum >= 0 && timeWeighted.pointwiseCoverage.maximum <= 1);
  const gap = marginal.gapCurveSensitivity;
  assert.ok(gap.shapeComparison);
  assert.equal(typeof gap.shapeComparison.skippedCurveCount, "number");
  assert.ok(gap.shapeComparison.skippedCurveCount >= 0);
  assert.ok(gap.coverage.radius.mean > 0);
  assert.ok(gap.coverage.radius.standardDeviation >= 0);
  assert.equal(gap.coverage.completeCurves.scope, "in_pool_random_split_same_batch_DEVELOPMENT_ALREADY_VIEWED");
  assert.match(gap.coverage.gapCurvesScoredOnAvailablePoints.scope, /missing_points_scored_as_available/);
  assert.equal(gap.gapCurveCount, 192);
  assert.equal(gap.excludedCurveCount, 192);
  assert.equal(marginal.interpretation.length, 3);
});

test("deposit-structure synthetic fixture: computeStructure totals, rounds, design and distances", async () => {
  const { structure } = await getDepositFixture();
  assert.equal(structure.kind, "ecolab.accuracy-deposit-structure");
  assert.equal(structure.schemaVersion, "1.0.0");
  assert.equal(structure.inputs.evaluation.file, "BW25113_GrowthDataEvaluation.xlsx");
  assert.equal(structure.inputs.composition.file, "BW25113_Medium composition.xlsx");
  assert.equal(structure.inputs.evaluation.worksheet, "Sheet1");
  assert.equal(structure.inputs.composition.worksheet, "Sheet1");
  assert.equal(structure.inputs.composition.compoundColumns, 3);
  assert.match(structure.inputs.evaluation.sha256, /^[0-9a-f]{64}$/);
  assert.match(structure.inputs.composition.sha256, /^[0-9a-f]{64}$/);

  assert.deepEqual(structure.totals, {
    curves: 7,
    conditions: 6,
    reliableCurves: 5,
    reliableConditions: 4,
    curvesWithPositiveR: 6,
    conditionsWithNoReliableCurve: 2,
    distinctCompositions: 5,
  });
  assert.deepEqual(structure.rounds, [
    { round: "R01", curves: 2, reliableCurves: 1, conditions: 1, reliableConditions: 1 },
    { round: "R02", curves: 3, reliableCurves: 2, conditions: 3, reliableConditions: 2 },
    { round: "R03", curves: 2, reliableCurves: 2, conditions: 2, reliableConditions: 2 },
  ]);
  assert.deepEqual(structure.reliabilityCodes.K_info, { "0": 7 });
  assert.deepEqual(structure.reliabilityCodes.r_info, { "0": 6, "1": 1 });
  assert.deepEqual(structure.reliabilityCodes.legendFromWorkbook, {
    K_info: { "0": "highly reliable and used in the study", "1": "reliable with caveat" },
    r_info: { "0": "reliable", "1": "unreliable" },
  });

  assert.equal(structure.crossRound.conditionsInTwoOrMoreRounds, 1);
  assert.equal(structure.crossRound.conditionsInThreeRounds, 0);
  assert.deepEqual(structure.crossRound.pairwiseOverlap, { "R01-R03": 1 });
  assert.deepEqual(structure.crossRound.conditions, [{
    condition: "CondA",
    rounds: ["R01", "R03"],
    curvesPerRound: { R01: 2, R03: 1 },
    reliable: true,
  }]);

  assert.equal(structure.design.compoundCount, 3);
  assert.deepEqual(structure.design.modalComposition, {
    conditions: ["CondA", "CondB"],
    repeats: 2,
    vector: { Glucose: 10, NaCl: 0, MgSO4: 1 },
  });
  assert.deepEqual(structure.design.differingCoordinatesFromModal, { 0: 2, 1: 3, 2: 1 });
  assert.equal(structure.design.ofat.count, 5);
  assert.deepEqual(structure.design.ofat.idRange, ["CondA", "CondF"]);
  assert.deepEqual(Object.keys(structure.design.ofat.families).sort(), [
    "(none: the modal composition itself)", "Glucose", "MgSO4", "NaCl",
  ].sort());
  assert.deepEqual(structure.design.ofat.families["(none: the modal composition itself)"], {
    count: 2, conditions: ["CondA", "CondB"],
  });
  assert.deepEqual(structure.design.ofat.families.Glucose, { count: 1, conditions: ["CondC"] });
  assert.deepEqual(structure.design.ofat.families.NaCl, { count: 1, conditions: ["CondD"] });
  assert.deepEqual(structure.design.ofat.families.MgSO4, { count: 1, conditions: ["CondF"] });
  assert.equal(structure.design.mixture.count, 1);
  assert.deepEqual(structure.design.mixture.idRange, ["CondE", "CondE"]);
  assert.deepEqual(structure.design.mixture.differingCoordinates, { 2: 1 });

  assert.deepEqual(structure.concentrationScale, {
    cells: 18,
    zeroCells: 4,
    distinctPositiveValues: 5,
    minPositive: 1,
    medianPositive: 5,
    maxPositive: 20,
    units: "mM, as declared by the composition workbook's column headers",
  });
  assert.equal(structure.nearestNeighbour.exactDuplicates, 2);
  assert.equal(structure.nearestNeighbour.below005, 2);
  assert.equal(structure.nearestNeighbour.min, 0);
  assert.ok(structure.nearestNeighbour.max > 0);
  assert.ok(structure.nearestNeighbour.median > 0);
  assert.equal(structure.duplicateCompositions.groups, 1);
  assert.equal(structure.duplicateCompositions.conditions, 2);
  assert.deepEqual(structure.duplicateCompositions.pairs, [["CondA", "CondB"]]);
});

test("deposit-structure CLI: write then --check passes, drift fails", async () => {
  const fixture = await getDepositFixture();
  assert.match(fixture.write.stdout, /wrote data\/derived\/accuracy-deposit-structure\.json/);
  assert.match(fixture.write.stdout, /curves=7 conditions=6/);
  const pass = runCli(fixture.scriptPath, ["--check"]);
  assert.equal(pass.status, 0, pass.stderr);
  assert.match(pass.stdout, /deposit structure matches the frozen record/);
  await writeFile(fixture.outputPath, `${fixture.text}\n`, "utf8");
  const drift = runCli(fixture.scriptPath, ["--check"]);
  assert.equal(drift.status, 1);
  assert.match(drift.stderr, /out of date with the workbooks/);
});

test("external-model-test and parameter-precision CLI fail fast on bad options", () => {
  const external = benchmark("external-model-test.js");
  const precision = benchmark("parameter-precision.js");
  const unknown = runCliCached(external, ["--unknown", "1"]);
  assert.equal(unknown.status, 1);
  assert.match(unknown.stderr, /Unknown option: --unknown/);
  assert.equal(unknown.stdout, "");
  const externalMissing = runCliCached(external, ["--json-out"]);
  assert.equal(externalMissing.status, 1);
  assert.match(externalMissing.stderr, /--json-out requires a path/);
  assert.equal(externalMissing.stdout, "");
  const precisionMissing = runCliCached(precision, ["--json-out"]);
  assert.equal(precisionMissing.status, 1);
  assert.match(precisionMissing.stderr, /--json-out requires a path/);
  assert.equal(precisionMissing.stdout, "");
});
