import test from "node:test";
import assert from "node:assert/strict";
import { loadResolvedModel } from "../../tests/helpers/fixtures.js";
import {
  DEFAULT_CATALOG_TIMEOUT_MS,
  loadScientificCatalog,
} from "../catalog-loader.browser.js";
import { COURSE_STEPS, coursePreset, courseStep } from "../course.js";
import { createI18n } from "../i18n.js";

function responseFor(text, { status = 200, headers = {} } = {}) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers(headers),
    async text() {
      return text;
    },
  };
}

test("catalog loader rejects HTTP errors, oversized resources, and invalid JSON", async () => {
  await assert.rejects(
    loadScientificCatalog(async () => responseFor("{}", { status: 500 })),
    /CATALOG_HTTP_ERROR:modelRegistry:500/,
  );
  await assert.rejects(
    loadScientificCatalog(async () => responseFor("{}", { headers: { "content-length": "2000001" } })),
    /CATALOG_RESOURCE_TOO_LARGE:modelRegistry/,
  );
  await assert.rejects(
    loadScientificCatalog(async () => responseFor("x".repeat(2_000_001))),
    /CATALOG_RESOURCE_TOO_LARGE:modelRegistry/,
  );
  await assert.rejects(
    loadScientificCatalog(async () => responseFor("not json")),
    /CATALOG_INVALID_JSON:modelRegistry/,
  );
  await assert.rejects(
    loadScientificCatalog(async () => responseFor('{"schemaVersion":"2.0.0","records":[]}')),
    /CATALOG_INVALID_ENVELOPE:modelRegistry/,
  );
  await assert.rejects(
    loadScientificCatalog(async () => responseFor('{"schemaVersion":"1.0.0","records":{}}')),
    /CATALOG_INVALID_ENVELOPE:modelRegistry/,
  );
  await assert.rejects(
    loadScientificCatalog(async () => {
      throw new Error("network down");
    }),
    /network down/,
  );
});

test("catalog loader validates timeout options and exposes the default timeout", async () => {
  assert.equal(DEFAULT_CATALOG_TIMEOUT_MS, 10_000);
  for (const timeoutMs of [0, -1, 1.5, "10", null]) {
    await assert.rejects(
      loadScientificCatalog(async () => responseFor("{}"), { timeoutMs }),
      /positive integer/,
    );
  }
});

test("i18n text returns string values directly and falls back for non-string values", () => {
  const i18n = createI18n("zh-CN");
  assert.equal(i18n.text("plain"), "plain");
  assert.equal(i18n.text(""), "");
  assert.equal(i18n.text(123), "");
  assert.equal(i18n.text(true), "");
  assert.equal(i18n.text({ "zh-CN": "中文", en: "English" }), "中文");
  i18n.locale = "en";
  assert.equal(i18n.text({ "zh-CN": "中文" }), "");
  assert.equal(i18n.text(null), "");
  assert.equal(i18n.text(undefined), "");
});

test("course presets cover control, zMIC, high dose, washout, and comparison actions", async () => {
  const resolvedModel = await loadResolvedModel();
  const zMic = resolvedModel.parameters.drugs.ciprofloxacin.zMicMgPerL;

  const control = coursePreset("run-control", resolvedModel);
  assert.equal(control.drugId, "none");
  assert.deepEqual(control.segments, [{ durationMinutes: 240, concentrationMgPerL: 0 }]);
  assert.equal(control.initialPopulationCfuPerMl, 1_000_000);
  assert.equal(control.detectionLimitCfuPerMl, 10);
  assert.equal(control.sampleIntervalMinutes, 5);

  const zmic = coursePreset("run-zmic", resolvedModel);
  assert.equal(zmic.drugId, "ciprofloxacin");
  assert.deepEqual(zmic.segments, [{ durationMinutes: 60, concentrationMgPerL: zMic }]);

  const high = coursePreset("run-high", resolvedModel);
  assert.deepEqual(high.segments, [{ durationMinutes: 60, concentrationMgPerL: 4 * zMic }]);

  const washout = coursePreset("run-washout", resolvedModel);
  assert.deepEqual(washout.segments, [
    { durationMinutes: 60, concentrationMgPerL: 4 * zMic },
    { durationMinutes: 30, concentrationMgPerL: 2 * zMic, operation: "dilute" },
    { durationMinutes: 60, concentrationMgPerL: 0, operation: "washout" },
  ]);

  const compare = coursePreset("compare-drugs", resolvedModel);
  assert.equal(compare.compareAtZMicMultiple, 4);
  assert.deepEqual(compare.segments, [{ durationMinutes: 60, concentrationMgPerL: 4 * zMic }]);

  assert.equal(coursePreset("unknown-action", resolvedModel), null);
  assert.equal(courseStep(-5).id, "limits");
  assert.equal(courseStep(100).id, "reproducibility");
  assert.equal(COURSE_STEPS.length, 7);
});
