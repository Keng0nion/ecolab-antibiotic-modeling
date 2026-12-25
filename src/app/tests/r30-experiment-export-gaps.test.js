import test from "node:test";
import assert from "node:assert/strict";
import { loadResolvedModel } from "../../tests/helpers/fixtures.js";
import {
  PROJECT_SCHEMA_VERSION,
  advanceProject,
  createProject,
  effectiveConcentration,
  hydrateProject,
  renameProject,
  resetProject,
  selectDrug,
  setInitialConditions,
  setPendingDose,
  validateProject,
} from "../experiment.js";
import {
  downloadBlob,
  downloadText,
  projectToJson,
  trajectoryToCsv,
} from "../export.js";

const resolvedModel = await loadResolvedModel();

function refs() {
  return {
    modelRef: { id: resolvedModel.ref.id, version: resolvedModel.ref.version },
    parameterSetRef: {
      id: resolvedModel.ref.parameterSetId,
      version: resolvedModel.ref.parameterSetVersion,
    },
    id: "r30-experiment",
  };
}

function project() {
  return selectDrug(createProject(refs()), "ciprofloxacin", [
    "none",
    ...Object.keys(resolvedModel.parameters.drugs),
  ]);
}

test("validateProject rejects non-objects, unsupported schemas, and malformed history", () => {
  for (const value of [null, [], "project", 5]) {
    assert.throws(() => validateProject(value), { code: "INVALID_PROJECT", path: "project" });
  }
  assert.throws(
    () => validateProject({ ...project(), schemaVersion: "2.0.0" }),
    { code: "UNSUPPORTED_PROJECT_SCHEMA", path: "project.schemaVersion" },
  );
  assert.throws(
    () => validateProject({ ...project(), segments: null }),
    { code: "INVALID_PROJECT_HISTORY" },
  );
  assert.throws(
    () => validateProject({ ...project(), actions: {} }),
    { code: "INVALID_PROJECT_HISTORY" },
  );
  assert.throws(
    () => validateProject({ ...project(), segments: "segments" }),
    { code: "INVALID_PROJECT_HISTORY" },
  );
  const valid = project();
  assert.equal(validateProject(valid), valid);
});

test("finite project numbers reject non-numbers, non-finite values, and boundary violations", () => {
  for (const value of ["100", Number.NaN, Number.POSITIVE_INFINITY, 0, -1]) {
    assert.throws(
      () => validateProject({ ...project(), initialPopulationCfuPerMl: value }),
      { code: "INVALID_PROJECT_NUMBER", path: "project.initialPopulationCfuPerMl" },
    );
  }
  for (const value of ["10", Number.NaN, 0, -1]) {
    assert.throws(
      () => validateProject({ ...project(), detectionLimitCfuPerMl: value }),
      { code: "INVALID_PROJECT_NUMBER", path: "project.detectionLimitCfuPerMl" },
    );
  }
  for (const value of ["1", Number.NaN, 0, -1]) {
    assert.throws(
      () => validateProject({ ...project(), sampleIntervalMinutes: value }),
      { code: "INVALID_PROJECT_NUMBER", path: "project.sampleIntervalMinutes" },
    );
  }
  for (const value of ["0", Number.NaN, -1]) {
    assert.throws(
      () => validateProject({ ...project(), currentTimeMinutes: value }),
      { code: "INVALID_PROJECT_NUMBER", path: "project.currentTimeMinutes" },
    );
  }
  for (const value of ["0", Number.NaN, -1]) {
    assert.throws(
      () => validateProject({ ...project(), currentConcentrationMgPerL: value }),
      { code: "INVALID_PROJECT_NUMBER", path: "project.currentConcentrationMgPerL" },
    );
  }
  assert.throws(
    () => validateProject({ ...project(), sampleIntervalMinutes: 0.05 }),
    { code: "SAMPLE_INTERVAL_TOO_SMALL", path: "project.sampleIntervalMinutes" },
  );
  assert.equal(validateProject({ ...project(), currentTimeMinutes: 0 }).currentTimeMinutes, 0);
});

test("selectDrug rejects unknown drugs and setPendingDose keeps the control at zero", () => {
  assert.throws(
    () => selectDrug(project(), "penicillin", ["none", "ciprofloxacin"]),
    { code: "UNKNOWN_DRUG", path: "drugId" },
  );
  const control = createProject(refs());
  assert.equal(control.drugId, "none");
  assert.throws(
    () => setPendingDose(control, 0.5),
    { code: "CONTROL_WITH_NONZERO_CONCENTRATION", path: "concentrationMgPerL" },
  );
  const zero = setPendingDose(control, 0);
  assert.equal(zero.pendingAction.kind, "washout");
  assert.equal(effectiveConcentration(zero), 0);
  assert.throws(() => setPendingDose(control, -1), { code: "INVALID_PROJECT_NUMBER" });
  assert.throws(() => setPendingDose(control, "0"), { code: "INVALID_PROJECT_NUMBER" });
});

test("renameProject normalizes names and falls back to the default", () => {
  const base = project();
  const renamed = renameProject(base, "  My run  ");
  assert.equal(renamed.name, "My run");
  assert.equal(base.name, "Ecolab experiment");
  assert.equal(renameProject(base, "x".repeat(100)).name.length, 80);
  assert.equal(renameProject(base, null).name, "Ecolab experiment");
  assert.equal(renameProject(base, undefined).name, "Ecolab experiment");
  assert.equal(renameProject(base, "   ").name, "Ecolab experiment");
  assert.throws(() => renameProject(null, "x"), { code: "INVALID_PROJECT" });
});

test("setInitialConditions updates before time advances and rejects after", () => {
  const base = project();
  const updated = setInitialConditions(base, {
    initialPopulationCfuPerMl: 2_000_000,
    detectionLimitCfuPerMl: 20,
  });
  assert.equal(updated.initialPopulationCfuPerMl, 2_000_000);
  assert.equal(updated.detectionLimitCfuPerMl, 20);
  assert.equal(base.initialPopulationCfuPerMl, 1_000_000);

  const advanced = advanceProject(base, 1);
  assert.throws(
    () => setInitialConditions(advanced, { initialPopulationCfuPerMl: 2_000_000, detectionLimitCfuPerMl: 20 }),
    { code: "EXPERIMENT_ALREADY_STARTED", path: "project.currentTimeMinutes" },
  );
  assert.throws(
    () => setInitialConditions(base, { initialPopulationCfuPerMl: 0, detectionLimitCfuPerMl: 20 }),
    { code: "INVALID_PROJECT_NUMBER", path: "initialPopulationCfuPerMl" },
  );
  assert.throws(
    () => setInitialConditions(base, { initialPopulationCfuPerMl: "1", detectionLimitCfuPerMl: 20 }),
    { code: "INVALID_PROJECT_NUMBER", path: "initialPopulationCfuPerMl" },
  );
  assert.throws(
    () => setInitialConditions(base, { initialPopulationCfuPerMl: 1_000_000, detectionLimitCfuPerMl: 0 }),
    { code: "INVALID_PROJECT_NUMBER", path: "detectionLimitCfuPerMl" },
  );
  assert.throws(
    () => setInitialConditions(base, { initialPopulationCfuPerMl: 1_000_000, detectionLimitCfuPerMl: Number.NaN }),
    { code: "INVALID_PROJECT_NUMBER", path: "detectionLimitCfuPerMl" },
  );
});

test("resetProject clears time and history while preserving identity and settings", () => {
  let value = project();
  value = renameProject(value, "Keep me");
  value = setInitialConditions(value, {
    initialPopulationCfuPerMl: 2_000_000,
    detectionLimitCfuPerMl: 20,
  });
  value = advanceProject(setPendingDose(value, 0.068), 60);
  value = { ...value, revision: 4 };

  const reset = resetProject(value);
  assert.equal(reset.id, value.id);
  assert.equal(reset.revision, 4);
  assert.equal(reset.name, "Keep me");
  assert.equal(reset.drugId, "ciprofloxacin");
  assert.equal(reset.initialPopulationCfuPerMl, 2_000_000);
  assert.equal(reset.detectionLimitCfuPerMl, 20);
  assert.equal(reset.sampleIntervalMinutes, value.sampleIntervalMinutes);
  assert.equal(reset.createdAt, value.createdAt);
  assert.equal(reset.currentTimeMinutes, 0);
  assert.equal(reset.currentConcentrationMgPerL, 0);
  assert.deepEqual(reset.segments, []);
  assert.deepEqual(reset.actions, []);
  assert.equal(reset.pendingAction, null);
  assert.deepEqual(reset.modelRef, value.modelRef);
  assert.deepEqual(reset.parameterSetRef, value.parameterSetRef);
  assert.equal(reset.schemaVersion, PROJECT_SCHEMA_VERSION);
  assert.throws(() => resetProject(null), { code: "INVALID_PROJECT" });
});

test("hydrateProject returns a deep clone and validates its input", () => {
  const base = project();
  const hydrated = hydrateProject(base);
  assert.deepEqual(hydrated, base);
  assert.notEqual(hydrated, base);
  hydrated.segments.push({ startMinutes: 0, endMinutes: 1, concentrationMgPerL: 0 });
  assert.equal(base.segments.length, 0);
  assert.throws(() => hydrateProject(null), { code: "INVALID_PROJECT" });
});

test("trajectoryToCsv handles control rows, null and undefined cells, and quoted cells", () => {
  const model = {
    ref: {
      id: "model-id",
      version: "1.0.0",
      parameterSetId: "parameter-set",
      parameterSetVersion: "1.0.0",
    },
    warnings: [{ code: "W1" }, { code: "W2" }],
    parameters: { drugs: { ciprofloxacin: { zMicMgPerL: 0.017 } } },
  };
  const result = {
    protocol: { drugId: "none" },
    trajectory: [
      {
        timeHours: 0,
        drugId: "none",
        concentrationMgPerL: 0,
        netGrowthLog10PerHour: 0.1,
        latentLog10PopulationDensity: 6,
        belowDetectionLimit: false,
        detectionLimitLog10: null,
      },
      {
        timeHours: 1,
        drugId: 'a"b,c',
        concentrationMgPerL: 0,
        netGrowthLog10PerHour: 0.2,
        latentLog10PopulationDensity: 6.1,
        belowDetectionLimit: true,
      },
    ],
  };
  const csv = trajectoryToCsv(result, model);
  const lines = csv.split("\n");
  assert.equal(lines.length, 4);
  assert.match(lines[0], /concentration_x_zMIC/);
  assert.match(lines[1], /,none,0,0,0\.1,6,1000000,false,,model-id,1\.0\.0,parameter-set,1\.0\.0,W1\|W2$/);
  assert.match(lines[2], /^1,60,"a""b,c",0,0,0\.2,6\.1,/);
  assert.match(lines[2], /,true,,model-id,/);
  assert.equal(lines[3], "");

  const drugResult = {
    protocol: { drugId: "ciprofloxacin" },
    trajectory: [{
      timeHours: 0,
      drugId: "ciprofloxacin",
      concentrationMgPerL: 0.034,
      netGrowthLog10PerHour: 0,
      latentLog10PopulationDensity: 6,
      belowDetectionLimit: false,
      detectionLimitLog10: 1,
    }],
  };
  const drugCsv = trajectoryToCsv(drugResult, model);
  assert.match(drugCsv, /,0\.034,2,0,6,/);
});

test("projectToJson serializes a versioned project export", () => {
  const base = project();
  const json = projectToJson(base);
  const parsed = JSON.parse(json);
  assert.equal(parsed.schemaVersion, "1.0.0");
  assert.equal(parsed.kind, "ecolab.project-export");
  assert.match(parsed.exportedAt, /^\d{4}-\d{2}-\d{2}T/);
  assert.deepEqual(parsed.project, base);
  assert.match(json, /\n  "schemaVersion"/);
  assert.equal(json.endsWith("}"), true);
});

test("downloadBlob and downloadText create anchors, sanitize filenames, and revoke URLs", async () => {
  const previousDocument = Object.getOwnPropertyDescriptor(globalThis, "document");
  const previousCreate = URL.createObjectURL;
  const previousRevoke = URL.revokeObjectURL;
  const previousSetTimeout = globalThis.setTimeout;
  const created = [];
  const revoked = [];
  const clicked = [];
  const scheduled = [];
  const anchor = {
    href: "",
    download: "",
    click() {
      clicked.push(this.download);
    },
  };
  globalThis.document = {
    createElement(tag) {
      assert.equal(tag, "a");
      return anchor;
    },
  };
  globalThis.setTimeout = (callback, delay) => {
    scheduled.push({ callback, delay });
    return 1;
  };
  URL.createObjectURL = (blob) => {
    created.push(blob);
    return "blob:r30";
  };
  URL.revokeObjectURL = (url) => {
    revoked.push(url);
  };
  try {
    const blob = new Blob(["hello"], { type: "text/plain" });
    downloadBlob(blob, "my file/name?.txt");
    assert.equal(anchor.href, "blob:r30");
    assert.equal(anchor.download, "my-file-name-.txt");
    assert.deepEqual(clicked, ["my-file-name-.txt"]);
    assert.equal(created[0], blob);
    assert.equal(scheduled.length, 1);
    assert.equal(scheduled[0].delay, 0);
    scheduled[0].callback();
    assert.deepEqual(revoked, ["blob:r30"]);

    downloadText("a,b", "data.csv", "text/csv");
    assert.equal(created[1] instanceof Blob, true);
    assert.equal(created[1].type, "text/csv");
    assert.equal(await created[1].text(), "a,b");
    assert.equal(anchor.download, "data.csv");
    assert.deepEqual(clicked, ["my-file-name-.txt", "data.csv"]);
    assert.equal(scheduled.length, 2);
    scheduled[1].callback();
    assert.deepEqual(revoked, ["blob:r30", "blob:r30"]);
  } finally {
    if (previousDocument === undefined) delete globalThis.document;
    else Object.defineProperty(globalThis, "document", previousDocument);
    globalThis.setTimeout = previousSetTimeout;
    URL.createObjectURL = previousCreate;
    URL.revokeObjectURL = previousRevoke;
  }
});
