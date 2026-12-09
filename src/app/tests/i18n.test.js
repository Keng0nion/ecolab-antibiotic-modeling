import test from "node:test";
import assert from "node:assert/strict";
import { MESSAGES, createI18n } from "../i18n.js";

test("Chinese and English dictionaries contain identical keys", () => {
  assert.deepEqual(Object.keys(MESSAGES["zh-CN"]).sort(), Object.keys(MESSAGES.en).sort());
});

test("prediction-band disclosure states the exchangeability boundary in both locales", () => {
  const zh = MESSAGES["zh-CN"]["research.growth.predictionLimitation"];
  const en = MESSAGES.en["research.growth.predictionLimitation"];
  assert.match(zh, /同批次/);
  assert.match(zh, /跨轮次\/跨培养基/);
  assert.match(en, /same batch/i);
  assert.match(en, /across rounds and across media/i);
  for (const dictionary of Object.values(MESSAGES)) {
    assert.match(dictionary["research.growth.predictionCalibrationSource"], /校准来源|Calibration source/);
    assert.ok(dictionary["research.growth.predictionCalibrationBatch"]);
    assert.ok(dictionary["research.growth.predictionCalibrationMedium"]);
  }
});

test("translations interpolate values and localized registry text", () => {
  const i18n = createI18n("en");
  assert.equal(i18n.t("course.step", { current: 2, total: 7 }), "Step 2 of 7");
  assert.equal(i18n.text({ en: "English", "zh-CN": "中文" }), "English");
  i18n.locale = "zh-CN";
  assert.equal(i18n.text({ en: "English", "zh-CN": "中文" }), "中文");
});

test("Stage 5 accessibility and Research states are bilingual and use held-out terminology", () => {
  assert.equal(MESSAGES.en["app.skipToMain"], "Skip to main content");
  assert.equal(MESSAGES["zh-CN"]["app.skipToMain"], "跳到主要内容");
  assert.equal(MESSAGES.en["fatal.reload"], "Reload");
  assert.equal(MESSAGES["zh-CN"]["fatal.reload"], "重新加载");
  assert.match(MESSAGES.en["research.analysis.cancelling"], /Cancelling/);
  assert.match(MESSAGES["zh-CN"]["research.analysis.cancelling"], /正在取消/);
  assert.match(MESSAGES.en["research.results.validationUnit"], /Locked held-out unit/);
  assert.match(MESSAGES["zh-CN"]["research.results.validationUnit"], /锁定留出单元/);
  for (const messages of Object.values(MESSAGES)) {
    assert.doesNotMatch(Object.values(messages).join("\n"), /independent validation unit|独立验证单元/i);
  }
});

test("every message is a non-empty string and keeps the same interpolation placeholders", () => {
  const placeholders = (text) => [...text.matchAll(/\{([A-Za-z0-9_]+)\}/g)].map((match) => match[1]).sort();
  for (const key of Object.keys(MESSAGES["zh-CN"])) {
    for (const [locale, dictionary] of Object.entries(MESSAGES)) {
      const value = dictionary[key];
      assert.equal(typeof value, "string", `${locale} ${key} must be a string`);
      assert.ok(value.trim().length > 0, `${locale} ${key} must not be blank`);
    }
    assert.deepEqual(
      placeholders(MESSAGES["zh-CN"][key]),
      placeholders(MESSAGES.en[key]),
      `${key} must declare the same placeholders in zh-CN and en`,
    );
  }
});

test("an unknown locale falls back to English on construction and on assignment", () => {
  const fromConstructor = createI18n("de-DE");
  assert.equal(fromConstructor.locale, "en");
  assert.equal(fromConstructor.t("nav.learn"), MESSAGES.en["nav.learn"]);

  const fromSetter = createI18n("zh-CN");
  fromSetter.locale = "fr";
  assert.equal(fromSetter.locale, "en");

  // A supported locale must still be selectable after a rejected assignment.
  fromSetter.locale = "zh-CN";
  assert.equal(fromSetter.locale, "zh-CN");
});

test("a missing key falls back to English, then to the key itself", () => {
  const i18n = createI18n("zh-CN");
  assert.equal(i18n.t("nav.learn"), MESSAGES["zh-CN"]["nav.learn"]);
  assert.equal(i18n.t("no.such.key"), "no.such.key");

  // Interpolation must not run on a missing key and must not throw.
  assert.equal(i18n.t("no.such.key", { value: 1 }), "no.such.key");
});

test("text() prefers the active locale, then English, then an empty string", () => {
  const i18n = createI18n("zh-CN");
  assert.equal(i18n.text({ "zh-CN": "中文", en: "English" }), "中文");
  i18n.locale = "en";
  assert.equal(i18n.text({ "zh-CN": "中文", en: "English" }), "English");
  assert.equal(i18n.text({ en: "English only" }), "English only");
  assert.equal(i18n.text({ "zh-CN": "仅中文" }), "");
  assert.equal(i18n.text(null), "");
  assert.equal(i18n.text(undefined), "");
});

test("number() formats with the active locale's grouping and decimals", () => {
  const i18n = createI18n("en");
  assert.equal(i18n.number(1234.5, { minimumFractionDigits: 1 }), "1,234.5");
  i18n.locale = "zh-CN";
  assert.equal(i18n.number(1234.5, { minimumFractionDigits: 1 }), "1,234.5");
});
