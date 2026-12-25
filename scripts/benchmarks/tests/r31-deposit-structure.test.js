import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { createRequire, syncBuiltinESMExports } from "node:module";
import { join, resolve } from "node:path";
import { tmpdir } from "node:os";
import { fileURLToPath, pathToFileURL } from "node:url";
import { buildXlsx, columnLetters, workbookEntries } from "../../../src/app/tests/xlsx-fixture.js";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/benchmarks/deposit-structure.js");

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

function workbook(rows) {
  const entries = workbookEntries({ sheetXml: sheetXmlFromRows(rows), sheetNames: ["Sheet1"] });
  return Buffer.from(buildXlsx(entries));
}

const evaluationHeader = ["Label", "Assay ID", "Condition ID", "K", "r", "K_info", "r_info", "", "", ""];
const legendRows = [
  ["", "", "", "", "", "", "", "", "K_info", ""],
  ["", "", "", "", "", "", "", "", "0", "highly reliable and used in the study"],
  ["", "", "", "", "", "", "", "", "1", "reliable with caveat"],
  ["", "", "", "", "", "", "", "", "r_info", ""],
  ["", "", "", "", "", "", "", "", "0", "reliable"],
  ["", "", "", "", "", "", "", "", "1", "unreliable"],
];

const evaluationRows = [
  evaluationHeader,
  ...legendRows,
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

function patchFs({ evaluation, composition, existing = null, writes }) {
  const require = createRequire(import.meta.url);
  const fsp = require("node:fs/promises");
  const originalRead = fsp.readFile;
  const originalWrite = fsp.writeFile;
  fsp.readFile = async (path, ...rest) => {
    const name = String(path);
    if (name.endsWith("BW25113_GrowthDataEvaluation.xlsx")) return evaluation;
    if (name.endsWith("BW25113_Medium composition.xlsx")) return composition;
    if (name.endsWith("accuracy-deposit-structure.json") && existing !== null) return existing;
    return originalRead(path, ...rest);
  };
  fsp.writeFile = async (path, data) => {
    writes.push({ path: String(path), data: String(data) });
  };
  syncBuiltinESMExports();
  return () => {
    fsp.readFile = originalRead;
    fsp.writeFile = originalWrite;
    syncBuiltinESMExports();
  };
}

let modulePromise;
let mainResult;

async function loadModule() {
  if (!modulePromise) {
    modulePromise = (async () => {
      const writes = [];
      const logs = [];
      const originalLog = console.log;
      const originalArgv = process.argv;
      const originalExitCode = process.exitCode;
      const restore = patchFs({
        evaluation: workbook(evaluationRows),
        composition: workbook(compositionRows),
        writes,
      });
      console.log = (...args) => logs.push(args.join(" "));
      process.argv = [process.execPath, scriptPath];
      process.exitCode = 0;
      try {
        const module = await import(pathToFileURL(scriptPath).href);
        mainResult = { writes, logs, exitCode: process.exitCode };
        return module;
      } finally {
        process.argv = originalArgv;
        process.exitCode = originalExitCode;
        console.log = originalLog;
        restore();
      }
    })();
  }
  return modulePromise;
}

async function computeWith({ evaluationRows: evalRows, compositionRows: compRows }) {
  const { computeStructure } = await loadModule();
  const writes = [];
  const restore = patchFs({
    evaluation: workbook(evalRows),
    composition: workbook(compRows),
    writes,
  });
  try {
    return await computeStructure();
  } finally {
    restore();
  }
}

test("r31 deposit-structure: main writes the structure for a synthetic deposit", async () => {
  await loadModule();
  assert.equal(mainResult.exitCode, 0);
  assert.equal(mainResult.writes.length, 1);
  assert.ok(mainResult.writes[0].path.endsWith("data/derived/accuracy-deposit-structure.json"));
  const structure = JSON.parse(mainResult.writes[0].data);
  assert.equal(structure.kind, "ecolab.accuracy-deposit-structure");
  assert.deepEqual(structure.totals, {
    curves: 7,
    conditions: 6,
    reliableCurves: 5,
    reliableConditions: 4,
    curvesWithPositiveR: 6,
    conditionsWithNoReliableCurve: 2,
    distinctCompositions: 5,
  });
  assert.deepEqual(structure.design.modalComposition.conditions, ["CondA", "CondB"]);
  assert.equal(structure.crossRound.conditionsInTwoOrMoreRounds, 1);
  assert.ok(mainResult.logs.some((line) => line.includes("curves=7 conditions=6")));
});

test("r31 deposit-structure: a missing required column is rejected", async () => {
  const header = ["Label", "Assay ID", "Condition ID", "K", "r", "K_info", "", "", "", ""];
  await assert.rejects(
    computeWith({
      evaluationRows: [header, ...legendRows, ["Curve00001", "Round01_0001", "CondA", 1, 0.5, 0, 0]],
      compositionRows,
    }),
    /BW25113_GrowthDataEvaluation\.xlsx has no "r_info" column; the sheet layout changed\./,
  );
});

test("r31 deposit-structure: quoted CSV fields, multiline headers, R-prefixed assays and non-Curve rows", async () => {
  const quotedEvaluation = [
    evaluationHeader,
    ["", "", "", "", "", "", "", "", "K_info", ""],
    ["", "", "", "", "", "", "", "", "0", "highly reliable and used in the study"],
    ["", "", "", "", "", "", "", "", "r_info", ""],
    ["", "", "", "", "", "", "", "", "0", "reliable"],
    ["", "", "", "", "", "", "", "", "1", 'He said "hi", ok'],
    ["Curve00001", "R01_0001", "CondA", 1, 0.5, 0, 0],
    ["Curve00002", "R01_0002", "CondA", 1, 0.4, 0, 1],
  ];
  const quotedComposition = [
    ["Label", "Assay ID", "Condition ID", "Glucose\r\n(mM)", "NaCl, mM", "MgSO4"],
    ["Curve00001", "R01_0001", "CondA", 10, 0, 1],
    ["Curve00002", "R01_0002", "CondB", 10, 0, 1],
    ["NotACurve", "R01_9999", "CondZ", 1, 1, 1],
  ];
  const structure = await computeWith({ evaluationRows: quotedEvaluation, compositionRows: quotedComposition });
  assert.equal(structure.reliabilityCodes.legendFromWorkbook.r_info["1"], 'He said "hi", ok');
  assert.equal(structure.rounds[0].round, "R01");
  assert.equal(structure.design.compoundCount, 3);
  assert.deepEqual(Object.keys(structure.design.modalComposition.vector), ["Glucose (mM)", "NaCl, mM", "MgSO4"]);
  assert.equal(structure.totals.conditions, 2);
});

test("r31 deposit-structure: modal ties, three-round conditions and pure OFAT designs", async () => {
  const evaluation = [
    evaluationHeader,
    ...legendRows,
    ["Curve00001", "Round01_0001", "CondB", 1, 0.5, 0, 0],
    ["Curve00002", "Round01_0002", "CondC", 1, 0.5, 0, 0],
    ["Curve00003", "Round02_0001", "CondA", 1, 0.5, 0, 0],
    ["Curve00004", "Round02_0002", "CondD", 1, 0.5, 0, 0],
    ["Curve00005", "Round03_0001", "CondA", 1, 0.5, 0, 0],
    ["Curve00006", "Round01_0003", "CondA", 1, 0.5, 0, 0],
  ];
  const composition = [
    ["Label", "Assay ID", "Condition ID", "Glucose", "NaCl", "MgSO4"],
    ["Curve00001", "Round01_0001", "CondB", 10, 0, 1],
    ["Curve00002", "Round01_0002", "CondC", 10, 0, 1],
    ["Curve00003", "Round02_0001", "CondA", 20, 0, 1],
    ["Curve00004", "Round02_0002", "CondD", 20, 0, 1],
    ["Curve00005", "Round03_0001", "CondA", 20, 0, 1],
    ["Curve00006", "Round01_0003", "CondA", 20, 0, 1],
  ];
  const structure = await computeWith({ evaluationRows: evaluation, compositionRows: composition });
  assert.deepEqual(structure.design.modalComposition.conditions, ["CondA", "CondD"]);
  assert.deepEqual(structure.design.modalComposition.vector, { Glucose: 20, NaCl: 0, MgSO4: 1 });
  assert.equal(structure.crossRound.conditionsInThreeRounds, 1);
  assert.equal(structure.design.ofat.count, 4);
  assert.equal(structure.design.mixture.count, 0);
  assert.equal(structure.design.mixture.idRange, null);
});

test("r31 deposit-structure: all-zero concentrations and a single condition use null fallbacks", async () => {
  const evaluation = [
    evaluationHeader,
    ...legendRows,
    ["Curve00001", "Round01_0001", "CondA", 1, 0.5, 0, 0],
  ];
  const composition = [
    ["Label", "Assay ID", "Condition ID", "Glucose", "NaCl", "MgSO4"],
    ["Curve00001", "Round01_0001", "CondA", 0, 0, 0],
  ];
  const structure = await computeWith({ evaluationRows: evaluation, compositionRows: composition });
  assert.equal(structure.concentrationScale.zeroCells, 3);
  assert.equal(structure.concentrationScale.minPositive, null);
  assert.equal(structure.concentrationScale.medianPositive, null);
  assert.equal(structure.concentrationScale.maxPositive, null);
  assert.equal(structure.nearestNeighbour.min, Infinity);
  assert.equal(structure.nearestNeighbour.median, Infinity);
  assert.equal(structure.nearestNeighbour.max, Infinity);
  assert.equal(structure.duplicateCompositions.groups, 0);
});

const CHECK_PRELOAD_SOURCE = `import { createRequire, syncBuiltinESMExports } from "node:module";
import { readFileSync } from "node:fs";
const require = createRequire(import.meta.url);
const fsp = require("node:fs/promises");
const originalRead = fsp.readFile;
const map = JSON.parse(process.env.R31_STUB_MAP ?? "{}");
fsp.readFile = async (path, ...rest) => {
  const name = String(path);
  for (const [suffix, file] of Object.entries(map)) {
    if (name.endsWith(suffix)) return readFileSync(file, typeof rest[0] === "string" ? rest[0] : undefined);
  }
  return originalRead(path, ...rest);
};
syncBuiltinESMExports();
`;

test("r31 deposit-structure: --check accepts the frozen record and rejects drift", async (t) => {
  await loadModule();
  assert.ok(mainResult && mainResult.writes.length === 1);
  const directory = await mkdtemp(join(tmpdir(), "ecolab-r31-deposit-check-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const preload = join(directory, "preload.mjs");
  const evaluation = join(directory, "evaluation.xlsx");
  const composition = join(directory, "composition.xlsx");
  const matching = join(directory, "matching.json");
  const drifted = join(directory, "drifted.json");
  await writeFile(preload, CHECK_PRELOAD_SOURCE);
  await writeFile(evaluation, workbook(evaluationRows));
  await writeFile(composition, workbook(compositionRows));
  await writeFile(matching, mainResult.writes[0].data);
  await writeFile(drifted, "{}\n");
  const runCheck = (existing) => spawnSync(process.execPath, ["--import", preload, scriptPath, "--check"], {
    cwd: rootPath,
    encoding: "utf8",
    timeout: 60_000,
    env: {
      ...process.env,
      R31_STUB_MAP: JSON.stringify({
        "BW25113_GrowthDataEvaluation.xlsx": evaluation,
        "BW25113_Medium composition.xlsx": composition,
        "accuracy-deposit-structure.json": existing,
      }),
    },
  });
  const pass = runCheck(matching);
  assert.equal(pass.status, 0, pass.stderr);
  assert.match(pass.stdout, /deposit structure matches the frozen record/);
  const drift = runCheck(drifted);
  assert.equal(drift.status, 1);
  assert.match(drift.stderr, /data\/derived\/accuracy-deposit-structure\.json is out of date with the workbooks\./);
});
