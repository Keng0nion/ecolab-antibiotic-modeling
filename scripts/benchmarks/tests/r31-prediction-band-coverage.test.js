import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/benchmarks/prediction-band-coverage.js");

const PRELOAD_SOURCE = `import { createRequire, syncBuiltinESMExports } from "node:module";
const require = createRequire(import.meta.url);
const fsp = require("node:fs/promises");
const originalRead = fsp.readFile;
fsp.readFile = async (path, ...rest) => {
  if (String(path).endsWith("checksums.json")) {
    return JSON.stringify({ normalizedDataSha256: "0".repeat(64), datasetVersion: "1.0.0" });
  }
  return originalRead(path, ...rest);
};
syncBuiltinESMExports();
`;

const LOADER_SOURCE = `export async function load(url, context, nextLoad) {
  if (url.endsWith("/src/analysis/research-upgrade.js")) {
    return {
      format: "module",
      shortCircuit: true,
      source: "export async function runEcolabResearchWorkflow() { return JSON.parse(process.env.R31_WORKFLOW_RESULT); }",
    };
  }
  return nextLoad(url, context);
}
`;

function run(args, extra = [], env = {}) {
  return spawnSync(process.execPath, [...extra, scriptPath, ...args], {
    cwd: rootPath,
    encoding: "utf8",
    timeout: 120_000,
    env: { ...process.env, ...env },
  });
}

const band = (value) => JSON.stringify({ growthComparison: { trajectoryPrediction: value } });

test("r31 prediction-band-coverage: checksum mismatch and missing option values fail before writing", async (t) => {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-r31-pbc-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const preload = join(directory, "preload.mjs");
  await writeFile(preload, PRELOAD_SOURCE);
  const output = join(directory, "out.json");
  const checksum = run(["--replicates", "2", "--calibration-replicates", "2", "--json-out", output], ["--import", preload]);
  assert.equal(checksum.status, 1);
  assert.match(checksum.stderr, /Bundled dataset bytes differ from the recorded checksums; audit the input first\./);
  const missing = run(["--replicates", "2", "--calibration-replicates", "2", "--future-replicates", "--json-out", output]);
  assert.equal(missing.status, 1);
  assert.match(missing.stderr, /--future-replicates requires a value\./);
});

test("r31 prediction-band-coverage: unavailable bands and non-positive residual scales are rejected", async (t) => {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-r31-pbc-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const loader = join(directory, "loader.mjs");
  await writeFile(loader, LOADER_SOURCE);
  const output = join(directory, "out.json");
  const cases = [
    [{ growthComparison: {} }, /The 80% trajectory band is unavailable: missing\./],
    [{ growthComparison: { trajectoryPrediction: { bands: { "0.8": { status: "unavailable" } } } } }, /The 80% trajectory band is unavailable: unavailable\./],
    [{ growthComparison: { trajectoryPrediction: { bands: { "0.8": { status: "available", radius: null, predictions: [] } } } } }, /The 80% trajectory band is unavailable: available\./],
    [JSON.parse(band({
      bands: { "0.8": { status: "available", radius: 0.1, predictions: [{ timeHours: 0, predicted: 0.1 }] } },
      fit: { trainingMetrics: { pooledRmse: 0, perUnit: [] } },
      calibration: { evaluationMetrics: { pooledRmse: 1 } },
    })), /Residual scale estimates must be finite and positive\./],
    [JSON.parse(band({
      bands: { "0.8": { status: "available", radius: 0.1, predictions: [{ timeHours: 0, predicted: 0.1 }] } },
      fit: { trainingMetrics: { pooledRmse: 1, perUnit: [] } },
      calibration: { evaluationMetrics: { pooledRmse: 0 } },
    })), /Residual scale estimates must be finite and positive\./],
    [JSON.parse(band({
      bands: { "0.8": { status: "available", radius: 0.1, predictions: [{ timeHours: 0, predicted: 0.1 }] } },
      fit: { trainingMetrics: { pooledRmse: 1, perUnit: [{ meanResidual: 1 }, { meanResidual: 1 }] } },
      calibration: { evaluationMetrics: { pooledRmse: 1 } },
    })), /Residual scale estimates must be finite and positive\./],
  ];
  for (const [result, pattern] of cases) {
    const runResult = run(
      ["--replicates", "2", "--calibration-replicates", "2", "--future-replicates", "2", "--json-out", output],
      ["--experimental-loader", loader],
      { R31_WORKFLOW_RESULT: JSON.stringify(result) },
    );
    assert.equal(runResult.status, 1, runResult.stderr);
    assert.match(runResult.stderr, pattern);
  }
});
