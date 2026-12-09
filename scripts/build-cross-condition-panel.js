#!/usr/bin/env node
// Build the cross-condition panel dataset.
//
// Why this exists
// ---------------
// Every admitted curve in the application belongs to a single defined medium
// (`Cond00003`, Round01). A conformal band calibrated on that medium therefore
// answers one question only: how well does the band cover *more curves of the
// same medium*? Whether it covers a *different medium* is untested by the
// bundled data, and no amount of extra Cond00003 curves can answer it.
//
// Round02 of the same Figshare deposit measures 176 different media with twelve
// curves each, all in one experimental round. That is the missing axis: many
// conditions, one round, no round confound. This builder extracts a balanced
// panel of those conditions so the benchmark can ask the cross-condition
// question with committed data instead of an un-repeatable one-off script.
//
// Selection
// ---------
// Only conditions with exactly twelve complete curves are eligible, so no
// condition is over-weighted by having hundreds of replicates. The eligible
// conditions are then sorted by identifier and sampled at an even stride rather
// than taken as a contiguous block: a contiguous run of assay numbers is the
// exact selection defect the bundled subset already exhibits.
//
// Usage
// -----
//   node scripts/build-cross-condition-panel.js --raw <dir with xlsx>
//
// The raw workbook is gitignored, so the derived JSON/CSV are what gets
// committed. Re-running this script against the same workbook must reproduce
// them byte for byte.

import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { openXlsx, worksheetRecords } from "./lib/xlsx-reader.js";

const rootPath = fileURLToPath(new URL("../", import.meta.url));
const DATASET_ID = "figshare-cross-condition-panel-v1";
const OUTPUT_DIR = resolve(rootPath, "validation/datasets", DATASET_ID);

const ROUND_ID = "Round02";
const TIME_WINDOW = [0.5, 22];
const TIME_STEP = 0.5;
const CURVES_PER_CONDITION = 12;
const CONDITION_COUNT = 24;

const SOURCE_FILE = {
  name: "BW25113_Growth_Round02.xlsx",
  fileId: 53453714,
  bytes: 1048361,
  md5: "b65f35616a06f3059e666995572ec350",
  sha256: "ea786d6bd4dda4edb34ba66abeb08c265c69139e596711966c344f5fb5be33a3",
};

const EVALUATION_FILE = {
  name: "BW25113_GrowthDataEvaluation.xlsx",
  bytes: 769714,
  md5: "6df4248797486cb5ecbafd598fb7d28e",
  sha256: "2ae299c04f6a4de7401d3896413030db050b28691764be7940da471f351e03b1",
};

const SOURCE = {
  title: "Bacterial growth profiles across one-thousand chemical-defined media",
  authors: ["Honoka Aida", "Bei-Wen Ying"],
  datasetDoi: "10.6084/m9.figshare.28342064.v1",
  articleDoi: "10.1038/s41597-025-05356-3",
  url: "https://figshare.com/articles/dataset/Bacterial_growth_profiles_across_one-thousand_chemical-defined_media/28342064",
  publishedDate: "2025-05-23T01:20:20Z",
  license: "CC-BY-4.0",
};

const args = process.argv.slice(2);
const rawIndex = args.indexOf("--raw");
const rawDir = resolve(rawIndex === -1 ? "/tmp/figshare-round02-raw" : args[rawIndex + 1]);

function digest(buffer) {
  return {
    md5: createHash("md5").update(buffer).digest("hex"),
    sha256: createHash("sha256").update(buffer).digest("hex"),
  };
}

async function loadVerified(rawPath, spec) {
  if (!existsSync(rawPath)) {
    throw new Error(
      `${spec.name} is missing from ${dirname(rawPath)}.\n` +
      `Download it with:\n  curl -sL -o "${rawPath}" "https://ndownloader.figshare.com/files/${spec.fileId}"`,
    );
  }
  const buffer = await readFile(rawPath);
  const hashes = digest(buffer);
  if (buffer.byteLength !== spec.bytes) throw new Error(`${spec.name}: size ${buffer.byteLength} != ${spec.bytes}`);
  if (hashes.md5 !== spec.md5) throw new Error(`${spec.name}: MD5 ${hashes.md5} != ${spec.md5}`);
  if (hashes.sha256 !== spec.sha256) throw new Error(`${spec.name}: SHA-256 ${hashes.sha256} != ${spec.sha256}`);
  return { buffer, hashes, bytes: buffer.byteLength };
}

// ---- Condition mapping -----------------------------------------------------------
// The evaluation workbook carries one row per assay: Label, Assay ID, Condition ID.
const evaluation = await loadVerified(join(rawDir, EVALUATION_FILE.name), EVALUATION_FILE);
const evaluationWorkbook = openXlsx(evaluation.buffer);
const evaluationSheet = evaluationWorkbook.getSheet(evaluationWorkbook.sheetNames[0]);
const { records: evaluationRecords } = worksheetRecords(evaluationSheet);
const conditionByLabel = new Map();
for (const record of evaluationRecords) {
  const values = record.values;
  const label = values["Label"];
  const assayId = values["Assay ID"];
  const conditionId = values["Condition ID"];
  if (label == null || assayId == null || conditionId == null) continue;
  if (String(assayId).split("_")[0] !== ROUND_ID) continue;
  conditionByLabel.set(String(label), String(conditionId));
}
if (conditionByLabel.size === 0) throw new Error(`No ${ROUND_ID} assays found in the evaluation workbook.`);

// ---- Load the round workbook -----------------------------------------------------
const round = await loadVerified(join(rawDir, SOURCE_FILE.name), SOURCE_FILE);
const roundWorkbook = openXlsx(round.buffer);
const roundSheet = roundWorkbook.getSheet(roundWorkbook.sheetNames[0]);

const headerRow = 1;
const columnByLabel = new Map();
for (let column = 1; column <= roundSheet.maxColumn; column += 1) {
  const value = roundSheet.getValue(`${columnName(column)}${headerRow}`);
  if (value == null) continue;
  const name = String(value);
  if (name === "Time (h)") continue;
  columnByLabel.set(name, columnName(column));
}

const timeRows = [];
for (let row = headerRow + 1; row <= roundSheet.maxRow; row += 1) {
  const value = roundSheet.getValue(`A${row}`);
  if (typeof value !== "number") continue;
  if (value < TIME_WINDOW[0] - 1e-9 || value > TIME_WINDOW[1] + 1e-9) continue;
  timeRows.push({ row, timeHours: value });
}
const expectedTimeCount = Math.round((TIME_WINDOW[1] - TIME_WINDOW[0]) / TIME_STEP) + 1;
if (timeRows.length !== expectedTimeCount) {
  throw new Error(`Expected ${expectedTimeCount} time points in the window, found ${timeRows.length}.`);
}

// ---- Eligible conditions ---------------------------------------------------------
// Eligibility is decided on *complete* curves, not on the label mapping alone: the
// source workbook leaves gaps in some series, and a condition whose twelfth curve is
// truncated must not be selected as if it had twelve.
const valuesByLabel = new Map();
const incompleteLabels = [];
for (const [label, column] of columnByLabel) {
  const values = [];
  let complete = true;
  for (const { row } of timeRows) {
    const value = roundSheet.getValue(`${column}${row}`);
    if (typeof value !== "number" || !Number.isFinite(value)) { complete = false; break; }
    values.push(value);
  }
  if (complete) valuesByLabel.set(label, values);
  else incompleteLabels.push(label);
}

const labelsByCondition = new Map();
for (const label of valuesByLabel.keys()) {
  const conditionId = conditionByLabel.get(label);
  if (conditionId === undefined) continue;
  if (!labelsByCondition.has(conditionId)) labelsByCondition.set(conditionId, []);
  labelsByCondition.get(conditionId).push(label);
}
const eligible = [...labelsByCondition.entries()]
  .filter(([, labels]) => labels.length === CURVES_PER_CONDITION)
  .sort((left, right) => left[0].localeCompare(right[0]));
if (eligible.length < CONDITION_COUNT) {
  throw new Error(`Only ${eligible.length} conditions have exactly ${CURVES_PER_CONDITION} complete curves.`);
}
const stride = Math.floor(eligible.length / CONDITION_COUNT);
const selectedConditions = Array.from({ length: CONDITION_COUNT }, (_, position) => eligible[position * stride]);
if (selectedConditions.some((entry) => entry === undefined)) {
  throw new Error("Even-stride condition sampling produced an empty slot.");
}

// ---- Extract observations --------------------------------------------------------
const observations = [];
const curveCounts = {};
for (const [conditionId, labels] of selectedConditions) {
  let kept = 0;
  for (const label of [...labels].sort()) {
    const values = valuesByLabel.get(label);
    if (values === undefined) continue;
    const unitId = `${label}|${ROUND_ID}`;
    for (const [index, { timeHours }] of timeRows.entries()) {
      observations.push({
        observationId: `${unitId}|timeHours=${Number(timeHours.toFixed(6))}`,
        independentUnitId: unitId,
        conditionId,
        roundId: ROUND_ID,
        role: "replicate",
        timeHours,
        value: values[index],
        measurementType: "od600",
        censoring: "none",
      });
    }
    kept += 1;
  }
  curveCounts[conditionId] = kept;
}

const keptCurves = Object.values(curveCounts).reduce((sum, count) => sum + count, 0);
if (keptCurves !== CONDITION_COUNT * CURVES_PER_CONDITION) {
  throw new Error(`Expected ${CONDITION_COUNT * CURVES_PER_CONDITION} curves, kept ${keptCurves}.`);
}

// ---- Write ----------------------------------------------------------------------
const dataset = {
  schemaVersion: "1.0.0",
  kind: "observation-dataset",
  metadata: {
    datasetId: DATASET_ID,
    source: SOURCE,
    roundId: ROUND_ID,
    conditionIds: selectedConditions.map(([conditionId]) => conditionId),
    purpose:
      "Cross-condition panel: many defined media measured in one experimental round. Exists so a conformal band's "
      + "coverage can be tested on conditions it was not calibrated on, which the single-condition bundled data cannot do.",
    selection: {
      timeWindowHours: TIME_WINDOW,
      timeStepHours: TIME_STEP,
      timePointCount: timeRows.length,
      curvesPerCondition: CURVES_PER_CONDITION,
      conditionCount: CONDITION_COUNT,
      eligibleConditionCount: eligible.length,
      conditionStride: stride,
      selectionRule:
        "Conditions with exactly twelve complete curves, sorted by identifier, sampled at an even stride so the panel "
        + "spans the identifier range instead of taking a contiguous block.",
      curveCount: keptCurves,
      observationCount: observations.length,
      curvesPerConditionObserved: curveCounts,
      incompleteCurveCount: incompleteLabels.length,
      incompleteCurveNote:
        "Curves with a gap inside the time window are excluded from eligibility, so every selected condition has "
        + "twelve complete series rather than twelve labels.",
    },
    verification: {
      sourceFiles: {
        [ROUND_ID]: { name: SOURCE_FILE.name, bytes: round.bytes, ...round.hashes },
        evaluation: { name: EVALUATION_FILE.name, bytes: evaluation.bytes, ...evaluation.hashes },
      },
    },
  },
  observations,
};

await mkdir(OUTPUT_DIR, { recursive: true });
const jsonPath = join(OUTPUT_DIR, `${DATASET_ID}.json`);
const csvPath = join(OUTPUT_DIR, `${DATASET_ID}.csv`);
await writeFile(jsonPath, `${JSON.stringify(dataset, null, 1)}\n`);

const csvLines = ["independentUnitId,conditionId,roundId,timeHours,value"];
for (const row of observations) {
  csvLines.push(`${row.independentUnitId},${row.conditionId},${row.roundId},${row.timeHours},${row.value}`);
}
await writeFile(csvPath, `${csvLines.join("\n")}\n`);

const checksums = {
  datasetId: DATASET_ID,
  source: SOURCE,
  files: {},
  verification: dataset.metadata.verification,
};
for (const path of [jsonPath, csvPath]) {
  const buffer = await readFile(path);
  checksums.files[path.split("/").pop()] = { bytes: buffer.byteLength, ...digest(buffer) };
}
await writeFile(join(OUTPUT_DIR, "checksums.json"), `${JSON.stringify(checksums, null, 2)}\n`);

console.log(JSON.stringify({
  output: `validation/datasets/${DATASET_ID}`,
  roundId: ROUND_ID,
  eligibleConditionCount: eligible.length,
  conditionStride: stride,
  conditions: selectedConditions.map(([conditionId]) => conditionId),
  curveCount: keptCurves,
  observationCount: observations.length,
  timePointCount: timeRows.length,
  incompleteCurveCount: incompleteLabels.length,
  files: checksums.files,
}, null, 2));

function columnName(column) {
  let name = "";
  let value = column;
  while (value > 0) {
    const remainder = (value - 1) % 26;
    name = String.fromCharCode(65 + remainder) + name;
    value = Math.floor((value - 1) / 26);
  }
  return name;
}
