/**
 * JSON input can only produce ordinary objects, so the null-prototype side of
 * `isPlainObject` is reachable only through a direct call. The remaining cases
 * pin the CLI's rejection of bad presets, preset run ids, and unreadable plan
 * files, plus relative `--out` resolution and the multi-run artifact loop.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { access, mkdtemp, readFile, realpath, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { loadCatalog } from "../catalog.js";
import { runSimulateCommand, validateSimulationPlan } from "../simulate.js";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const cliPath = resolve(rootPath, "bin/ecolab.js");
const catalog = await loadCatalog();
const { resolvedModel } = catalog;

async function runCliBatch(cases, { cwd = rootPath } = {}) {
  const script = `
    const { runCli } = await import(process.env.ECOLAB_MAIN_URL);
    const cases = JSON.parse(process.env.ECOLAB_CASES);
    const results = [];
    for (const args of cases) {
      let stdout = "";
      let stderr = "";
      const out = process.stdout.write;
      const err = process.stderr.write;
      process.stdout.write = (chunk) => { stdout += chunk; return true; };
      process.stderr.write = (chunk) => { stderr += chunk; return true; };
      let code;
      try { code = await runCli(args); } finally {
        process.stdout.write = out;
        process.stderr.write = err;
      }
      results.push({ args, code, stdout, stderr });
    }
    process.stdout.write(JSON.stringify(results));
  `;
  const child = spawn(process.execPath, ["--input-type=module", "-e", script], {
    cwd,
    env: {
      ...process.env,
      ECOLAB_MAIN_URL: pathToFileURL(resolve(rootPath, "src/cli/main.js")).href,
      ECOLAB_CASES: JSON.stringify(cases),
      NODE_OPTIONS: "",
    },
  });
  let stdout = "";
  let stderr = "";
  child.stdout.on("data", (chunk) => { stdout += chunk; });
  child.stderr.on("data", (chunk) => { stderr += chunk; });
  const code = await new Promise((resolveClose, rejectClose) => {
    child.once("error", rejectClose);
    child.once("close", resolveClose);
  });
  assert.equal(code, 0, stderr);
  return JSON.parse(stdout);
}

function errorOf(result) {
  assert.equal(result.code, 1, `expected exit 1, stdout=${result.stdout.slice(0, 200)}`);
  assert.equal(result.stdout, "");
  const document = JSON.parse(result.stderr);
  assert.equal(document.kind, "ecolab.cli.error");
  assert.equal(document.schemaVersion, "1.0.0");
  return document.error;
}

test("validateSimulationPlan accepts null-prototype plan, step, and concentration objects", () => {
  const plan = Object.assign(Object.create(null), {
    schemaVersion: "1.0.0",
    kind: "ecolab.simulation-plan",
    drugId: "none",
    steps: [Object.assign(Object.create(null), { action: "advance", durationMinutes: 60 })],
  });
  const value = validateSimulationPlan(plan, { resolvedModel });
  assert.equal(value.id, "cli-simulation");
  assert.equal(value.drugId, "none");
  assert.deepEqual(value.steps, [{ action: "advance", durationMinutes: 60 }]);
  assert.equal(Object.isFrozen(value), true);
  assert.equal(Object.isFrozen(value.steps[0]), true);

  const dosePlan = Object.assign(Object.create(null), {
    schemaVersion: "1.0.0",
    kind: "ecolab.simulation-plan",
    drugId: "tetracycline",
    steps: [
      Object.assign(Object.create(null), {
        action: "dose",
        concentration: Object.assign(Object.create(null), { value: 1, unit: "mg/L" }),
      }),
      Object.assign(Object.create(null), { action: "advance", durationMinutes: 60 }),
    ],
  });
  const dose = validateSimulationPlan(dosePlan, { resolvedModel });
  assert.equal(dose.steps[0].concentrationMgPerL, 1);
  assert.equal(Object.isFrozen(dose.steps[0]), true);

  const zmicPlan = Object.assign(Object.create(null), {
    schemaVersion: "1.0.0",
    kind: "ecolab.simulation-plan",
    drugId: "ciprofloxacin",
    steps: [
      Object.assign(Object.create(null), {
        action: "dose",
        concentration: Object.assign(Object.create(null), { value: 2, unit: "x_zMIC" }),
      }),
      Object.assign(Object.create(null), { action: "advance", durationMinutes: 30 }),
    ],
  });
  const zmic = validateSimulationPlan(zmicPlan, { resolvedModel });
  assert.equal(
    zmic.steps[0].concentrationMgPerL,
    2 * resolvedModel.parameters.drugs.ciprofloxacin.zMicMgPerL,
  );
});

test("validateSimulationPlan rejects Date, Map, class instances, and custom prototypes", () => {
  const base = (overrides = {}) => ({
    schemaVersion: "1.0.0",
    kind: "ecolab.simulation-plan",
    drugId: "none",
    steps: [{ action: "advance", durationMinutes: 60 }],
    ...overrides,
  });
  class Plan {}
  for (const value of [new Date(), new Map(), new Plan(), Object.create({})]) {
    assert.throws(() => validateSimulationPlan(value, { resolvedModel }), { code: "INVALID_PLAN" });
  }
  for (const step of [new Map(), new Date()]) {
    assert.throws(
      () => validateSimulationPlan(base({ steps: [step] }), { resolvedModel }),
      { code: "INVALID_PLAN_STEP" },
    );
  }
  for (const concentration of [new Date(), new Map()]) {
    assert.throws(
      () => validateSimulationPlan(base({
        drugId: "tetracycline",
        steps: [
          { action: "dose", concentration },
          { action: "advance", durationMinutes: 1 },
        ],
      }), { resolvedModel }),
      { code: "INVALID_PLAN_CONCENTRATION" },
    );
  }
});

test("simulate CLI rejects unknown presets, preset run ids, and bad plan files", async (t) => {
  const dir = await mkdtemp(resolve(tmpdir(), "r20-simulate-cli-"));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const missingPath = resolve(dir, "absent-plan.json");
  const badJsonPath = resolve(dir, "bad.json");
  const badSchemaPath = resolve(dir, "bad-schema.json");
  await writeFile(badJsonPath, "{not json", "utf8");
  await writeFile(badSchemaPath, "{}", "utf8");
  const results = await runCliBatch([
    ["simulate", "--preset", "bogus"],
    ["simulate", "--preset", "run-control", "--run-id", "x"],
    ["simulate", "--plan", missingPath],
    ["simulate", "--plan", badJsonPath],
    ["simulate", "--plan", badSchemaPath],
  ]);
  const [bogus, runId, missing, badJson, badSchema] = results.map(errorOf);
  assert.equal(bogus.code, "CLI_UNKNOWN_COURSE_PRESET");
  assert.equal(bogus.actual, "bogus");
  for (const action of ["run-control", "run-zmic", "run-high", "run-washout", "compare-drugs"]) {
    assert.ok(bogus.message.includes(action), action);
  }
  assert.equal(runId.code, "CLI_SIMULATE_RUN_ID");
  assert.equal(missing.code, "CLI_INPUT_NOT_FOUND");
  assert.equal(missing.path, missingPath);
  assert.equal(badJson.code, "CLI_INVALID_JSON");
  assert.equal(badJson.path, badJsonPath);
  assert.equal(badSchema.code, "UNSUPPORTED_PLAN_SCHEMA");
});

test("simulate resolves a relative --out against the working directory", async (t) => {
  const cwd = await realpath(await mkdtemp(resolve(tmpdir(), "r20-simulate-out-")));
  t.after(() => rm(cwd, { recursive: true, force: true }));
  const child = spawn(process.execPath, [
    cliPath,
    "simulate",
    "--preset",
    "run-control",
    "--out",
    "out",
    "--created-at",
    "2026-12-10T00:00:00.000Z",
  ], {
    cwd,
    env: { ...process.env, NODE_OPTIONS: "" },
  });
  let stdout = "";
  let stderr = "";
  child.stdout.on("data", (chunk) => { stdout += chunk; });
  child.stderr.on("data", (chunk) => { stderr += chunk; });
  const code = await new Promise((resolveClose, rejectClose) => {
    child.once("error", rejectClose);
    child.once("close", resolveClose);
  });
  assert.equal(code, 0, stderr);
  const document = JSON.parse(stdout);
  assert.equal(document.mode, "preset");
  assert.equal(document.artifacts.length, 2);
  for (const artifact of document.artifacts) {
    assert.ok(artifact.path.startsWith(`${cwd}/out/`), artifact.path);
    await access(artifact.path);
  }
  const manifest = JSON.parse(await readFile(document.artifacts[0].path, "utf8"));
  assert.equal(manifest.kind, "ecolab.simulation-run");
  const csv = await readFile(document.artifacts[1].path, "utf8");
  assert.ok(csv.startsWith("time_h,time_min,drug_id,"));
});

test("compare-drugs writes one manifest and trajectory per registered drug", async (t) => {
  const outDir = await mkdtemp(resolve(tmpdir(), "r20-simulate-compare-"));
  t.after(() => rm(outDir, { recursive: true, force: true }));
  const result = await runSimulateCommand({
    catalog,
    applicationVersion: "6.2.1",
    preset: "compare-drugs",
    outDir,
    createdAt: "2026-12-10T00:00:00.000Z",
  });
  assert.equal(result.artifacts.length, 10);
  const expectedStems = catalog.drugRegistry.records
    .filter(({ id }) => id !== "none")
    .map(({ id }) => `compare-drugs-${id}`);
  assert.deepEqual(
    result.artifacts.filter(({ role }) => role === "run-manifest-json").map(({ path }) => path.split("/").at(-1)),
    expectedStems.map((stem) => `${stem}.run-manifest.json`),
  );
  assert.deepEqual(
    result.artifacts.filter(({ role }) => role === "trajectory-csv").map(({ path }) => path.split("/").at(-1)),
    expectedStems.map((stem) => `${stem}.trajectory.csv`),
  );
  for (const artifact of result.artifacts) {
    await access(artifact.path);
  }
});
