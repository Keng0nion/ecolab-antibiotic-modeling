/**
 * Pharmacodynamic parameter consistency (B0 item 3).
 *
 * The claim under test is the one docs/research-method-evidence.md makes: the
 * five drug parameters agree item by item with Regoes et al. 2004, Table 1.
 * Until now that claim was checked by eye, which is how a rounding change can
 * survive unnoticed. The expected values below are transcribed from that table
 * and are deliberately literal: if the registry moves, this test fails and the
 * failure names the row.
 *
 * Two things this test found and now pins:
 *
 *   1. The teaching core ships THREE drugs, the registry carries FIVE. They are
 *      different objects and neither can stand in for the other.
 *   2. Ciprofloxacin's kappa standard error is 0.09 in the registry (the
 *      inverse-variance pooled value, 0.0875) and 0.1 in the teaching core (the
 *      single-source Regoes value). The pooling never reached the teaching core.
 *      The core is frozen at 2.0.0 and must not be edited, so the divergence is
 *      asserted explicitly rather than fixed: a second divergence would fail.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../", import.meta.url));
const registry = JSON.parse(await readFile(`${root}data/registry/parameter-sets.json`, "utf8"));
const core = JSON.parse(await readFile(`${root}data/legacy/model-parameters.v1.json`, "utf8"));
const drugs = registry.records[0].parameters.drugs;

// Regoes et al. 2004, Table 1, E. coli O18:K1:H7 CAB1 in LB, first 60 min.
// zMic in mg/L, psiMin in log10-fold/h, kappa dimensionless. The broth-dilution
// MIC column is source context only and is never used as the model zMIC.
const REGOES = {
  ampicillin: { zMic: 3.4, zMicSe: 1.1, kappa: 0.75, kappaSe: 0.19, psiMin: -4, psiMinSe: 0.8, brothMic: 8 },
  tetracycline: { zMic: 0.67, zMicSe: 0.68, kappa: 0.61, kappaSe: 0.27, psiMin: -8.1, psiMinSe: 3.6, brothMic: 1 },
  ciprofloxacin: { zMic: 0.017, zMicSe: 0.005, kappa: 1.1, kappaSe: 0.09, psiMin: -6.5, psiMinSe: 0.3, brothMic: 0.03 },
  streptomycin: { zMic: 18.5, zMicSe: 3.3, kappa: 1.9, kappaSe: 0.5, psiMin: -8.8, psiMinSe: 1, brothMic: 32 },
  rifampicin: { zMic: 12, zMicSe: 1.9, kappa: 2.5, kappaSe: 0.8, psiMin: -4.3, psiMinSe: 0.5, brothMic: 8 },
};

const CLOSE = 1e-12;

test("the registry carries exactly the five drugs the documentation claims", () => {
  assert.deepEqual(Object.keys(drugs).sort(), Object.keys(REGOES).sort());
});

for (const [name, expected] of Object.entries(REGOES)) {
  test(`${name}: zMIC, kappa and psiMin match Regoes 2004 Table 1 with their standard errors`, () => {
    const entry = drugs[name];
    assert.ok(entry, `${name} is missing from the registry`);
    for (const [key, value, se] of [
      ["zMic", expected.zMic, expected.zMicSe],
      ["hillKappa", expected.kappa, expected.kappaSe],
      ["psiMin", expected.psiMin, expected.psiMinSe],
    ]) {
      assert.equal(entry[key].value, value, `${name}.${key} value drifted from Table 1`);
      assert.equal(entry[key].uncertainty.kind === "standard_error" || entry[key].uncertainty.kind === "pooled_standard_error", true);
      assert.equal(entry[key].uncertainty.value, se, `${name}.${key} standard error drifted from Table 1`);
    }
    // The broth-dilution MIC is source context and must never feed the model.
    assert.equal(entry.paperBrothDilutionMic.value, expected.brothMic);
    assert.equal(entry.paperBrothDilutionMic.usedByModel, false);
  });
}

test("every drug is marked as a transferred calibration, not a matched measurement", () => {
  // Regoes fitted CAB1 in LB; the project's target is BW25113 in M9. Losing this
  // flag would turn a transfer into a false claim of condition matching.
  for (const [name, entry] of Object.entries(drugs)) {
    for (const key of ["zMic", "hillKappa", "psiMin"]) {
      assert.equal(entry[key].conditionMatch, "transferred_calibration", `${name}.${key} lost its condition-match flag`);
      assert.equal(entry[key].origin === "transferred" || entry[key].origin === "pooled_estimate", true);
    }
  }
});

test("ciprofloxacin kappa is a documented two-study pooling, not a single source", () => {
  const kappa = drugs.ciprofloxacin.hillKappa;
  assert.equal(kappa.origin, "pooled_estimate");
  assert.equal(kappa.uncertainty.kind, "pooled_standard_error");
  assert.equal(kappa.pooling.pooledValue, 1.1023);
  assert.equal(kappa.pooling.pooledStandardError, 0.0875);
  assert.equal(kappa.pooling.iSquaredPercent, 0);
  assert.equal(kappa.pooling.degreesOfFreedom, 1);
  assert.deepEqual(
    kappa.pooling.inputs.map((input) => [input.sourceId, input.value, input.standardError]),
    [["regoes-2004", 1.1, 0.1], ["foerster-2016", 1.11, 0.181122]],
  );
});

test("the teaching core ships three of the five drugs, and they agree with the registry", () => {
  const shipped = Object.keys(core.drugs).sort();
  assert.deepEqual(shipped, ["ampicillin", "ciprofloxacin", "tetracycline"]);
  // The browser simulation offers three drugs. The two research-only rows are
  // not missing data, they are out of scope for the teaching model.
  assert.equal(shipped.length, 3);
  assert.equal(Object.keys(drugs).length, 5);

  for (const name of shipped) {
    const fromRegistry = drugs[name];
    const fromCore = core.drugs[name];
    assert.equal(fromCore.zMicMgPerL, fromRegistry.zMic.value, `${name} zMIC differs between registry and core`);
    assert.equal(fromCore.zMicStandardError, fromRegistry.zMic.uncertainty.value);
    assert.equal(fromCore.hillKappa, fromRegistry.hillKappa.value, `${name} kappa differs between registry and core`);
    assert.equal(fromCore.psiMinLog10PerHour, fromRegistry.psiMin.value);
    assert.equal(fromCore.psiMinStandardError, fromRegistry.psiMin.uncertainty.value);
  }
});

test("the one known core/registry divergence is ciprofloxacin kappa's standard error", () => {
  // Pinned, not fixed: the teaching core is frozen at 2.0.0. The registry moved
  // to the pooled 0.0875 -> 0.09 when Foerster 2016 was merged in; the core still
  // carries the single-source 0.1. If a second divergence appears, this fails.
  const divergences = [];
  for (const name of Object.keys(core.drugs)) {
    const pairs = [
      ["zMicMgPerL", "zMic", "value"],
      ["zMicStandardError", "zMic", "uncertainty.value"],
      ["hillKappa", "hillKappa", "value"],
      ["hillStandardError", "hillKappa", "uncertainty.value"],
      ["psiMinLog10PerHour", "psiMin", "value"],
      ["psiMinStandardError", "psiMin", "uncertainty.value"],
    ];
    for (const [coreKey, registryKey, registryPath] of pairs) {
      const registryValue = registryPath === "value"
        ? drugs[name][registryKey].value
        : drugs[name][registryKey].uncertainty.value;
      if (core.drugs[name][coreKey] !== registryValue) divergences.push(`${name}.${coreKey}`);
    }
  }
  assert.deepEqual(divergences, ["ciprofloxacin.hillStandardError"]);
  assert.equal(core.drugs.ciprofloxacin.hillStandardError, 0.1);
  assert.equal(drugs.ciprofloxacin.hillKappa.uncertainty.value, 0.09);
});

test("the pooled kappa value is inside the interval implied by its own inputs", () => {
  // A cheap guard against a transcription slip in the pooling block: the pooled
  // estimate must sit between its two inputs, and the pooled standard error must
  // be smaller than both single-source errors.
  const kappa = drugs.ciprofloxacin.hillKappa;
  const values = kappa.pooling.inputs.map((input) => input.value);
  assert.ok(kappa.pooling.pooledValue >= Math.min(...values) && kappa.pooling.pooledValue <= Math.max(...values));
  for (const input of kappa.pooling.inputs) {
    assert.ok(kappa.pooling.pooledStandardError < input.standardError);
  }
});
