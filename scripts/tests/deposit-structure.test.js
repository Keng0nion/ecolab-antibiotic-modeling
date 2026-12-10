/**
 * Deposit-structure drift guard (B8).
 *
 * data/derived/accuracy-deposit-structure.json is the answer to "how many
 * conditions, which rounds, which bridge" — the questions every other B-line
 * task was answering from memory. A frozen answer that nothing checks rots the
 * same way a hand-frozen baseline does, so this test recomputes the whole
 * structure from the workbooks and demands byte-level agreement.
 *
 * The workbooks are not in every clone: .gitignore excludes data/raw/* and
 * tracks only acquisition.json. So the test skips itself when they are absent,
 * exactly like src/tests/real-dataset.test.js. That skip is the reason
 * .github/workflows/real-dataset.yml exists — it is the only place the
 * non-skipping path runs.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { access, readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

import { computeStructure } from "../benchmarks/deposit-structure.js";

const root = fileURLToPath(new URL("../../", import.meta.url));
const raw = `${root}data/raw/figshare-bw25113-growth-v1/`;
const frozenPath = `${root}data/derived/accuracy-deposit-structure.json`;

const workbooks = ["BW25113_GrowthDataEvaluation.xlsx", "BW25113_Medium composition.xlsx"];

const present = await Promise.all(
  workbooks.map(async (file) => {
    try {
      await access(raw + file);
      return true;
    } catch {
      return false;
    }
  }),
);
const payloadAvailable = present.every(Boolean);
const skip = payloadAvailable ? false : `the deposit workbooks are not in data/raw/ (${workbooks.join(", ")})`;

const frozen = JSON.parse(await readFile(frozenPath, "utf8"));

test("the frozen structure declares itself", () => {
  assert.equal(frozen.kind, "ecolab.accuracy-deposit-structure");
  assert.equal(frozen.schemaVersion, "1.0.0");
  // The definitions block is the point of the file: a count without a stated
  // definition is a number nobody can check, which is how "1,004" survived
  // seven tasks without a derivation.
  for (const key of ["curve", "condition", "reliableCurve", "reliableCondition", "ofatCondition", "nearestNeighbourDistance"]) {
    assert.ok(typeof frozen.definitions[key] === "string" && frozen.definitions[key].length > 20, `definitions.${key} is missing or too thin`);
  }
});

test("the totals the rest of the B line quotes are internally consistent", () => {
  const { totals, rounds, crossRound, design } = frozen;
  const roundCurves = rounds.reduce((sum, entry) => sum + entry.curves, 0);
  const roundReliable = rounds.reduce((sum, entry) => sum + entry.reliableCurves, 0);
  assert.equal(roundCurves, totals.curves, "per-round curves must add up to the total");
  assert.equal(roundReliable, totals.reliableCurves, "per-round reliable curves must add up to the total");
  assert.equal(totals.reliableConditions + totals.conditionsWithNoReliableCurve, totals.conditions);
  // Per-round condition counts must NOT add up to the total: a condition may
  // appear in several rounds. Summing that column is the mistake this file exists
  // to prevent, so the file records the fact rather than leaving it implicit.
  const roundConditions = rounds.reduce((sum, entry) => sum + entry.conditions, 0);
  assert.ok(roundConditions > totals.conditions, "per-round condition counts must exceed the de-duplicated total");
  assert.equal(design.ofat.count + design.mixture.count, totals.conditions);
  assert.equal(crossRound.conditions.length, crossRound.conditionsInTwoOrMoreRounds);
  for (const entry of crossRound.conditions) {
    assert.ok(entry.rounds.length >= 2, `${entry.condition} is listed as cross-round but has ${entry.rounds.length} round(s)`);
  }
});

test("the bridge counts match the pairwise overlap table", () => {
  const derived = {};
  for (const entry of frozen.crossRound.conditions) {
    for (let i = 0; i < entry.rounds.length; i += 1) {
      for (let j = i + 1; j < entry.rounds.length; j += 1) {
        const key = `${entry.rounds[i]}-${entry.rounds[j]}`;
        derived[key] = (derived[key] ?? 0) + 1;
      }
    }
  }
  assert.deepEqual(derived, frozen.crossRound.pairwiseOverlap);
});

test("every duplicate composition is a real duplicate, not a rounding artefact", () => {
  // The zero-distance count in nearestNeighbour must equal the number of
  // conditions sitting in a duplicate group. These two numbers disagreed by
  // exactly ten until the log floor was moved below the smallest observed
  // concentration, so they are asserted against each other on purpose.
  const inGroups = frozen.duplicateCompositions.pairs.flat();
  assert.equal(new Set(inGroups).size, inGroups.length, "a condition appears in two duplicate groups");
  assert.equal(frozen.nearestNeighbour.exactDuplicates, inGroups.length);
  for (const pair of frozen.duplicateCompositions.pairs) {
    assert.ok(pair.length >= 2);
  }
});

test("recomputing from the workbooks reproduces the frozen file exactly", { skip }, async () => {
  const recomputed = await computeStructure();
  assert.deepEqual(recomputed, frozen);
});
