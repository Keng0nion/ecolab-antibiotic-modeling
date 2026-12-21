/**
 * `info` is the discovery document other tools read, and every field it
 * reports is optional in the registry. The existing CLI test covers the
 * bundled catalog, where nothing is missing; these cover the shape of the
 * document when a record is absent, because a consumer that reads
 * `info.dataset.id` has to survive `dataset === null` and a missing
 * `artifactIntegrity` block.
 *
 * The command is called directly rather than through the binary: a degenerate
 * catalog cannot be expressed on the command line, and the point here is the
 * document's shape, not the argument parser.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { runInfoCommand } from "../info.js";

const COMMANDS = Object.freeze([{ name: "info", usage: "ecolab info" }]);

function model(overrides = {}) {
  return {
    ref: { version: "1.0.0", parameterSetId: "ps", parameterSetVersion: "1.0.0" },
    evidenceLevel: "modelled",
    conditionMatch: "transferred_calibration",
    capabilityLevel: "exploratory",
    warnings: [],
    parameters: { drugs: { tetracycline: { zMicMgPerL: 1.5 } } },
    ...overrides,
  };
}

test("a catalog with no dataset registry reports dataset: null rather than omitting the field", async () => {
  const info = await runInfoCommand({
    catalog: { resolvedModel: model(), drugRegistry: { records: [] } },
    commands: COMMANDS,
  });
  assert.equal(info.kind, "ecolab.cli.info");
  assert.equal(Object.hasOwn(info, "dataset"), true, "the key must exist even when the value is null");
  assert.equal(info.dataset, null);
  assert.equal(info.runtime.networkUsed, false);
});

test("a registry with no bundled record also reports dataset: null", async () => {
  const info = await runInfoCommand({
    catalog: {
      resolvedModel: model(),
      drugRegistry: { records: [] },
      datasetRegistry: { records: [{ id: "local", version: "1.0.0", bundled: false }] },
    },
    commands: COMMANDS,
  });
  assert.equal(info.dataset, null);
});

test("a drug with no registry record keeps its parameters and reports null metadata", async () => {
  const info = await runInfoCommand({
    catalog: {
      resolvedModel: model({ warnings: [{ code: "CONDITION_TRANSFERRED" }] }),
      drugRegistry: { records: [] },
    },
    commands: COMMANDS,
  });
  assert.deepEqual(info.scientificCore.warnings, ["CONDITION_TRANSFERRED"]);
  assert.equal(info.drugs.length, 1);
  const [drug] = info.drugs;
  assert.equal(drug.id, "tetracycline");
  assert.equal(drug.zMicMgPerL, 1.5);
  assert.equal(drug.name, null);
  assert.equal(drug.short, null);
  assert.equal(drug.kind, null);
});

test("a bundled record without integrity or licence metadata reports nulls, not zeros or empty strings", async () => {
  const info = await runInfoCommand({
    catalog: {
      resolvedModel: model(),
      drugRegistry: { records: [] },
      datasetRegistry: {
        records: [{ id: "bundled", version: "2.0.0", status: "locked", bundled: true }],
      },
    },
    commands: COMMANDS,
  });
  assert.deepEqual(info.dataset, {
    id: "bundled",
    version: "2.0.0",
    status: "locked",
    normalizedDataSha256: null,
    observationCount: null,
    trainingObservationCount: null,
    validationObservationCount: null,
    independentUnitCount: null,
    license: null,
  });
});

test("a complete bundled record is reported field for field", async () => {
  const info = await runInfoCommand({
    catalog: {
      resolvedModel: model(),
      drugRegistry: { records: [{ id: "tetracycline", name: "Tetracycline", short: "TET", kind: "bacteriostatic" }] },
      datasetRegistry: {
        records: [{
          id: "bundled",
          version: "1.0.0",
          status: "locked",
          bundled: true,
          artifactIntegrity: {
            normalizedDataSha256: "a".repeat(64),
            observationCount: 576,
            trainingObservationCount: 384,
            validationObservationCount: 192,
            independentUnitCount: 12,
          },
          redistributionLicense: { spdx: "CC-BY-4.0" },
        }],
      },
    },
    commands: COMMANDS,
  });
  assert.equal(info.dataset.observationCount, 576);
  assert.equal(info.dataset.trainingObservationCount + info.dataset.validationObservationCount, 576);
  assert.equal(info.dataset.license, "CC-BY-4.0");
  assert.equal(info.drugs[0].name, "Tetracycline");
  assert.equal(info.drugs[0].kind, "bacteriostatic");
});
