import test from "node:test";
import assert from "node:assert/strict";
import { optionValueFor } from "../lib/cli.js";

test("optionValueFor returns null when the option is absent", () => {
  const optionValue = optionValueFor(["--replicates", "40"]);
  assert.equal(optionValue("--json-out"), null);
});

test("optionValueFor returns the following value", () => {
  const optionValue = optionValueFor(["--replicates", "40", "--json-out", "report.json"]);
  assert.equal(optionValue("--replicates"), "40");
  assert.equal(optionValue("--json-out"), "report.json");
});

test("optionValueFor rejects a missing value", () => {
  const optionValue = optionValueFor(["--replicates"]);
  assert.throws(() => optionValue("--replicates"), /--replicates requires a value\./u);
});

test("optionValueFor rejects a following option as the value", () => {
  const optionValue = optionValueFor(["--replicates", "--json-out", "report.json"]);
  assert.throws(() => optionValue("--replicates"), /--replicates requires a value\./u);
});
