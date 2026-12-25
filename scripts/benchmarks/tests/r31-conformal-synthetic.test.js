import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const benchmark = (name) => resolve(rootPath, "scripts/benchmarks", name);

const PRELOAD_SOURCE = `import { createRequire, syncBuiltinESMExports } from "node:module";
import { readFileSync } from "node:fs";
const require = createRequire(import.meta.url);
const fsp = require("node:fs/promises");
const originalRead = fsp.readFile;
const map = JSON.parse(process.env.R31_STUB_MAP ?? "{}");
fsp.readFile = async (path, ...rest) => {
  const name = String(path);
  for (const [suffix, file] of Object.entries(map)) {
    if (name.endsWith(suffix)) return readFileSync(file, "utf8");
  }
  return originalRead(path, ...rest);
};
syncBuiltinESMExports();
`;

async function harness(t) {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-r31-conformal-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const preload = join(directory, "preload.mjs");
  await writeFile(preload, PRELOAD_SOURCE);
  return { directory, preload };
}

async function writeJson(directory, name, value) {
  const file = join(directory, name);
  await writeFile(file, JSON.stringify(value));
  return file;
}

function runStubbed(preload, scriptName, args, map) {
  return spawnSync(process.execPath, ["--import", preload, benchmark(scriptName), ...args], {
    cwd: rootPath,
    encoding: "utf8",
    timeout: 120_000,
    env: { ...process.env, R31_STUB_MAP: JSON.stringify(map) },
  });
}

function observationsFor(units, times = [0, 1]) {
  const observations = [];
  for (const unit of units) {
    const unitTimes = unit.times ?? times;
    for (const [index, timeHours] of unitTimes.entries()) {
      const value = unit.values ? unit.values[index] : 0.1 + (unit.seed ?? 0) * 0.01 + timeHours * 0.2;
      observations.push({
        independentUnitId: unit.id,
        conditionId: unit.conditionId ?? "Cond00003",
        roundId: unit.roundId ?? "Round01",
        timeHours,
        value,
      });
    }
  }
  return observations;
}

test("r31 conformal-cross-condition: synthetic panel covers metadata fallback, zero-radius source and per-target buckets", async (t) => {
  const { directory, preload } = await harness(t);
  const units = [];
  for (let condition = 0; condition < 24; condition += 1) {
    for (let curve = 0; curve < 12; curve += 1) {
      const base = 0.1 + condition * 0.01 + curve * 0.005;
      units.push({
        id: `C${String(condition).padStart(2, "0")}-U${String(curve).padStart(2, "0")}`,
        conditionId: `Cond${String(condition).padStart(5, "0")}`,
        values: condition === 0 ? [0.5, 0.5] : [base, base + 0.2],
      });
    }
  }
  const dataset = await writeJson(directory, "panel.json", { observations: observationsFor(units) });
  const output = join(directory, "cross.json");
  const result = runStubbed(preload, "conformal-cross-condition.js", ["--replicates", "100", "--json-out", output], {
    "figshare-cross-condition-panel-v1.json": dataset,
  });
  assert.equal(result.status, 0, result.stderr);
  const report = JSON.parse(await readFile(output, "utf8"));
  assert.equal(report.kind, "ecolab.conformal-cross-condition");
  assert.equal(report.dataset.id, "figshare-cross-condition-panel-v1");
  assert.equal(report.dataset.roundId, null);
  assert.equal(report.dataset.conditionCount, 24);
  assert.equal(report.dataset.curveCount, 288);
  assert.equal(report.dataset.excludedCurveCount, 0);
  assert.equal(report.dataset.completeCurveCount, 288);
  assert.equal(report.dataset.timePointCount, 2);
  assert.equal(report.settings.replicates, 100);
  assert.equal(report.settings.sourceConditionCount, 8);
  assert.equal(report.settings.targetCurveCount, 12);
  assert.equal(report.withinCondition.length, 1);
  assert.equal(report.crossCondition.length, 1);
  assert.equal(report.mixedPool.length, 3);
  assert.equal(report.calibrationCountSweep.length, 3);
  assert.equal(report.crossCondition[0].perTargetCondition.length, 24);
  assert.equal(report.crossCondition[0].radius.quantiles["0.05"], 0);
  assert.ok(Number.isFinite(report.crossCondition[0].requiredRadiusMultiplier));
  assert.ok(report.crossCondition[0].requiredRadiusMultiplier > 0);
});

test("r31 conformal-cross-condition: identical conditions leave the required radius multiplier null", async (t) => {
  const { directory, preload } = await harness(t);
  const units = [];
  for (let condition = 0; condition < 24; condition += 1) {
    for (let curve = 0; curve < 12; curve += 1) {
      units.push({
        id: `C${String(condition).padStart(2, "0")}-U${String(curve).padStart(2, "0")}`,
        conditionId: `Cond${String(condition).padStart(5, "0")}`,
        values: [0.5, 0.5],
      });
    }
  }
  const dataset = await writeJson(directory, "identical-panel.json", { observations: observationsFor(units) });
  const output = join(directory, "identical.json");
  const result = runStubbed(preload, "conformal-cross-condition.js", ["--replicates", "2", "--json-out", output], {
    "figshare-cross-condition-panel-v1.json": dataset,
  });
  assert.equal(result.status, 0, result.stderr);
  const report = JSON.parse(await readFile(output, "utf8"));
  assert.equal(report.crossCondition[0].requiredRadiusMultiplier, null);
  assert.equal(report.crossCondition[0].radius.mean, 0);
  assert.equal(report.crossCondition[0].perTargetCondition.length, 24);
  assert.ok(report.crossCondition[0].perTargetCondition.every(({ coverage, pairs }) => pairs === 0 ? coverage === null : coverage === 1));
  assert.equal(report.crossCondition[0].perTargetCondition.reduce((sum, { pairs }) => sum + pairs, 0), 24);
});

test("r31 conformal-cross-condition: a pool smaller than the 95% calibration requirement throws", async (t) => {
  const { directory, preload } = await harness(t);
  const units = [];
  for (let condition = 0; condition < 9; condition += 1) {
    for (let curve = 0; curve < 11; curve += 1) {
      units.push({
        id: `C${condition}-U${curve}`,
        conditionId: `Cond${String(condition).padStart(5, "0")}`,
        seed: condition * 11 + curve,
      });
    }
  }
  const dataset = await writeJson(directory, "small-panel.json", { observations: observationsFor(units) });
  const output = join(directory, "cross-error.json");
  const result = runStubbed(preload, "conformal-cross-condition.js", [
    "--replicates", "2", "--target-curves", "11", "--source-conditions", "2", "--json-out", output,
  ], { "figshare-cross-condition-panel-v1.json": dataset });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /sorted must be a non-empty array/);
});

test("r31 conformal-marginal-coverage: synthetic panel with a short gap curve covers fallbacks and empty gap coefficients", async (t) => {
  const { directory, preload } = await harness(t);
  const units = [];
  for (let index = 0; index < 24; index += 1) {
    const label = index < 12
      ? `Curve${String(index + 25).padStart(5, "0")}|Round01`
      : `Curve${String(index - 11).padStart(5, "0")}|Round01`;
    units.push({
      id: label,
      conditionId: "Cond00003",
      values: [0, 1, 2].map((time) => 0.1 + index * 0.01 + time * 0.2 + (index % 3) * 0.02),
    });
  }
  units.push({ id: "GapOne|Round01", conditionId: "Cond00003", times: [0, 1], values: [0.2, 0.3] });
  const dataset = await writeJson(directory, "cond.json", { observations: observationsFor(units, [0, 1, 2]) });
  const output = join(directory, "marginal.json");
  const result = runStubbed(preload, "conformal-marginal-coverage.js", [
    "--replicates", "2", "--test-curves", "5", "--json-out", output,
  ], { "figshare-cond00003-replicates-v1.json": dataset });
  assert.equal(result.status, 0, result.stderr);
  const report = JSON.parse(await readFile(output, "utf8"));
  assert.equal(report.kind, "ecolab.conformal-marginal-coverage");
  assert.equal(report.dataset.id, "figshare-cond00003-replicates-v1");
  assert.equal(report.dataset.conditionId, null);
  assert.equal(report.dataset.curveCount, 24);
  assert.equal(report.dataset.excludedCurveCount, 1);
  assert.equal(report.dataset.completeCurveCount, 24);
  assert.equal(report.dataset.timePointCount, 3);
  assert.deepEqual(report.configurations.map(({ testUnits }) => testUnits), [5, 5, 1]);
  assert.ok(report.representativeness !== null);
  assert.ok(report.selection !== null);
  assert.equal(report.bandShape.testCurveCount, 5);
  assert.equal(report.gapCurveSensitivity.gapCurveCount, 1);
  assert.deepEqual(report.gapCurveSensitivity.observationCountByCurve, { "2": 1 });
  assert.equal(report.gapCurveSensitivity.shapeComparison.gap.offset, null);
  assert.equal(report.gapCurveSensitivity.shapeComparison.gap.timeShift, null);
  assert.equal(report.gapCurveSensitivity.shapeComparison.gap.slope, null);
  assert.equal(report.gapCurveSensitivity.shapeComparison.skippedCurveCount, 1);
  assert.equal(report.gapCurveSensitivity.coverage.gapCurvesScoredOnAvailablePoints.pairs, 2);
  assert.equal(report.gapCurveSensitivity.coverage.completeCurves.pairs, 32);
  const farBucket = report.labelAdjacency.buckets.find(({ labelDistance }) => labelDistance === "32+");
  assert.equal(farBucket.pairCount, 0);
  assert.equal(farBucket.meanAbsoluteOffsetDifference, null);
});

test("r31 conformal-marginal-coverage: constant non-bundled curves cover null selection and zero-variance fallbacks", async (t) => {
  const { directory, preload } = await harness(t);
  const units = Array.from({ length: 24 }, (_, index) => ({
    id: `Curve${String(index + 1).padStart(5, "0")}|Round01`,
    conditionId: "Cond00003",
    values: [0.5, 0.5, 0.5],
  }));
  const dataset = await writeJson(directory, "constant.json", { observations: observationsFor(units, [0, 1, 2]) });
  const output = join(directory, "marginal-constant.json");
  const result = runStubbed(preload, "conformal-marginal-coverage.js", [
    "--replicates", "2", "--test-curves", "5", "--json-out", output,
  ], { "figshare-cond00003-replicates-v1.json": dataset });
  assert.equal(result.status, 0, result.stderr);
  const report = JSON.parse(await readFile(output, "utf8"));
  assert.equal(report.dataset.id, "figshare-cond00003-replicates-v1");
  assert.equal(report.dataset.conditionId, null);
  assert.equal(report.representativeness, null);
  assert.equal(report.selection, null);
  assert.equal(report.empiricalShape.offsetSd, 0);
  assert.equal(report.empiricalShape.timeShiftSdHours, 0);
  assert.equal(report.empiricalShape.slopeRelativeSd, 0);
  assert.equal(report.labelAdjacency.curveCount, 0);
  assert.equal(report.labelAdjacency.overallMeanAbsoluteOffsetDifference, null);
  assert.ok(report.labelAdjacency.buckets.every(({ pairCount, meanAbsoluteOffsetDifference }) => pairCount === 0 && meanAbsoluteOffsetDifference === null));
  assert.equal(report.gapCurveSensitivity.gapCurveCount, 0);
  assert.equal(report.gapCurveSensitivity.coverage.gapCurvesScoredOnAvailablePoints.coverage, null);
  assert.equal(report.gapCurveSensitivity.shapeComparison.gap.offset, null);
  assert.equal(report.bandShape.timeWeighted.widthRatioToConstant, null);
});

test("r31 conformal-marginal-coverage: dataset guards reject too few curves, non-finite values and an impossible configuration", async (t) => {
  const { directory, preload } = await harness(t);
  const makeUnits = (count) => Array.from({ length: count }, (_, index) => ({
    id: `Curve${String(index + 1).padStart(5, "0")}|Round01`,
    conditionId: "Cond00003",
    values: [0.1 + index * 0.01, 0.3 + index * 0.01, 0.5 + index * 0.01],
  }));
  const cases = [
    ["too-few", makeUnits(19), /Only 19 curves share the dominant time support; the study needs more\./],
    ["non-finite", makeUnits(24).map((unit, index) => index === 0 ? { ...unit, values: [0.1, null, 0.5] } : unit), /Curve Curve00001\|Round01 does not match the common time support\./],
    ["impossible", makeUnits(20), /Not enough curves for the 0\.95 configuration\./],
  ];
  for (const [name, units, pattern] of cases) {
    const dataset = await writeJson(directory, `${name}.json`, { observations: observationsFor(units, [0, 1, 2]) });
    const output = join(directory, `${name}-out.json`);
    const result = runStubbed(preload, "conformal-marginal-coverage.js", [
      "--replicates", "2", "--test-curves", "5", "--json-out", output,
    ], { "figshare-cond00003-replicates-v1.json": dataset });
    assert.equal(result.status, 1, name);
    assert.match(result.stderr, pattern, name);
  }
});

test("r31 conformal-round-aware: synthetic cross-round panel with a non-finite covariate covers fallback and weight branches", async (t) => {
  const { directory, preload } = await harness(t);
  const units = [];
  for (const round of ["Round01", "Round03", "Round04"]) {
    for (let index = 0; index < 9; index += 1) {
      const infinite = round === "Round04" && index < 4;
      units.push({
        id: `${round}-U${index}`,
        roundId: round,
        values: infinite ? [0, Infinity] : [0.1 + index * 0.01, 0.3 + index * 0.01],
      });
    }
  }
  const text = JSON.stringify({ observations: observationsFor(units) }, (key, value) => value === Infinity ? "__INF__" : value)
    .replaceAll('"__INF__"', "1e309");
  const dataset = join(directory, "round-aware.json");
  await writeFile(dataset, text);
  const output = join(directory, "round-aware-out.json");
  const result = runStubbed(preload, "conformal-round-aware.js", ["--replicates", "10", "--json-out", output], {
    "figshare-cond00007-cross-round-v1.json": dataset,
  });
  assert.equal(result.status, 0, result.stderr);
  const report = JSON.parse(await readFile(output, "utf8"));
  assert.equal(report.kind, "ecolab.conformal-round-aware");
  assert.equal(report.dataset.id, "figshare-cond00007-cross-round-v1");
  assert.deepEqual(report.dataset.roundIds, ["Round01", "Round03", "Round04"]);
  assert.equal(report.dataset.curveCount, 27);
  assert.equal(report.dataset.excludedCurveCount, 0);
  assert.equal(report.dataset.completeCurveCount, 27);
  assert.equal(report.dataset.timePointCount, 2);
  assert.equal(report.settings.replicates, 10);
  assert.equal(report.settings.weightCap, 10);
  assert.deepEqual(Object.keys(report.results).sort(), ["Round01", "Round03", "Round04"]);
  for (const roundId of report.dataset.roundIds) {
    const entry = report.results[roundId];
    assert.equal(entry.curveCount, 9);
    for (const mode of ["leaveOneRoundOut", "mondrian", "weighted"]) {
      assert.ok(entry[mode].coverage === null || (entry[mode].coverage >= 0 && entry[mode].coverage <= 1), `${roundId} ${mode}`);
      assert.match(entry[mode].scope, /DEVELOPMENT_ALREADY_VIEWED/);
    }
    assert.ok(Number.isFinite(entry.weighted.meanTotalWeightBeforeRadius));
  }
});

test("r31 conformal-round-aware: round-count and per-round curve guards reject invalid panels", async (t) => {
  const { directory, preload } = await harness(t);
  const build = (rounds) => {
    const units = [];
    for (const [round, count] of rounds) {
      for (let index = 0; index < count; index += 1) {
        units.push({ id: `${round}-U${index}`, roundId: round, seed: index });
      }
    }
    return { observations: observationsFor(units) };
  };
  const cases = [
    ["two-rounds", [["Round01", 9], ["Round03", 9]], /Leave-one-round-out needs at least three rounds\./],
    ["small-round", [["Round01", 9], ["Round03", 9], ["Round04", 8]], /Round Round04 has too few complete curves for the study\./],
  ];
  for (const [name, rounds, pattern] of cases) {
    const dataset = await writeJson(directory, `${name}.json`, build(rounds));
    const output = join(directory, `${name}-out.json`);
    const result = runStubbed(preload, "conformal-round-aware.js", ["--replicates", "10", "--json-out", output], {
      "figshare-cond00007-cross-round-v1.json": dataset,
    });
    assert.equal(result.status, 1, name);
    assert.match(result.stderr, pattern, name);
  }
});

test("r31 conformal-round-transfer: synthetic rounds cover metadata fallbacks and the single-round guard", async (t) => {
  const { directory, preload } = await harness(t);
  const build = (rounds) => {
    const units = [];
    for (const [round, count] of rounds) {
      for (let index = 0; index < count; index += 1) {
        units.push({ id: `${round}-U${index}`, roundId: round, seed: index });
      }
    }
    return { observations: observationsFor(units) };
  };
  const dataset = await writeJson(directory, "transfer.json", build([["Round01", 9], ["Round03", 9], ["Round04", 9]]));
  const output = join(directory, "transfer-out.json");
  const result = runStubbed(preload, "conformal-round-transfer.js", ["--replicates", "2", "--json-out", output], {
    "figshare-cond00007-cross-round-v1.json": dataset,
  });
  assert.equal(result.status, 0, result.stderr);
  const report = JSON.parse(await readFile(output, "utf8"));
  assert.equal(report.kind, "ecolab.conformal-round-transfer");
  assert.equal(report.dataset.id, "figshare-cond00007-cross-round-v1");
  assert.equal(report.dataset.conditionId, "Cond00007");
  assert.equal(report.dataset.timePointCount, 2);
  assert.deepEqual(report.dataset.timeWindowHours, [0, 1]);
  assert.deepEqual(report.dataset.rounds.map(({ round }) => round), ["Round01", "Round03", "Round04"]);
  assert.equal(report.results.length, 3);
  assert.ok(report.results.every(({ crossRound }) => crossRound.length === 2));
  assert.equal(report.mixedPool.length, 3);
  assert.equal(report.summary.nominalLevel, 0.8);
  assert.ok(report.summary.withinRoundCoverage.coverage >= 0 && report.summary.withinRoundCoverage.coverage <= 1);

  const single = await writeJson(directory, "single.json", build([["Round01", 9]]));
  const error = runStubbed(preload, "conformal-round-transfer.js", ["--replicates", "2", "--json-out", join(directory, "single-out.json")], {
    "figshare-cond00007-cross-round-v1.json": single,
  });
  assert.equal(error.status, 1);
  assert.match(error.stderr, /Only 1 round\(s\) have enough complete curves for a transfer test\./);
});

test("r31 conformal-selection-transfer: synthetic pools cover the full report and all selection guards", async (t) => {
  const { directory, preload } = await harness(t);
  const trainingUnits = [];
  for (let index = 0; index < 24; index += 1) {
    const label = index < 12
      ? `Curve${String(index + 1).padStart(5, "0")}|Round01`
      : `Curve${String(index + 13).padStart(5, "0")}|Round01`;
    trainingUnits.push({ id: label, conditionId: "Cond00003", seed: index });
  }
  const round04Units = Array.from({ length: 9 }, (_, index) => ({
    id: `R04-${index}`, roundId: "Round04", conditionId: "Cond00007", seed: index + 30,
  }));
  const round02Units = Array.from({ length: 9 }, (_, index) => ({
    id: `R02-${index}`, roundId: "Round02", conditionId: "Cond00042", seed: index + 40,
  }));
  const training = await writeJson(directory, "training.json", { observations: observationsFor(trainingUnits) });
  const round04 = await writeJson(directory, "round04.json", { observations: observationsFor(round04Units) });
  const round02 = await writeJson(directory, "round02.json", { observations: observationsFor(round02Units) });
  const map = {
    "figshare-cond00003-replicates-v1.json": training,
    "figshare-cond00007-cross-round-v1.json": round04,
    "figshare-cross-condition-panel-v1.json": round02,
  };
  const output = join(directory, "selection.json");
  const result = runStubbed(preload, "conformal-selection-transfer.js", ["--replicates", "2", "--json-out", output], map);
  assert.equal(result.status, 0, result.stderr);
  const report = JSON.parse(await readFile(output, "utf8"));
  assert.equal(report.kind, "ecolab.conformal-selection-transfer");
  assert.deepEqual(Object.keys(report.datasets).sort(), ["round02", "round04", "training"]);
  assert.equal(report.selectionRule.stratifiedLabels.length, 12);
  assert.equal(report.selectionRule.contiguousLabels.length, 12);
  assert.deepEqual(Object.keys(report.arms).sort(), ["contiguous", "stratified"]);
  for (const arm of Object.values(report.arms)) {
    assert.deepEqual(Object.keys(arm.pools).sort(), ["inPoolRemaining", "round02Panel", "round04Cond00007"]);
    for (const pool of Object.values(arm.pools)) {
      assert.ok(pool.coverage >= 0 && pool.coverage <= 1);
      assert.ok(pool.curveCount > 0);
    }
  }

  const badValue = await writeJson(directory, "bad-value.json", {
    observations: observationsFor(trainingUnits).map((row, index) => index === 0 ? { ...row, value: null } : row),
  });
  const noBundled = await writeJson(directory, "no-bundled.json", {
    observations: observationsFor(Array.from({ length: 24 }, (_, index) => ({
      id: `Curve${String(index + 1).padStart(5, "0")}|Round01`, conditionId: "Cond00003", seed: index,
    }))),
  });
  const onlyBundled = await writeJson(directory, "only-bundled.json", {
    observations: observationsFor(Array.from({ length: 12 }, (_, index) => ({
      id: `Curve${String(index + 25).padStart(5, "0")}|Round01`, conditionId: "Cond00003", seed: index,
    }))),
  });
  const threePoint = await writeJson(directory, "three-point.json", {
    observations: observationsFor(round04Units, [0, 1, 2]),
  });
  const cases = [
    ["non-finite", { ...map, "figshare-cond00003-replicates-v1.json": badValue }, /A selected unit does not match the dominant time support\./],
    ["support", { ...map, "figshare-cond00007-cross-round-v1.json": threePoint }, /The three pools do not share a time support; the comparison would be invalid\./],
    ["no-bundled", { ...map, "figshare-cond00003-replicates-v1.json": noBundled }, /Both selection arms must contain exactly twelve curves\./],
    ["empty-pool", { ...map, "figshare-cond00003-replicates-v1.json": onlyBundled }, /Pool inPoolRemaining is empty\./],
  ];
  for (const [name, stubMap, pattern] of cases) {
    const error = runStubbed(preload, "conformal-selection-transfer.js", ["--replicates", "2", "--json-out", join(directory, `${name}-out.json`)], stubMap);
    assert.equal(error.status, 1, name);
    assert.match(error.stderr, pattern, name);
  }
});
