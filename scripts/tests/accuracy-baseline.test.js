/**
 * Accuracy baseline drift guard (B0).
 *
 * data/derived/accuracy-baseline.json is a hand-frozen record, and a hand-frozen
 * record that nothing checks is a second copy of the truth that quietly rots.
 * Every number in it that also exists in a machine-readable artifact is compared
 * here, so the only way to change a frozen number is to change its source first
 * and then re-freeze deliberately.
 *
 * What is NOT covered: the coverage scenarios that exist only as prose in
 * docs/prediction-band-coverage.md (the result J table and the stratified-transfer
 * rows). Those are pinned by the two entries that do have JSON sources (result C
 * and result K); the prose-only rows are still read by eye, and saying so is
 * cheaper than pretending a regex over a markdown table is a real guard.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../", import.meta.url));
const load = async (path) => JSON.parse(await readFile(`${root}${path}`, "utf8"));

const baseline = await load("data/derived/accuracy-baseline.json");
const kShot = await load("data/derived/accuracy-k-shot.json");
const marginal = await load("data/derived/conformal-marginal-coverage.json");
const timeWeighted = await load("data/derived/time-weighted-band.json");
const registry = await load("data/registry/parameter-sets.json");
const core = await load("data/legacy/model-parameters.v1.json");
const drugs = registry.records[0].parameters.drugs;

const near = (actual, expected, tolerance, message) => {
  assert.ok(
    Math.abs(actual - expected) <= tolerance,
    `${message}: frozen ${actual} vs source ${expected} (tolerance ${tolerance})`,
  );
};

test("the baseline declares itself and its schema", () => {
  assert.equal(baseline.kind, "ecolab.accuracy-baseline");
  assert.equal(baseline.schemaVersion, "1.0.0");
  assert.equal(baseline.frozenAt, "2026-12-10");
  // The five-tag convention is the point of the file; losing it makes the
  // numbers unfalsifiable rather than merely old.
  assert.deepEqual(baseline.readingConvention.requiredTags, ["source", "viewed", "marginality", "batch", "pool"]);
});

test("every growth-precision number carries the four tags that apply to it", () => {
  const numbers = baseline.targets.growthParameterPrecision.numbers;
  assert.ok(Object.keys(numbers).length >= 5);
  for (const [name, entry] of Object.entries(numbers)) {
    if (entry.tags === undefined) continue; // the variance-share block is a ratio of tagged numbers
    for (const key of ["viewed", "marginality", "batch", "pool"]) {
      assert.ok(entry.tags[key], `${name} is missing the ${key} tag`);
    }
    assert.ok(["DEVELOPMENT_ALREADY_VIEWED", "UNTOUCHED"].includes(entry.tags.viewed), `${name} has an unknown viewed value`);
    assert.ok(["marginal", "conditional"].includes(entry.tags.marginality), `${name} has an unknown marginality value`);
    assert.ok(["same-batch", "cross-batch"].includes(entry.tags.batch), `${name} has an unknown batch value`);
    assert.ok(["in-pool", "out-of-sample"].includes(entry.tags.pool), `${name} has an unknown pool value`);
  }
});

test("the frozen few-curve RMSE numbers are exactly the k-shot output", () => {
  const frozen = baseline.targets.fewCurvePrediction.macroRmseMean;
  for (const [key, index] of [["k1", 0], ["k2", 1], ["k4", 2]]) {
    const summary = kShot.results[index].summary;
    assert.equal(kShot.results[index].k, Number(key.slice(1)));
    near(frozen[key].trainingMean, summary.training_mean.macroRmseMean, 5e-7, `${key} training_mean`);
    near(frozen[key].logistic, summary.logistic.macroRmseMean, 5e-7, `${key} logistic`);
    near(frozen[key].gompertz, summary.gompertz.macroRmseMean, 5e-7, `${key} gompertz`);
    // The headline claim is a ratio, so it is checked as a ratio rather than
    // trusted as a rounded percentage.
    const byParametric = 1 - summary.training_mean.macroRmseMean / Math.min(summary.logistic.macroRmseMean, summary.gompertz.macroRmseMean);
    near(frozen[key].meanBeatsBestParametricBy, byParametric, 5e-3, `${key} mean-beats-parametric margin`);
  }
});

test("the frozen robustness numbers are exactly the k-shot robustness arm", () => {
  const frozen = baseline.targets.fewCurvePrediction.robustness;
  for (const [key, index] of [["k1", 0], ["k2", 1], ["k4", 2]]) {
    const summary = kShot.robustness[index].summary;
    near(frozen[key].trainingMean, summary.training_mean.macroRmseMean, 5e-7, `${key} spread training_mean`);
    near(frozen[key].logistic, summary.logistic.macroRmseMean, 5e-7, `${key} spread logistic`);
    near(frozen[key].gompertz, summary.gompertz.macroRmseMean, 5e-7, `${key} spread gompertz`);
  }
});

test("the optimisation-quality flags that carry the argument are frozen correctly", () => {
  // The whole claim rests on "not an unconverged, unassessed or weakly identified
  // fit", so every one of the three flags must be frozen, not just the two that
  // existed first.
  const frozen = baseline.targets.fewCurvePrediction.optimisationQuality;
  for (const [key, index] of [["k1", 0], ["k2", 1], ["k4", 2]]) {
    const logistic = kShot.results[index].summary.logistic;
    near(frozen.logisticConvergedFraction[key], logistic.convergedFraction, 5e-3, `${key} converged`);
    near(frozen.logisticPrecisionAssessedFraction[key], logistic.precisionAssessedFraction, 5e-3, `${key} precisionAssessed`);
    near(frozen.logisticIdentifiedFraction[key], logistic.identifiedFraction, 5e-3, `${key} identified`);
    near(frozen.gompertzIdentifiedFraction[key], kShot.results[index].summary.gompertz.identifiedFraction, 5e-3, `${key} gompertz identified`);
  }
  assert.equal(frozen.identifiedMaxCondition, kShot.protocol.flags.identifiedMaxCondition);
});

test("the frozen condition numbers are the artifact's quantiles", () => {
  const frozen = baseline.targets.fewCurvePrediction.optimisationQuality.conditionNumberQuantiles;
  for (const [key, index] of [["k1", 0], ["k2", 1], ["k4", 2]]) {
    for (const model of ["logistic", "gompertz"]) {
      const source = kShot.results[index].summary[model].conditionNumberQuantiles;
      for (const field of ["min", "median", "max", "count"]) {
        assert.equal(frozen[model][key][field], source[field], `${model} ${key} ${field}`);
      }
    }
  }
});

test("the identified-only comparison is internally consistent and supports the frozen reading", () => {
  const frozen = baseline.targets.fewCurvePrediction.optimisationQuality.identifiedOnlyComparison;
  for (const [key, index] of [["k1", 0], ["k2", 1], ["k4", 2]]) {
    for (const model of ["logistic", "gompertz"]) {
      const source = kShot.results[index].identifiedOnly[model];
      const entry = frozen[key][model];
      assert.equal(entry.conditions, source.conditions, `${key} ${model} condition count`);
      near(entry.parametricMacroRmse, source.parametricMacroRmse, 5e-7, `${key} ${model} parametric RMSE`);
      near(entry.trainingMeanMacroRmse, source.trainingMeanMacroRmse, 5e-7, `${key} ${model} baseline RMSE`);
      // Recompute the margin rather than trusting the frozen percentage: the margin
      // is the claim, and it must follow from the two RMSEs in the same object.
      near(entry.meanBeatsParametricBy, 1 - entry.trainingMeanMacroRmse / entry.parametricMacroRmse, 1e-6, `${key} ${model} margin`);
      assert.ok(entry.meanBeatsParametricBy > 0, `${key} ${model}: the frozen reading says the mean baseline wins`);
      // The documented conclusion is that restricting to identified fits makes the
      // margin larger, not smaller. Pin the direction so a silent reversal fails.
      assert.ok(
        entry.meanBeatsParametricBy >= baseline.targets.fewCurvePrediction.macroRmseMean[key].meanBeatsBestParametricBy,
        `${key} ${model}: identified-only margin is no longer at least the full-sample margin`,
      );
    }
  }
});

test("the frozen drug parameters are the registry, not a retyped copy", () => {
  const frozen = baseline.targets.pdParameterConsistency.drugs;
  assert.deepEqual(Object.keys(frozen).sort(), Object.keys(drugs).sort());
  for (const [name, entry] of Object.entries(frozen)) {
    assert.equal(entry.zMic, drugs[name].zMic.value, `${name}.zMic`);
    assert.equal(entry.zMicSe, drugs[name].zMic.uncertainty.value, `${name}.zMicSe`);
    assert.equal(entry.kappa, drugs[name].hillKappa.value, `${name}.kappa`);
    assert.equal(entry.kappaSe, drugs[name].hillKappa.uncertainty.value, `${name}.kappaSe`);
    assert.equal(entry.psiMin, drugs[name].psiMin.value, `${name}.psiMin`);
    assert.equal(entry.psiMinSe, drugs[name].psiMin.uncertainty.value, `${name}.psiMinSe`);
    assert.equal(entry.paperBrothMic, drugs[name].paperBrothDilutionMic.value, `${name}.paperBrothMic`);
  }
});

test("the frozen divergence list is the divergence that actually exists", () => {
  // Recompute the core/registry diff instead of trusting the recorded list: if a
  // second divergence appears, the baseline is wrong even if the list is old.
  const found = [];
  for (const name of Object.keys(core.drugs)) {
    const pairs = [
      ["zMicMgPerL", drugs[name].zMic.value],
      ["zMicStandardError", drugs[name].zMic.uncertainty.value],
      ["hillKappa", drugs[name].hillKappa.value],
      ["hillStandardError", drugs[name].hillKappa.uncertainty.value],
      ["psiMinLog10PerHour", drugs[name].psiMin.value],
      ["psiMinStandardError", drugs[name].psiMin.uncertainty.value],
    ];
    for (const [coreKey, registryValue] of pairs) {
      if (core.drugs[name][coreKey] !== registryValue) found.push(`${name}.${coreKey}`);
    }
  }
  const recorded = baseline.targets.pdParameterConsistency.divergences
    .filter((entry) => entry.id.includes("."))
    .map((entry) => entry.id);
  assert.deepEqual(recorded.sort(), found.sort());
  assert.deepEqual(found, ["ciprofloxacin.hillStandardError"]);

  const drugCount = baseline.targets.pdParameterConsistency.divergences.find((entry) => entry.id === "drugCount");
  assert.equal(drugCount.teachingCore, Object.keys(core.drugs).length);
  assert.equal(drugCount.registry, Object.keys(drugs).length);
});

test("the B3 pass bar is derived from the frozen baseline, not chosen independently", () => {
  const bar = baseline.preRegisteredThresholds.B3.numericBar;
  const frozenK2 = baseline.targets.fewCurvePrediction.macroRmseMean.k2.trainingMean;
  near(bar.baselineK2, frozenK2, 5e-7, "B3 baselineK2");
  near(bar.maxAllowedRmse, frozenK2 * 0.9, 5e-6, "B3 maxAllowedRmse is the 10% bar");
  // And the 10% is the pre-registered figure, so it cannot be relaxed by editing
  // only the number.
  assert.match(baseline.preRegisteredThresholds.B3.pass, />=10%/u);
});

test("the result C rows match the marginal-coverage artifact", () => {
  const scenarios = baseline.targets.predictionBandCoverage.scenarios;
  const byTarget = (target) => scenarios.find((entry) => entry.exactTarget === target && /result C/u.test(entry.scenario));
  for (const level of [0.8, 0.9, 0.95]) {
    const configuration = marginal.configurations.find((entry) => entry.level === level);
    assert.ok(configuration, `no marginal configuration at level ${level}`);
    near(byTarget(level).coverage, configuration.marginal.coverage, 1e-4, `result C at ${level}`);
  }
});

test("the result K rows match the time-weighted-band artifact", () => {
  const scenarios = baseline.targets.predictionBandCoverage.scenarios;
  const round02 = scenarios.find((entry) => /round02_panel/u.test(entry.scenario));
  const loro = scenarios.find((entry) => /leave_one_round_out/u.test(entry.scenario));
  near(round02.coverage, timeWeighted.results.find((entry) => entry.name === "round02_panel").coverage, 1e-4, "round02_panel");
  near(loro.coverage, timeWeighted.results.find((entry) => entry.name === "leave_one_round_out").coverage, 1e-4, "leave_one_round_out");
});

test("every coverage scenario is tagged and states its exact target", () => {
  for (const entry of baseline.targets.predictionBandCoverage.scenarios) {
    assert.ok(entry.scenario.length > 0);
    assert.ok(entry.coverage >= 0 && entry.coverage <= 1, `${entry.scenario} coverage is not a probability`);
    assert.ok(entry.exactTarget === null || (entry.exactTarget > 0 && entry.exactTarget <= 1), `${entry.scenario} exactTarget is not a probability`);
    for (const key of ["batch", "pool", "marginality"]) {
      assert.ok(entry.tags[key], `${entry.scenario} is missing the ${key} tag`);
    }
    assert.ok(["same-batch", "cross-batch"].includes(entry.tags.batch), `${entry.scenario} batch tag`);
    assert.ok(["in-pool", "out-of-sample"].includes(entry.tags.pool), `${entry.scenario} pool tag`);
    assert.ok(["marginal", "conditional"].includes(entry.tags.marginality), `${entry.scenario} marginality tag`);
  }
});

test("the corrected number is recorded as a correction, not silently replaced", () => {
  // 0.9475 is real, but it is likelihood-ratio interval coverage from
  // docs/changelog.md, not prediction-band coverage. It must stay in the file as
  // a labelled trap: the mistake it represents is the one the tag convention
  // exists to catch.
  const block = baseline.targets.predictionBandCoverage;
  assert.equal(block.notToBeConfusedWith.value, 0.9475);
  assert.match(block.notToBeConfusedWith.whatItIs, /likelihood-ratio/u);
  assert.match(block.correction, /changelog\.md/u);
  for (const entry of block.scenarios) {
    assert.notEqual(entry.coverage, 0.9475, "the mis-attributed interval coverage leaked back into a band row");
  }
});
