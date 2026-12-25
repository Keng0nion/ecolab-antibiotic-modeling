#!/usr/bin/env node
/**
 * B8 — whole-deposit structure inventory.
 *
 * Answers a question the accuracy line kept assuming instead of checking: what
 * is actually in the deposit, as a *design*? Every earlier B-line result was
 * reported against "1,004 conditions" and "the (R03,R04) bridge" without
 * anyone writing down how those sets were derived. This script derives them
 * from the two evaluation workbooks and freezes the result in
 * data/derived/accuracy-deposit-structure.json.
 *
 * It reads only files that are already in data/raw/. No network, no downloads.
 *
 * Usage:
 *   node scripts/benchmarks/deposit-structure.js            # write the JSON
 *   node scripts/benchmarks/deposit-structure.js --check    # compare, do not write
 *
 * The --check mode exists so the guard test can assert the frozen numbers still
 * match the workbooks without rewriting them on every run.
 */

import { realpathSync } from "node:fs";
import { readFile, writeFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import { xlsxToCsv } from "../../src/app/research/xlsx-import.js";

const ROOT = fileURLToPath(new URL("../../", import.meta.url));
const RAW = `${ROOT}data/raw/figshare-bw25113-growth-v1/`;
const OUT = `${ROOT}data/derived/accuracy-deposit-structure.json`;

const EVALUATION_FILE = "BW25113_GrowthDataEvaluation.xlsx";
const COMPOSITION_FILE = "BW25113_Medium composition.xlsx";

/**
 * A CSV parser, because the workbook header cells contain newlines
 * ("K2HPO4\r\n(mM)") and a line-oriented split silently shreds them. Splitting
 * on lines is how you end up with 47 columns that look like 90.
 */
function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = "";
  let inQuotes = false;
  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i += 1;
        } else {
          inQuotes = false;
        }
      } else {
        field += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ",") {
      row.push(field);
      field = "";
    } else if (ch === "\n") {
      row.push(field);
      rows.push(row);
      row = [];
      field = "";
    } else if (ch !== "\r") {
      field += ch;
    }
  }
  if (field !== "" || row.length > 0) {
    row.push(field);
    rows.push(row);
  }
  return rows;
}

function normaliseHeader(cell) {
  return cell.replace(/[\r\n]+/gu, " ").replace(/\s+/gu, " ").trim();
}

function quantile(sorted, p) {
  if (sorted.length === 0) return null;
  const index = Math.min(sorted.length - 1, Math.max(0, Math.floor(p * (sorted.length - 1))));
  return sorted[index];
}

function roundKey(assayId) {
  // "Round01_0001" -> "R01"
  return assayId.split("_")[0].replace(/^Round/u, "R");
}

function sha256(bytes) {
  return createHash("sha256").update(bytes).digest("hex");
}

async function readWorkbook(file) {
  const bytes = await readFile(RAW + file);
  const { csv, worksheetName, worksheetCount } = await xlsxToCsv(new Uint8Array(bytes));
  return {
    file,
    bytes: bytes.length,
    sha256: sha256(bytes),
    worksheetName,
    worksheetCount,
    rows: parseCsv(csv),
  };
}

/**
 * Zero handling for the distance metric, stated once and used everywhere: a
 * concentration of exactly 0 mM is mapped to one decade below the smallest
 * positive concentration observed anywhere in the deposit.
 *
 * The obvious choice — map 0 to log10(minPositive) itself — is wrong, and the
 * first version of this script made that mistake. The deposit's smallest
 * positive concentration is 1e-6 mM, which is a value that actually occurs, so
 * putting the floor on it made "compound absent" and "compound present at the
 * lowest concentration" the same point. That manufactured ten spurious
 * zero-distance pairs on top of the five genuine duplicate compositions. A
 * floor one decade below the detection limit keeps the two states distinct and
 * makes the distance between them exactly 1 on that dimension.
 */
function floorLog() {
  return Math.log10(1e-6) - 1;
}
const LOG_FLOOR = floorLog();

export async function computeStructure() {
  const evaluation = await readWorkbook(EVALUATION_FILE);
  const composition = await readWorkbook(COMPOSITION_FILE);

  // ---- curve-level ledger ------------------------------------------------
  const evalHeader = evaluation.rows[0].map(normaliseHeader);
  const evalIndex = Object.fromEntries(evalHeader.map((name, i) => [name, i]));
  for (const required of ["Label", "Assay ID", "Condition ID", "K", "r", "K_info", "r_info"]) {
    if (evalIndex[required] === undefined) {
      throw new Error(`${EVALUATION_FILE} has no "${required}" column; the sheet layout changed.`);
    }
  }
  const curves = evaluation.rows
    .slice(1)
    .filter((row) => typeof row[evalIndex.Label] === "string" && row[evalIndex.Label].startsWith("Curve"));

  const infoLegend = { K_info: {}, r_info: {} };
  // The workbook carries its own legend in a side block (columns H-J): a header
  // row naming the code ("K_info"), then one row per code. Read it rather than
  // hard-coding the meanings: if the authors redefine a code, a hard-coded
  // legend would keep lying.
  let legendSection = null;
  for (const row of evaluation.rows.slice(1)) {
    const name = row[8];
    const code = row[8];
    const description = row[9];
    if (name === "K_info" || name === "r_info") {
      legendSection = name;
      continue;
    }
    if (legendSection && code !== undefined && code !== "" && description) {
      infoLegend[legendSection][code] = description;
    }
  }

  const rounds = new Map();
  const kInfoHistogram = {};
  const rInfoHistogram = {};
  const conditionRounds = new Map();
  const reliableConditions = new Set();
  let reliableCurves = 0;
  let positiveRCurves = 0;

  for (const row of curves) {
    const round = roundKey(row[evalIndex["Assay ID"]]);
    const condition = row[evalIndex["Condition ID"]];
    const r = Number(row[evalIndex.r]);
    const kInfo = row[evalIndex.K_info];
    const rInfo = row[evalIndex.r_info];

    if (!rounds.has(round)) {
      rounds.set(round, { curves: 0, reliableCurves: 0, conditions: new Set(), reliableConditions: new Set() });
    }
    const bucket = rounds.get(round);
    bucket.curves += 1;
    bucket.conditions.add(condition);

    kInfoHistogram[kInfo] = (kInfoHistogram[kInfo] ?? 0) + 1;
    rInfoHistogram[rInfo] = (rInfoHistogram[rInfo] ?? 0) + 1;

    if (r > 0) positiveRCurves += 1;
    const reliable = Number(rInfo) === 0 && r > 0;
    if (reliable) {
      reliableCurves += 1;
      bucket.reliableCurves += 1;
      reliableConditions.add(condition);
      bucket.reliableConditions.add(condition);
    }

    if (!conditionRounds.has(condition)) conditionRounds.set(condition, new Map());
    const perRound = conditionRounds.get(condition);
    perRound.set(round, (perRound.get(round) ?? 0) + 1);
  }

  // ---- composition-level ledger -----------------------------------------
  const compHeader = composition.rows[0].map(normaliseHeader);
  const compIndex = Object.fromEntries(compHeader.map((name, i) => [name, i]));
  const compoundNames = compHeader.slice(3);
  const compositionRows = composition.rows
    .slice(1)
    .filter((row) => typeof row[compIndex.Label] === "string" && row[compIndex.Label].startsWith("Curve"));

  const conditionVector = new Map();
  const vectorOf = (row) => compoundNames.map((_, j) => Number(row[3 + j]) || 0);
  for (const row of compositionRows) {
    const condition = row[compIndex["Condition ID"]];
    if (!conditionVector.has(condition)) conditionVector.set(condition, vectorOf(row));
  }

  const positiveConcentrations = [];
  let zeroCells = 0;
  for (const vector of conditionVector.values()) {
    for (const value of vector) {
      if (value > 0) positiveConcentrations.push(value);
      else zeroCells += 1;
    }
  }
  positiveConcentrations.sort((a, b) => a - b);

  const compositionKey = (vector) => vector.map((x) => x.toPrecision(12)).join("|");
  const byComposition = new Map();
  for (const [condition, vector] of conditionVector) {
    const key = compositionKey(vector);
    if (!byComposition.has(key)) byComposition.set(key, []);
    byComposition.get(key).push(condition);
  }

  // The modal composition is the design's implicit base. Ties are broken by
  // taking the composition whose condition id sorts first, so the choice is
  // deterministic rather than dependent on Map insertion order.
  let modalKey = null;
  let modalMembers = [];
  for (const [key, members] of byComposition) {
    const sorted = [...members].sort();
    if (
      modalKey === null ||
      members.length > modalMembers.length ||
      (members.length === modalMembers.length && sorted[0] < modalMembers[0])
    ) {
      modalKey = key;
      modalMembers = sorted;
    }
  }
  const modalVector = modalKey.split("|").map(Number);

  const differingCoordinates = {};
  const ofatFamilies = {};
  const ofatConditions = [];
  const globalConditions = [];
  for (const [condition, vector] of conditionVector) {
    const changed = [];
    for (let i = 0; i < vector.length; i += 1) {
      if (Math.abs(vector[i] - modalVector[i]) > 1e-12) changed.push(compoundNames[i]);
    }
    differingCoordinates[changed.length] = (differingCoordinates[changed.length] ?? 0) + 1;
    if (changed.length <= 1) {
      ofatConditions.push(condition);
      const family = changed[0] ?? "(none: the modal composition itself)";
      if (!ofatFamilies[family]) ofatFamilies[family] = [];
      ofatFamilies[family].push(condition);
    } else {
      globalConditions.push(condition);
    }
  }
  ofatConditions.sort();
  globalConditions.sort();
  for (const family of Object.keys(ofatFamilies)) ofatFamilies[family].sort();

  // ---- nearest-neighbour distances --------------------------------------
  // Per-dimension RMS in log10 mM, so the number is comparable to "a factor of
  // 10^d on a typical compound" rather than scaling with the 44 dimensions.
  const vectors = [...conditionVector.entries()].map(([condition, vector]) => [
    condition,
    vector.map((value) => (value > 0 ? Math.log10(value) : LOG_FLOOR)),
  ]);
  const nearest = [];
  for (let i = 0; i < vectors.length; i += 1) {
    let best = Infinity;
    let bestCondition = null;
    for (let j = 0; j < vectors.length; j += 1) {
      if (i === j) continue;
      let sum = 0;
      for (let k = 0; k < vectors[i][1].length; k += 1) {
        const delta = vectors[i][1][k] - vectors[j][1][k];
        sum += delta * delta;
      }
      const distance = Math.sqrt(sum) / Math.sqrt(vectors[i][1].length);
      if (distance < best) {
        best = distance;
        bestCondition = vectors[j][0];
      }
    }
    nearest.push({ condition: vectors[i][0], distance: best, nearestCondition: bestCondition });
  }
  const sortedNearest = nearest.map((entry) => entry.distance).sort((a, b) => a - b);

  // ---- cross-round structure --------------------------------------------
  const roundNames = [...rounds.keys()].sort();
  const pairwiseOverlap = {};
  for (let i = 0; i < roundNames.length; i += 1) {
    for (let j = i + 1; j < roundNames.length; j += 1) {
      const a = roundNames[i];
      const b = roundNames[j];
      let shared = 0;
      for (const perRound of conditionRounds.values()) {
        if (perRound.has(a) && perRound.has(b)) shared += 1;
      }
      if (shared > 0) pairwiseOverlap[`${a}-${b}`] = shared;
    }
  }

  const crossRound = [...conditionRounds.entries()]
    .filter(([, perRound]) => perRound.size >= 2)
    .map(([condition, perRound]) => ({
      condition,
      rounds: [...perRound.keys()].sort(),
      curvesPerRound: Object.fromEntries([...perRound.entries()].sort()),
      reliable: reliableConditions.has(condition),
    }))
    .sort((left, right) => left.condition.localeCompare(right.condition));

  const duplicates = [...byComposition.entries()]
    .filter(([, members]) => members.length > 1)
    .map(([, members]) => [...members].sort())
    .sort((left, right) => left[0].localeCompare(right[0]));

  return {
    kind: "ecolab.accuracy-deposit-structure",
    schemaVersion: "1.0.0",
    generatedBy: "node scripts/benchmarks/deposit-structure.js",
    purpose:
      "What the deposit actually is, as a design: rounds, conditions, reliability codes, cross-round bridging, OFAT block and mixture block, and how far apart neighbouring media are. Every B-line claim about 'the conditions' or 'the bridge' is supposed to trace back to this file.",
    inputs: {
      evaluation: { file: evaluation.file, bytes: evaluation.bytes, sha256: evaluation.sha256, worksheet: evaluation.worksheetName },
      composition: {
        file: composition.file,
        bytes: composition.bytes,
        sha256: composition.sha256,
        worksheet: composition.worksheetName,
        compoundColumns: compoundNames.length,
      },
      note: "Both files are the Figshare deposit's own XLSX workbooks, read from data/raw/ after npm run data:acquire:figshare. Nothing here is downloaded by this script.",
    },
    definitions: {
      curve: "One row of BW25113_GrowthDataEvaluation.xlsx, i.e. one fitted growth curve, labelled CurveNNNNN.",
      condition: "A distinct Condition ID. One condition is one medium; it may be assayed many times and, rarely, in more than one round.",
      reliableCurve:
        "r_info == 0 and r > 0. r_info == 0 is the workbook's own code for 'highly reliable and used in the study'; a non-positive r is an unusable fit regardless of the code. This is the definition behind the 1,004-condition count.",
      reliableCondition: "A condition with at least one reliable curve.",
      ofatCondition:
        "A condition whose 44-vector differs from the modal composition in at most one coordinate. 'At most' includes the modal composition itself, which has zero differing coordinates.",
      nearestNeighbourDistance:
        "Per-dimension RMS of the difference in log10(mM) across the 44 compounds, so the unit is roughly 'a factor of 10^d on a typical compound'. A 0 mM entry is mapped to one decade below the smallest positive concentration in the deposit (log10(1e-6)-1 = -7), so 'absent' and 'present at the detection limit' stay distinct.",
    },
    totals: {
      curves: curves.length,
      conditions: conditionVector.size,
      reliableCurves,
      reliableConditions: reliableConditions.size,
      curvesWithPositiveR: positiveRCurves,
      conditionsWithNoReliableCurve: conditionVector.size - reliableConditions.size,
      distinctCompositions: byComposition.size,
    },
    rounds: roundNames.map((round) => {
      const bucket = rounds.get(round);
      return {
        round,
        curves: bucket.curves,
        reliableCurves: bucket.reliableCurves,
        conditions: bucket.conditions.size,
        reliableConditions: bucket.reliableConditions.size,
      };
    }),
    reliabilityCodes: {
      K_info: kInfoHistogram,
      r_info: rInfoHistogram,
      legendFromWorkbook: infoLegend,
      note: "The legend is transcribed from the workbook's own side block (columns H-J), not from the paper, because the workbook is the thing the numbers come from.",
    },
    crossRound: {
      conditionsInTwoOrMoreRounds: crossRound.length,
      conditionsInThreeRounds: crossRound.filter((entry) => entry.rounds.length >= 3).length,
      pairwiseOverlap,
      conditions: crossRound,
    },
    design: {
      compoundCount: compoundNames.length,
      modalComposition: {
        conditions: modalMembers,
        repeats: modalMembers.length,
        vector: Object.fromEntries(compoundNames.map((name, i) => [name, modalVector[i]])),
      },
      differingCoordinatesFromModal: differingCoordinates,
      ofat: {
        count: ofatConditions.length,
        idRange: ofatConditions.length > 0 ? [ofatConditions[0], ofatConditions[ofatConditions.length - 1]] : null,
        families: Object.fromEntries(
          Object.entries(ofatFamilies)
            .sort((left, right) => left[0].localeCompare(right[0]))
            .map(([family, members]) => [family, { count: members.length, conditions: members }]),
        ),
        note: "One family per varied compound, which is what makes this block a dose-response design rather than a random sample.",
      },
      mixture: {
        count: globalConditions.length,
        idRange: globalConditions.length > 0 ? [globalConditions[0], globalConditions[globalConditions.length - 1]] : null,
        differingCoordinates: Object.fromEntries(
          Object.entries(differingCoordinates)
            .filter(([count]) => Number(count) >= 2)
            .sort((left, right) => Number(left[0]) - Number(right[0])),
        ),
      },
    },
    concentrationScale: {
      cells: conditionVector.size * compoundNames.length,
      zeroCells,
      distinctPositiveValues: new Set(positiveConcentrations).size,
      minPositive: positiveConcentrations[0] ?? null,
      medianPositive: quantile(positiveConcentrations, 0.5),
      maxPositive: positiveConcentrations[positiveConcentrations.length - 1] ?? null,
      units: "mM, as declared by the composition workbook's column headers",
    },
    nearestNeighbour: {
      convention: "per-dimension RMS log10 distance; see definitions.nearestNeighbourDistance",
      min: sortedNearest[0] ?? null,
      q10: quantile(sortedNearest, 0.1),
      median: quantile(sortedNearest, 0.5),
      q90: quantile(sortedNearest, 0.9),
      max: sortedNearest[sortedNearest.length - 1] ?? null,
      exactDuplicates: nearest.filter((entry) => entry.distance === 0).length,
      below005: nearest.filter((entry) => entry.distance < 0.05).length,
    },
    duplicateCompositions: {
      groups: duplicates.length,
      conditions: duplicates.flat().length,
      pairs: duplicates,
      note: "These pairs matter for any leave-condition-out split: holding one member out leaves its exact twin in the training set, so the fold is not a real extrapolation. Reported here so B11 does not have to rediscover it.",
    },
  };
}

async function main() {
  const checkOnly = process.argv.includes("--check");
  const structure = await computeStructure();
  const serialised = `${JSON.stringify(structure, null, 2)}\n`;

  if (checkOnly) {
    const existing = await readFile(OUT, "utf8");
    if (existing !== serialised) {
      console.error("data/derived/accuracy-deposit-structure.json is out of date with the workbooks.");
      process.exitCode = 1;
      return;
    }
    console.log("deposit structure matches the frozen record");
    return;
  }

  await writeFile(OUT, serialised, "utf8");
  console.log(
    [
      `wrote ${OUT.replace(ROOT, "")}`,
      `curves=${structure.totals.curves} conditions=${structure.totals.conditions}`,
      `reliableCurves=${structure.totals.reliableCurves} reliableConditions=${structure.totals.reliableConditions}`,
      `crossRound=${structure.crossRound.conditionsInTwoOrMoreRounds} ofat=${structure.design.ofat.count} mixture=${structure.design.mixture.count}`,
      `duplicateCompositions=${structure.duplicateCompositions.groups}`,
    ].join("\n"),
  );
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
