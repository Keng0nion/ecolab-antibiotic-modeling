/**
 * The simulation plan is the CLI's only free-form input, so it is the one place
 * where a typo can silently become a different experiment. Every refusal below
 * exists so that it cannot: unknown keys, a non-final `advance`, a dose unit
 * that needs a drug, and a concentration that resolves to a negative number are
 * all rejected by name instead of being repaired.
 *
 * The plan is also the only route to `x_zMIC`, so the tests pin the exact
 * multiplication against the registered parameter set rather than a rounded
 * value.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import {
  COURSE_PRESET_ACTIONS,
  planFromCoursePreset,
  runSimulateCommand,
  validateSimulationPlan,
} from "../simulate.js";
import { loadCatalog } from "../catalog.js";

const catalog = await loadCatalog();
const { resolvedModel } = catalog;

function plan(overrides = {}) {
  return {
    schemaVersion: "1.0.0",
    kind: "ecolab.simulation-plan",
    id: "plan-1",
    drugId: "none",
    steps: [{ action: "advance", durationMinutes: 60 }],
    ...overrides,
  };
}

function refusal(code, value, options = {}) {
  assert.throws(
    () => validateSimulationPlan(value, { resolvedModel, ...options }),
    { code },
    `expected ${code}`,
  );
}

test("defaults are filled in and the result is frozen", () => {
  const value = validateSimulationPlan(plan(), { resolvedModel });
  assert.equal(value.id, "plan-1");
  assert.equal(value.initialPopulationCfuPerMl, 1_000_000);
  assert.equal(value.detectionLimitCfuPerMl, 10);
  assert.equal(value.sampleIntervalMinutes, 1);
  assert.deepEqual(value.steps, [{ action: "advance", durationMinutes: 60 }]);
  assert.equal(Object.isFrozen(value), true);
  assert.equal(Object.isFrozen(value.steps[0]), true);

  const unnamed = validateSimulationPlan(plan({ id: undefined }), { resolvedModel });
  assert.equal(unnamed.id, "cli-simulation");
});

test("plan structure refusals name the offending key or field", () => {
  refusal("INVALID_PLAN", null);
  refusal("INVALID_PLAN", []);
  refusal("UNKNOWN_PLAN_KEY", plan({ typo: true }));
  refusal("UNSUPPORTED_PLAN_SCHEMA", plan({ schemaVersion: "2.0.0" }));
  refusal("UNSUPPORTED_PLAN_KIND", plan({ kind: "other" }));
  refusal("MISSING_PLAN_DRUG", plan({ drugId: "" }));
  refusal("UNKNOWN_PLAN_DRUG", plan({ drugId: "penicillin" }));
  refusal("INVALID_PLAN_ID", plan({ id: "  " }));
  refusal("INVALID_PLAN_STEPS", plan({ steps: [] }));
  refusal("INVALID_PLAN_STEPS", plan({ steps: "advance" }));
  refusal("INVALID_PLAN_NUMBER", plan({ initialPopulationCfuPerMl: 0 }));
  refusal("INVALID_PLAN_NUMBER", plan({ detectionLimitCfuPerMl: -1 }));
  refusal("INVALID_PLAN_NUMBER", plan({ sampleIntervalMinutes: 0 }));
});

test("a plan must advance time, and must end on the advance", () => {
  refusal("EMPTY_PLAN_EXPERIMENT", plan({ steps: [{ action: "washout" }] }));
  refusal("PENDING_PLAN_ACTION", plan({
    steps: [{ action: "advance", durationMinutes: 60 }, { action: "dose", concentration: { value: 0, unit: "mg/L" } }],
  }));
});

test("step refusals cover every action's own vocabulary", () => {
  refusal("INVALID_PLAN_STEP", plan({ steps: ["advance"] }));
  refusal("UNKNOWN_PLAN_ACTION", plan({ steps: [{ action: "teleport" }] }));
  refusal("UNKNOWN_PLAN_KEY", plan({ steps: [{ action: "washout", fold: 2 }] }));
  refusal("INVALID_PLAN_NUMBER", plan({ steps: [{ action: "dilute", fold: 1 }] }));
  refusal("INVALID_PLAN_NUMBER", plan({ steps: [{ action: "advance", durationMinutes: 0 }] }));
  refusal("INVALID_PLAN_CONCENTRATION", plan({
    steps: [{ action: "dose", concentration: "1 mg/L" }, { action: "advance", durationMinutes: 1 }],
  }));
  refusal("UNKNOWN_PLAN_KEY", plan({
    steps: [{ action: "dose", concentration: { value: 1, unit: "mg/L", note: "x" } }, { action: "advance", durationMinutes: 1 }],
  }));
  refusal("INVALID_PLAN_NUMBER", plan({
    steps: [{ action: "dose", concentration: { value: -1, unit: "mg/L" } }, { action: "advance", durationMinutes: 1 }],
  }));
  refusal("INVALID_PLAN_UNIT", plan({
    steps: [{ action: "dose", concentration: { value: 1, unit: "M" } }, { action: "advance", durationMinutes: 1 }],
  }));
  refusal("PLAN_UNIT_REQUIRES_DRUG", plan({
    drugId: "none",
    steps: [{ action: "dose", concentration: { value: 1, unit: "x_zMIC" } }, { action: "advance", durationMinutes: 1 }],
  }));
});

test("x_zMIC multiplies by the registered zMIC of that drug, exactly", () => {
  const value = validateSimulationPlan(plan({
    drugId: "ciprofloxacin",
    steps: [
      { action: "dose", concentration: { value: 2, unit: "x_zMIC" } },
      { action: "advance", durationMinutes: 30 },
    ],
  }), { resolvedModel });
  const zMic = resolvedModel.parameters.drugs.ciprofloxacin.zMicMgPerL;
  assert.equal(value.steps[0].concentrationMgPerL, 2 * zMic);
  // mg/L is passed through unchanged, so the two units are not interchangeable
  // by accident.
  const direct = validateSimulationPlan(plan({
    drugId: "ciprofloxacin",
    steps: [
      { action: "dose", concentration: { value: 2, unit: "mg/L" } },
      { action: "advance", durationMinutes: 30 },
    ],
  }), { resolvedModel });
  assert.equal(direct.steps[0].concentrationMgPerL, 2);
  assert.notEqual(direct.steps[0].concentrationMgPerL, value.steps[0].concentrationMgPerL);
});

test("course presets translate into plans that always end on an advance", () => {
  for (const action of COURSE_PRESET_ACTIONS.filter((name) => name !== "compare-drugs")) {
    const value = planFromCoursePreset(action, resolvedModel);
    assert.equal(value.kind, "ecolab.simulation-plan", action);
    assert.equal(value.id, `course-${action}`, action);
    assert.equal(value.steps.at(-1).action, "advance", action);
    assert.ok(value.steps.some(({ action: stepAction }) => stepAction === "advance"), action);
    // The translator returns the *normalized* vocabulary, not the input
    // vocabulary: a dose step carries `concentrationMgPerL`, never the
    // `{value, unit}` object it was written as. Pin that, because a caller
    // reading `plans[0].plan` has to know which of the two it is holding.
    for (const step of value.steps) {
      assert.ok(["dose", "dilute", "washout", "advance"].includes(step.action), step.action);
      assert.equal(Object.hasOwn(step, "concentration"), false, "a normalized dose has no unit object");
      if (step.action === "dose") assert.equal(typeof step.concentrationMgPerL, "number");
      if (step.action === "advance") assert.equal(typeof step.durationMinutes, "number");
    }
  }
});

test("preset refusal names the accepted actions, and compare-drugs is not a single plan", () => {
  assert.throws(
    () => planFromCoursePreset("run-everything", resolvedModel),
    (error) => error.code === "CLI_UNKNOWN_COURSE_PRESET"
      && /run-control/u.test(error.message)
      && error.actual === "run-everything",
  );
  assert.throws(
    () => planFromCoursePreset("compare-drugs", resolvedModel),
    { code: "CLI_UNKNOWN_COURSE_PRESET" },
  );
});

test("runSimulateCommand refuses ambiguous input and a run id that would be ignored", async () => {
  await assert.rejects(
    () => runSimulateCommand({ catalog, applicationVersion: "6.2.1" }),
    { code: "CLI_SIMULATE_INPUT" },
  );
  await assert.rejects(
    () => runSimulateCommand({ catalog, applicationVersion: "6.2.1", preset: "run-control", planPath: "x.json" }),
    { code: "CLI_SIMULATE_INPUT" },
  );
  await assert.rejects(
    () => runSimulateCommand({ catalog, applicationVersion: "6.2.1", preset: "run-control", runId: "mine" }),
    { code: "CLI_SIMULATE_RUN_ID" },
  );
});

test("a plan run honours --run-id and writes the artifacts it reports", async (t) => {
  const directory = await mkdtemp(resolve(tmpdir(), "ecolab-simulate-plan-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const planPath = resolve(directory, "plan.json");
  await writeFile(planPath, JSON.stringify(plan({
    drugId: "ciprofloxacin",
    steps: [
      { action: "dose", concentration: { value: 1, unit: "x_zMIC" } },
      { action: "advance", durationMinutes: 120 },
      { action: "washout" },
      { action: "advance", durationMinutes: 60 },
    ],
  })), "utf8");

  const result = await runSimulateCommand({
    catalog,
    applicationVersion: "6.2.1",
    planPath,
    runId: "my-run",
    createdAt: "2026-12-10T00:00:00.000Z",
    outDir: directory,
  });
  assert.equal(result.mode, "plan");
  assert.equal(result.preset, null);
  assert.equal(result.runs.length, 1);
  assert.equal(result.runs[0].runId, "my-run");
  assert.equal(result.runs[0].createdAt, "2026-12-10T00:00:00.000Z");
  assert.equal(result.comparison, null);
  assert.deepEqual(result.artifacts.map(({ role }) => role), ["run-manifest-json", "trajectory-csv"]);
  assert.ok(result.artifacts[0].path.endsWith("my-run.run-manifest.json"));
  // The plan's own drug id survives into the simulated trajectory, which is the
  // only proof that the dose was applied to the requested drug.
  assert.equal(result.runs[0].runManifest.result.trajectory[0].drugId, "ciprofloxacin");
});

test("compare-drugs produces one run per registered antibiotic plus a readout row each", async () => {
  const result = await runSimulateCommand({
    catalog,
    applicationVersion: "6.2.1",
    preset: "compare-drugs",
    createdAt: "2026-12-10T00:00:00.000Z",
  });
  const registered = catalog.drugRegistry.records.filter(({ id }) => id !== "none").map(({ id }) => id);
  assert.deepEqual(result.runs.map(({ runId }) => runId), registered.map((id) => `compare-drugs-${id}`));
  assert.equal(result.comparison.rows.length, registered.length);
  assert.equal(result.comparison.atZMicMultiple, 4);
  for (const row of result.comparison.rows) {
    assert.ok(Number.isFinite(row.netGrowthLog10PerHour), row.drugId);
    assert.ok(Number.isFinite(row.finalPopulationLog10), row.drugId);
  }
  assert.deepEqual(result.artifacts, [], "no --out means no files");
});

test("a preset run keeps its stable derived run id and ignores the clock", async () => {
  const first = await runSimulateCommand({
    catalog,
    applicationVersion: "6.2.1",
    preset: "run-control",
    createdAt: "2026-12-10T00:00:00.000Z",
  });
  const second = await runSimulateCommand({
    catalog,
    applicationVersion: "6.2.1",
    preset: "run-control",
    createdAt: "2026-12-10T00:00:00.000Z",
  });
  assert.equal(first.mode, "preset");
  assert.equal(first.runs[0].runId, "course-run-control");
  assert.deepEqual(first.runs[0].runManifest, second.runs[0].runManifest);
});
