import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/benchmarks/time-weighted-band.js");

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

function observationsFor(units, times = [0, 1]) {
  const observations = [];
  for (const unit of units) {
    for (const [index, timeHours] of times.entries()) {
      const value = unit.values ? unit.values[index] : 0.1 + (unit.seed ?? 0) * 0.01 + timeHours * 0.2;
      observations.push({
        independentUnitId: unit.id,
        conditionId: unit.conditionId,
        roundId: unit.roundId,
        timeHours,
        value,
      });
    }
  }
  return observations;
}

async function harness(t) {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-r31-twb-"));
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

function runStubbed(preload, args, map) {
  return spawnSync(process.execPath, ["--import", preload, scriptPath, ...args], {
    cwd: rootPath,
    encoding: "utf8",
    timeout: 120_000,
    env: { ...process.env, R31_STUB_MAP: JSON.stringify(map) },
  });
}

test("r31 time-weighted-band: flat two-point panel covers zero-variance fallbacks, floor-free weights and the leave-one-round-out skip", async (t) => {
  const { directory, preload } = await harness(t);
  const panelUnits = [];
  for (const conditionId of ["CondA", "CondB"]) {
    for (let index = 0; index < 9; index += 1) {
      panelUnits.push({ id: `P-${conditionId}-${index}`, conditionId, values: [0.1, 0.5] });
    }
  }
  const crossUnits = [];
  for (const [roundId, count] of [["Round01", 4], ["Round03", 3], ["Round04", 9]]) {
    for (let index = 0; index < count; index += 1) {
      crossUnits.push({ id: `${roundId}-${index}`, roundId, values: [0.1, 0.5] });
    }
  }
  const panel = await writeJson(directory, "panel.json", { observations: observationsFor(panelUnits) });
  const crossRound = await writeJson(directory, "cross-round.json", { observations: observationsFor(crossUnits) });
  const output = join(directory, "time-weighted.json");
  const result = runStubbed(preload, ["--replicates", "2", "--json-out", output], {
    "figshare-cross-condition-panel-v1.json": panel,
    "figshare-cond00007-cross-round-v1.json": crossRound,
  });
  assert.equal(result.status, 0, result.stderr);
  const report = JSON.parse(await readFile(output, "utf8"));
  assert.equal(report.kind, "ecolab.time-weighted-band-evaluation");
  assert.equal(report.replicates, 2);
  assert.equal(report.datasets.panel.units, 18);
  assert.equal(report.datasets.panel.conditions, 2);
  assert.equal(report.datasets.panel.usedConditions, 2);
  assert.equal(report.datasets.crossRound.units, 16);
  assert.deepEqual(report.datasets.crossRound.rounds, { Round01: 4, Round03: 3, Round04: 9 });
  assert.deepEqual(report.datasets.crossRound.loroRounds, ["Round01", "Round03", "Round04"]);
  assert.equal(report.results.length, 3);
  const leaveOneRoundOut = report.results.find(({ name }) => name === "leave_one_round_out");
  assert.equal(leaveOneRoundOut.testUnitsPerReplicate, 7);
  assert.equal(leaveOneRoundOut.coverage, 1);
  assert.equal(leaveOneRoundOut.gapInStandardErrors, null);
  assert.equal(leaveOneRoundOut.floor.fractionOfPoints, 0);
  assert.equal(leaveOneRoundOut.floor.coverageAtFloorPoints, null);
  for (const arm of Object.values(leaveOneRoundOut.epsilonSensitivity)) {
    assert.equal(arm.gapInStandardErrors, null);
  }
  const thresholds = Object.fromEntries(report.thresholds.map(({ name, ...rest }) => [name, rest]));
  assert.equal(thresholds.leave_one_round_out.coverageWithinTwoStandardErrors, false);
  assert.equal(thresholds.leave_one_round_out.epsilonArmsAtMost090AndWithinTwoStandardErrors, false);
});

test("r31 time-weighted-band: mismatched time support, empty panel, missing Round04 and too few rounds are rejected", async (t) => {
  const { directory, preload } = await harness(t);
  const panel = await writeJson(directory, "panel.json", {
    observations: observationsFor(Array.from({ length: 18 }, (_, index) => ({
      id: `P-${index}`, conditionId: `Cond${index % 2}`, values: [0.1, 0.5],
    }))),
  });
  const crossThree = await writeJson(directory, "cross-three.json", {
    observations: observationsFor(Array.from({ length: 27 }, (_, index) => ({
      id: `R-${index}`, roundId: ["Round01", "Round03", "Round04"][Math.floor(index / 9)], seed: index,
    })), [0, 1, 2]),
  });
  const crossTwo = await writeJson(directory, "cross-two.json", {
    observations: observationsFor(Array.from({ length: 27 }, (_, index) => ({
      id: `R-${index}`, roundId: ["Round01", "Round03", "Round04"][Math.floor(index / 9)], seed: index,
    }))),
  });
  const panelSmall = await writeJson(directory, "panel-small.json", {
    observations: observationsFor(Array.from({ length: 8 }, (_, index) => ({
      id: `P-${index}`, conditionId: `Cond${index % 2}`, values: [0.1, 0.5],
    }))),
  });
  const crossNoRound04 = await writeJson(directory, "cross-no-round04.json", {
    observations: observationsFor(Array.from({ length: 18 }, (_, index) => ({
      id: `R-${index}`, roundId: index < 9 ? "Round01" : "Round03", seed: index,
    }))),
  });
  const crossOnlyRound04 = await writeJson(directory, "cross-only-round04.json", {
    observations: observationsFor(Array.from({ length: 9 }, (_, index) => ({
      id: `R-${index}`, roundId: "Round04", seed: index,
    }))),
  });
  const cases = [
    ["time-support", panel, crossThree, /The two datasets must share one time support\./],
    ["empty-panel", panelSmall, crossTwo, /The Round02 panel has no condition with enough curves\./],
    ["missing-round04", panel, crossNoRound04, /Round04 has too few complete curves\./],
    ["too-few-rounds", panel, crossOnlyRound04, /Leave-one-round-out needs at least two usable rounds\./],
  ];
  for (const [name, panelFile, crossFile, pattern] of cases) {
    const result = runStubbed(preload, ["--replicates", "2", "--json-out", join(directory, `${name}-out.json`)], {
      "figshare-cross-condition-panel-v1.json": panelFile,
      "figshare-cond00007-cross-round-v1.json": crossFile,
    });
    assert.equal(result.status, 1, name);
    assert.match(result.stderr, pattern, name);
  }
});
