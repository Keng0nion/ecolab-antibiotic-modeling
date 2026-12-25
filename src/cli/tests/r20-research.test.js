/**
 * Fast refusals for `ecolab research`: preset, locale, run id, seed, and
 * timestamp validation all happen before the bundled dataset is read. Passing
 * an empty catalog proves the order, because reaching readBundledDataset would
 * fail with a different error. The L75 ineligibility branch and the L102
 * validation-unit fallback are not exercised: the former needs an ineligible
 * bundled dataset (which would require writing under data/datasets/), and the
 * latter is unreachable while the workflow-eligibility contract requires four
 * validation units.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { researchPresetNames, runResearchCommand } from "../research.js";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const mainUrl = pathToFileURL(resolve(rootPath, "src/cli/main.js")).href;

async function runCliBatch(cases, { cwd = rootPath } = {}) {
  const script = `
    const { runCli } = await import(process.env.ECOLAB_MAIN_URL);
    const cases = JSON.parse(process.env.ECOLAB_CASES);
    const results = [];
    for (const args of cases) {
      let stdout = "";
      let stderr = "";
      const originalOut = process.stdout.write;
      const originalErr = process.stderr.write;
      process.stdout.write = (chunk) => { stdout += chunk; return true; };
      process.stderr.write = (chunk) => { stderr += chunk; return true; };
      let code;
      try { code = await runCli(args); } finally {
        process.stdout.write = originalOut;
        process.stderr.write = originalErr;
      }
      results.push({ args, code, stdout, stderr });
    }
    process.stdout.write(JSON.stringify(results));
  `;
  const { NODE_TEST_CONTEXT: _testContext, ...env } = process.env;
  const child = spawn(process.execPath, ["--input-type=module", "-e", script], {
    cwd,
    env: {
      ...env,
      ECOLAB_MAIN_URL: mainUrl,
      ECOLAB_CASES: JSON.stringify(cases),
      NODE_OPTIONS: "",
    },
  });
  child.stdout.setEncoding("utf8");
  child.stderr.setEncoding("utf8");
  let stdout = "";
  let stderr = "";
  child.stdout.on("data", (chunk) => { stdout += chunk; });
  child.stderr.on("data", (chunk) => { stderr += chunk; });
  const code = await new Promise((resolveClose) => child.on("close", resolveClose));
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

test("research rejects invalid preset, locale, runId, and seed before reading the dataset", async () => {
  await assert.rejects(
    () => runResearchCommand({ preset: "SMALL", catalog: {} }),
    (error) => {
      assert.equal(error.code, "CLI_UNKNOWN_RESEARCH_PRESET");
      assert.equal(error.actual, "SMALL");
      assert.match(error.message, /small or standard or precision/u);
      return true;
    },
  );
  await assert.rejects(
    () => runResearchCommand({ preset: 123, catalog: {} }),
    (error) => {
      assert.equal(error.code, "CLI_UNKNOWN_RESEARCH_PRESET");
      assert.equal(error.actual, 123);
      assert.match(error.message, /Unknown research preset: 123/u);
      return true;
    },
  );
  await assert.rejects(
    () => runResearchCommand({ locale: "zh-cn", catalog: {} }),
    (error) => {
      assert.equal(error.code, "CLI_UNKNOWN_LOCALE");
      assert.equal(error.actual, "zh-cn");
      assert.match(error.message, /"en" or "zh-CN"/u);
      return true;
    },
  );
  await assert.rejects(
    () => runResearchCommand({ locale: null, catalog: {} }),
    (error) => {
      assert.equal(error.code, "CLI_UNKNOWN_LOCALE");
      assert.equal(error.actual, null);
      return true;
    },
  );
  for (const runId of [123, "", "   "]) {
    await assert.rejects(
      () => runResearchCommand({ runId, catalog: {} }),
      (error) => {
        assert.equal(error.code, "CLI_INVALID_RUN_ID");
        assert.equal(error.actual, runId);
        return true;
      },
    );
  }
  for (const seed of [-1, 1.5, "abc", " ", "", 4294967296]) {
    await assert.rejects(
      () => runResearchCommand({ seed, catalog: {} }),
      (error) => {
        assert.equal(error.code, "CLI_INVALID_SEED");
        assert.equal(error.actual, seed);
        return true;
      },
    );
  }
});

test("researchPresetNames lists the three documented presets", () => {
  assert.deepEqual(researchPresetNames(), ["small", "standard", "precision"]);
});

test("research CLI rejects bad seed, timestamp, preset case, and locale before the workflow", async () => {
  const results = await runCliBatch([
    ["research", "--seed", "-1"],
    ["research", "--seed", "1.5"],
    ["research", "--seed", "abc"],
    ["research", "--created-at", "not-a-date"],
    ["research", "--preset", "small", "--created-at", "2026-13-45T00:00:00Z"],
    ["research", "--preset", "SMALL"],
    ["research", "--locale", "zh-cn"],
    ["research", "--run-id", ""],
  ]);
  const expectations = [
    ["CLI_INVALID_SEED", "-1"],
    ["CLI_INVALID_SEED", "1.5"],
    ["CLI_INVALID_SEED", "abc"],
    ["CLI_INVALID_TIMESTAMP", "not-a-date"],
    ["CLI_INVALID_TIMESTAMP", "2026-13-45T00:00:00Z"],
    ["CLI_UNKNOWN_RESEARCH_PRESET", "SMALL"],
    ["CLI_UNKNOWN_LOCALE", "zh-cn"],
    ["CLI_EMPTY_OPTION_VALUE", "--run-id"],
  ];
  results.forEach((result, index) => {
    const [code, actual] = expectations[index];
    const error = errorOf(result);
    assert.equal(error.code, code, JSON.stringify(result.args));
    assert.equal(error.actual, actual, JSON.stringify(result.args));
  });
});
