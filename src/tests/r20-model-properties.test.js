// R20 model property tests: fixed-seed (0x5EED2026) invariants across units,
// Regoes response, logistic integration, protocol normalization, simulation,
// overflow flags and JSON helpers.
import test from "node:test";
import assert from "node:assert/strict";
import {
  concentrationToMgPerL,
  log10PopulationToLinear,
  populationToLog10,
  timeToHours,
} from "../model/units.js";
import {
  advancePopulationAnalytically,
  evaluateRegoesNetGrowth,
} from "../model/regoes-logistic-v1.js";
import {
  normalizePiecewiseProtocol,
  normalizeSampleTimes,
  segmentAtTime,
} from "../model/protocol.js";
import { simulatePiecewise } from "../model/simulate-piecewise.js";
import { cloneJson, deepFreeze } from "../model/validate.js";
import { loadResolvedModel } from "./helpers/fixtures.js";

const resolvedModel = await loadResolvedModel();
const parameters = resolvedModel.parameters;

const SEED = 0x5eed2026;
const q = (value, unit) => ({ value, unit });
const seg = (
  start,
  end,
  concentration = 0,
  su = "h",
  eu = "h",
  cu = "mg/L",
) => ({
  start: q(start, su),
  end: q(end, eu),
  concentration: q(concentration, cu),
});
const protocol = (segments, drugId = "ciprofloxacin") => ({
  kind: "piecewise_constant",
  drugId,
  segments,
});

function mulberry32(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function close(actual, expected, tolerance = 1e-12, message = "") {
  assert.ok(
    Math.abs(actual - expected) <= tolerance,
    `${message} ${actual} !~ ${expected} (±${tolerance})`,
  );
}

function relClose(actual, expected, tolerance = 1e-12, message = "") {
  assert.ok(
    Math.abs(actual - expected) <= tolerance * Math.max(1, Math.abs(expected)),
    `${message} ${actual} !~ ${expected} (±${tolerance} rel)`,
  );
}

test("properties: unit conversion round-trips", () => {
  const rand = mulberry32(SEED);
  const concentrationUnits = ["mg/L", "ug/mL", "µg/mL", "μg/mL"];
  for (let i = 0; i < 100; i += 1) {
    const minutes = rand() * 1000;
    relClose(
      timeToHours(q(minutes, "min")) * 60,
      minutes,
      1e-12,
      `iter ${i} minutes=${minutes}`,
    );
    const x = 10 ** (-300 + rand() * 600);
    const unit = concentrationUnits[Math.floor(rand() * concentrationUnits.length)];
    assert.equal(
      concentrationToMgPerL(q(x, unit)),
      x,
      `iter ${i} x=${x} unit=${unit}`,
    );
    const linear = log10PopulationToLinear(populationToLog10(q(x, "CFU/mL")));
    assert.equal(linear.underflowed, false, `iter ${i} x=${x}`);
    assert.equal(linear.overflowed, false, `iter ${i} x=${x}`);
    relClose(linear.value, x, 1e-12, `iter ${i} x=${x}`);
    const y = -300 + rand() * 600;
    close(
      populationToLog10(q(10 ** y, "CFU/mL")),
      y,
      1e-12,
      `iter ${i} y=${y}`,
    );
  }
});

test("properties: Regoes monotonicity, bounds and sign around zMIC", () => {
  const rand = mulberry32(SEED);
  const synthetic = {
    psiMaxLog10PerHour: 0.7,
    carryingCapacityLog10CfuPerMl: 9,
    drugs: {
      syn: { zMicMgPerL: 2.5, hillKappa: 1.7, psiMinLog10PerHour: -3.2 },
    },
  };
  const parameterSets = [
    { params: parameters, drugIds: Object.keys(parameters.drugs) },
    { params: synthetic, drugIds: ["syn"] },
  ];
  for (const { params, drugIds } of parameterSets) {
    for (const drugId of drugIds) {
      const drug = params.drugs[drugId];
      const exponents = Array.from(
        { length: 100 },
        () => -12 + rand() * 24,
      ).sort((a, b) => a - b);
      let previous = Infinity;
      for (const exponent of exponents) {
        const concentration = drug.zMicMgPerL * 10 ** exponent;
        const result = evaluateRegoesNetGrowth(params, drugId, concentration);
        assert.ok(Number.isFinite(result), `${drugId} exp=${exponent}`);
        assert.ok(
          result <= params.psiMaxLog10PerHour + 1e-12,
          `${drugId} upper bound exp=${exponent} result=${result}`,
        );
        assert.ok(
          result >= drug.psiMinLog10PerHour - 1e-12,
          `${drugId} lower bound exp=${exponent} result=${result}`,
        );
        assert.ok(
          result <= previous + 1e-12,
          `${drugId} monotonicity exp=${exponent} result=${result} previous=${previous}`,
        );
        previous = result;
        if (concentration < drug.zMicMgPerL * (1 - 1e-9)) {
          assert.ok(
            result >= 0,
            `${drugId} below zMIC exp=${exponent} result=${result}`,
          );
        } else if (concentration > drug.zMicMgPerL * (1 + 1e-9)) {
          assert.ok(
            result <= 0,
            `${drugId} above zMIC exp=${exponent} result=${result}`,
          );
        }
      }
      assert.equal(evaluateRegoesNetGrowth(params, drugId, drug.zMicMgPerL), 0);
    }
  }
});

test("properties: logistic integration composition invariance and bounds", () => {
  const rand = mulberry32(SEED);
  const K = 9;
  for (let i = 0; i < 100; i += 1) {
    const x = -20 + rand() * 29;
    const g = 0.01 + rand() * 1.99;
    const t1 = 0.01 + rand() * 9.99;
    const t2 = 0.01 + rand() * 9.99;
    const whole = advancePopulationAnalytically(x, g, t1 + t2, K);
    const split = advancePopulationAnalytically(
      advancePopulationAnalytically(x, g, t1, K),
      g,
      t2,
      K,
    );
    relClose(split, whole, 1e-10, `iter ${i} x=${x} g=${g} t1=${t1} t2=${t2}`);
    assert.ok(whole <= K + 1e-12, `iter ${i} upper bound`);
    assert.ok(whole >= x - 1e-12, `iter ${i} lower bound`);

    const earlier = advancePopulationAnalytically(x, g, t1, K);
    const later = advancePopulationAnalytically(x, g, t1 + t2, K);
    assert.ok(later >= earlier - 1e-12, `iter ${i} time monotonicity`);
    const faster = advancePopulationAnalytically(x, g * 2, t1, K);
    assert.ok(faster >= earlier - 1e-12, `iter ${i} growth monotonicity`);

    const negativeG = -(0.01 + rand() * 1.99);
    const negative = advancePopulationAnalytically(x, negativeG, t1, K);
    assert.ok(negative <= x + 1e-12, `iter ${i} negative bound`);
    relClose(
      negative,
      x + negativeG * t1,
      1e-12,
      `iter ${i} negative x=${x} g=${negativeG} t=${t1}`,
    );
  }
  assert.equal(advancePopulationAnalytically(K, 0.43, 10, K), K);
  assert.equal(advancePopulationAnalytically(6, 0.43, 0, K), 6);
});

test("properties: protocol normalization unit invariance and contiguity snapping", () => {
  const rand = mulberry32(SEED);
  for (let i = 0; i < 50; i += 1) {
    const count = 1 + Math.floor(rand() * 5);
    const minutes = Array.from(
      { length: count },
      () => 1 + Math.floor(rand() * 600),
    );
    const concentrations = Array.from({ length: count }, () => rand() * 10);
    let cursorMinutes = 0;
    const hSegments = [];
    const minSegments = [];
    for (let j = 0; j < count; j += 1) {
      const startMinutes = cursorMinutes;
      const endMinutes = cursorMinutes + minutes[j];
      hSegments.push(
        seg(startMinutes * (1 / 60), endMinutes * (1 / 60), concentrations[j]),
      );
      minSegments.push(
        seg(startMinutes, endMinutes, concentrations[j], "min", "min", "ug/mL"),
      );
      cursorMinutes = endMinutes;
    }
    const hProtocol = normalizePiecewiseProtocol(protocol(hSegments));
    const minProtocol = normalizePiecewiseProtocol(protocol(minSegments));
    assert.deepEqual(minProtocol, hProtocol, `iter ${i}`);
    assert.ok(Object.isFrozen(hProtocol));
    assert.ok(Object.isFrozen(hProtocol.segments));
    assert.ok(Object.isFrozen(hProtocol.segments[0]));
    assert.equal(hProtocol.segments[0].startHours, 0);
    for (let j = 1; j < hProtocol.segments.length; j += 1) {
      assert.equal(
        hProtocol.segments[j].startHours,
        hProtocol.segments[j - 1].endHours,
        `iter ${i} contiguity`,
      );
    }
    assert.equal(hProtocol.endHours, hProtocol.segments.at(-1).endHours);
    relClose(hProtocol.endHours, cursorMinutes / 60, 1e-12, `iter ${i} end`);
  }
  for (let i = 0; i < 50; i += 1) {
    const duration = 1 + Math.floor(rand() * 600) / 60;
    const gap = (rand() * 2 - 1) * 5e-13;
    const snapped = normalizePiecewiseProtocol(
      protocol([seg(0, duration), seg(duration + gap, duration + 1)]),
    );
    assert.equal(
      snapped.segments[1].startHours,
      snapped.segments[0].endHours,
      `iter ${i} gap=${gap}`,
    );
  }
});

test("properties: sample time normalization invariants and idempotence", () => {
  const rand = mulberry32(SEED);
  for (let i = 0; i < 50; i += 1) {
    const end = 0.01 + rand() * 99.99;
    const count = 1 + Math.floor(rand() * 8);
    const points = new Set();
    if (rand() < 0.5) points.add(0);
    if (rand() < 0.5) points.add(end);
    for (let j = 0; j < count; j += 1) {
      points.add(rand() * end);
    }
    const sorted = [...points].sort((a, b) => a - b);
    const input = sorted.map((t) => q(t, "h"));
    const snapshot = JSON.parse(JSON.stringify(input));
    const normalized = normalizeSampleTimes(input, end);
    assert.deepEqual(input, snapshot, `iter ${i} input mutated`);
    assert.equal(normalized[0], 0, `iter ${i} first`);
    assert.equal(normalized.at(-1), end, `iter ${i} last`);
    assert.ok(normalized.length >= 2, `iter ${i} length`);
    for (let j = 0; j < normalized.length; j += 1) {
      assert.ok(
        normalized[j] >= 0 && normalized[j] <= end,
        `iter ${i} range at ${j}`,
      );
      if (j > 0) {
        assert.ok(
          normalized[j] > normalized[j - 1],
          `iter ${i} strict increase at ${j}`,
        );
      }
    }
    const again = normalizeSampleTimes(
      normalized.map((t) => q(t, "h")),
      end,
    );
    assert.deepEqual(again, normalized, `iter ${i} idempotence`);
  }
});

test("properties: simulatePiecewise trajectory invariants and refinement invariance", () => {
  const rand = mulberry32(SEED);
  const drugIds = ["none", ...Object.keys(parameters.drugs)];
  for (let i = 0; i < 60; i += 1) {
    const drugId = drugIds[Math.floor(rand() * drugIds.length)];
    const segmentCount = 1 + Math.floor(rand() * 4);
    const durationsMinutes = Array.from(
      { length: segmentCount },
      () => 3 + Math.floor(rand() * 298),
    );
    const segments = [];
    let cursorMinutes = 0;
    for (let j = 0; j < segmentCount; j += 1) {
      const startMinutes = cursorMinutes;
      const endMinutes = cursorMinutes + durationsMinutes[j];
      let concentration = 0;
      if (drugId !== "none") {
        const zMic = parameters.drugs[drugId].zMicMgPerL;
        concentration = rand() * 2 * zMic;
      }
      segments.push(
        seg(startMinutes * (1 / 60), endMinutes * (1 / 60), concentration),
      );
      cursorMinutes = endMinutes;
    }
    const endHours = cursorMinutes * (1 / 60);
    const sampleMinutes = new Set([0, cursorMinutes]);
    const extraCount = Math.floor(rand() * 6);
    for (let j = 0; j < extraCount; j += 1) {
      sampleMinutes.add(Math.floor(rand() * (cursorMinutes + 1)));
    }
    const sortedMinutes = [...sampleMinutes].sort((a, b) => a - b);
    const sampleTimes = sortedMinutes.map((m) => q(m * (1 / 60), "h"));
    const initialLog10 = -2 + rand() * 11;
    const useLimit = rand() < 0.5;
    const detectionLimitLog10 = useLimit ? rand() * 9 : null;
    const observation = useLimit
      ? { detectionLimit: q(detectionLimitLog10, "log10(CFU/mL)") }
      : {};
    const req = {
      initialState: { populationDensity: q(initialLog10, "log10(CFU/mL)") },
      protocol: protocol(segments, drugId),
      sampleTimes,
      observation,
    };
    const snapshot = JSON.parse(JSON.stringify(req));
    const result = simulatePiecewise(resolvedModel, req);
    assert.deepEqual(req, snapshot, `iter ${i} request mutated`);
    const { trajectory, protocol: normalized } = result;

    assert.equal(trajectory.length, sortedMinutes.length, `iter ${i} length`);
    assert.equal(trajectory[0].timeHours, 0, `iter ${i} first time`);
    assert.equal(trajectory.at(-1).timeHours, endHours, `iter ${i} last time`);
    assert.equal(
      trajectory[0].latentLog10PopulationDensity,
      initialLog10,
      `iter ${i} initial latent`,
    );
    for (let j = 0; j < trajectory.length; j += 1) {
      const row = trajectory[j];
      assert.equal(
        row.timeHours,
        sortedMinutes[j] * (1 / 60),
        `iter ${i} row ${j} time`,
      );
      if (j > 0) {
        assert.ok(
          row.timeHours > trajectory[j - 1].timeHours,
          `iter ${i} row ${j} strict time`,
        );
      }
      assert.ok(
        Number.isFinite(row.latentLog10PopulationDensity),
        `iter ${i} row ${j} finite latent`,
      );
      assert.ok(
        row.latentLog10PopulationDensity <=
          parameters.carryingCapacityLog10CfuPerMl,
        `iter ${i} row ${j} capacity`,
      );
      assert.equal(row.drugId, drugId, `iter ${i} row ${j} drug`);
      assert.equal(
        row.netGrowthLog10PerHour,
        evaluateRegoesNetGrowth(parameters, drugId, row.concentrationMgPerL),
        `iter ${i} row ${j} growth`,
      );
      assert.equal(
        row.concentrationMgPerL,
        segmentAtTime(normalized, row.timeHours).segment.concentrationMgPerL,
        `iter ${i} row ${j} concentration`,
      );
      assert.equal(
        row.belowDetectionLimit,
        row.detectionLimitLog10 !== null &&
          row.latentLog10PopulationDensity < row.detectionLimitLog10,
        `iter ${i} row ${j} censoring`,
      );
      if (useLimit) {
        assert.equal(
          row.detectionLimitLog10,
          detectionLimitLog10,
          `iter ${i} row ${j} limit`,
        );
      } else {
        assert.equal(row.detectionLimitLog10, null, `iter ${i} row ${j} no limit`);
      }
    }
    assert.deepEqual(JSON.parse(JSON.stringify(result)), result, `iter ${i} json`);

    const coarse = simulatePiecewise(resolvedModel, {
      ...req,
      sampleTimes: [q(0, "h"), q(endHours, "h")],
    });
    close(
      coarse.trajectory.at(-1).latentLog10PopulationDensity,
      trajectory.at(-1).latentLog10PopulationDensity,
      1e-10,
      `iter ${i} refinement`,
    );

    const minSegments = [];
    let cursor = 0;
    for (let j = 0; j < segmentCount; j += 1) {
      minSegments.push(
        seg(
          cursor,
          cursor + durationsMinutes[j],
          segments[j].concentration.value,
          "min",
          "min",
          "ug/mL",
        ),
      );
      cursor += durationsMinutes[j];
    }
    const minResult = simulatePiecewise(resolvedModel, {
      initialState: { populationDensity: q(initialLog10, "log10(CFU/mL)") },
      protocol: protocol(minSegments, drugId),
      sampleTimes: sortedMinutes.map((m) => q(m, "min")),
      observation,
    });
    assert.deepEqual(
      minResult.trajectory,
      trajectory,
      `iter ${i} unit equivalence`,
    );
  }
});

test("properties: log10PopulationToLinear monotonicity and flag consistency", () => {
  const rand = mulberry32(SEED);
  const values = Array.from(
    { length: 200 },
    () => -400 + rand() * 800,
  ).sort((a, b) => a - b);
  let previous = -Infinity;
  for (let i = 0; i < values.length; i += 1) {
    const y = values[i];
    const result = log10PopulationToLinear(y);
    assert.deepEqual(Object.keys(result), [
      "value",
      "unit",
      "underflowed",
      "overflowed",
    ]);
    assert.equal(result.unit, "CFU/mL");
    assert.equal(
      result.value === null,
      result.underflowed || result.overflowed,
      `iter ${i} y=${y}`,
    );
    assert.ok(
      !(result.underflowed && result.overflowed),
      `iter ${i} y=${y} both flags`,
    );
    if (result.value !== null) {
      assert.ok(
        Number.isFinite(result.value) && result.value > 0,
        `iter ${i} y=${y} finite positive`,
      );
    }
    const comparable =
      result.value === null
        ? result.underflowed
          ? 0
          : Infinity
        : result.value;
    assert.ok(comparable >= previous, `iter ${i} y=${y} monotonicity`);
    previous = comparable;
    if (y >= -300 && y <= 300) {
      assert.equal(result.value === null, false, `iter ${i} y=${y} in range`);
      relClose(result.value, 10 ** y, 1e-12, `iter ${i} y=${y}`);
    }
  }
});

test("properties: deepFreeze idempotence and cloneJson JSON round-trip", () => {
  const rand = mulberry32(SEED);
  const keys = ["a", "b", "c", "d"];
  const randomValue = (depth) => {
    const pick = Math.floor(rand() * (depth > 0 ? 6 : 4));
    if (pick === 0) return null;
    if (pick === 1) return rand() < 0.5;
    if (pick === 2) return Math.floor(rand() * 2000 - 1000) / 10;
    if (pick === 3) return `s${Math.floor(rand() * 100)}`;
    if (pick === 4) {
      const length = Math.floor(rand() * 4);
      return Array.from({ length }, () => randomValue(depth - 1));
    }
    const object = {};
    const count = Math.floor(rand() * 4);
    for (let j = 0; j < count; j += 1) {
      object[keys[Math.floor(rand() * keys.length)]] = randomValue(depth - 1);
    }
    return object;
  };
  const assertDeepFrozen = (value) => {
    if (value && typeof value === "object") {
      assert.ok(Object.isFrozen(value));
      for (const child of Object.values(value)) assertDeepFrozen(child);
    }
  };
  for (let i = 0; i < 50; i += 1) {
    const value = randomValue(3);
    const cloned = cloneJson(value);
    assert.deepEqual(cloned, value, `iter ${i}`);
    if (value && typeof value === "object") {
      assert.notEqual(cloned, value, `iter ${i} fresh reference`);
    }
    const frozen = deepFreeze(value);
    assert.equal(frozen, value, `iter ${i} identity`);
    assertDeepFrozen(frozen);
    assert.equal(deepFreeze(frozen), frozen, `iter ${i} idempotence`);
    assert.deepEqual(cloneJson(frozen), value, `iter ${i} frozen round-trip`);
  }
});
