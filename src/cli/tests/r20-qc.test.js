/**
 * Dataset QC paths the existing tests do not walk: CSV auto-sniffing, the
 * explicit CSV format branch, complete CSV metadata, --out for CSV and zh-CN
 * JSON inputs, and a catalog without a dataset registry. The tiny dataset and
 * CSV keep the tests independent of the 4.3MB bundled JSON.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { runQcCommand } from "../qc.js";
import { sha256Text } from "../io.js";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const cliPath = resolve(rootPath, "bin/ecolab.js");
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

async function withTempDir(t, prefix = "r20-qc-") {
  const dir = await mkdtemp(resolve(tmpdir(), prefix));
  t.after(() => rm(dir, { recursive: true, force: true }));
  return dir;
}

const tinyDataset = {
  schemaVersion: "1.0.0",
  kind: "observation-dataset",
  metadata: { datasetId: "tiny-ds", title: "Tiny", license: "CC0-1.0", sourceIds: ["figshare-bw25113-growth-v1"] },
  observations: [
    {
      observationId: "o1",
      seriesId: "s1",
      independentUnitId: "u1",
      role: "training",
      timeHours: 1,
      drugId: "none",
      concentrationMgPerL: 0,
      measurementType: "od600",
      value: 0.1,
      censoring: "none",
      censoringBounds: null,
      replicate: "r1",
      conditions: {},
    },
  ],
};

const tinyCsv = [
  "observationId,seriesId,independentUnitId,role,timeHours,drugId,concentrationMgPerL,measurementType,value,censoring,censoringBounds,replicate,conditions",
  'o1,s1,u1,training,1,none,0,od600,0.1,none,null,r1,"{}"',
].join("\n") + "\n";

test("qc sniffs CSV input and honours an explicit csv format", async (t) => {
  const dir = await withTempDir(t);
  const csvPath = resolve(dir, "tiny.csv");
  await writeFile(csvPath, tinyCsv, "utf8");
  const metadata = { datasetId: "mine", title: "Mine", license: "CC0-1.0" };

  const csv = await runQcCommand({ datasetPath: csvPath, ...metadata, catalog: {} });
  assert.equal(csv.kind, "ecolab.cli.dataset-qc");
  assert.equal(csv.schemaVersion, "1.0.0");
  assert.equal(csv.format, "csv");
  assert.equal(csv.stats.rowCount, 1);
  assert.equal(csv.stats.columnCount, 13);
  assert.equal(csv.stats.bomRemoved, false);
  assert.equal(csv.qualityReport.valid, true);
  assert.equal(csv.workflowEligibility.matchedBundledArtifact, false);
  assert.equal(csv.workflowEligibility.eligible, false);
  assert.match(csv.workflowEligibility.reasons[0], /Only the integrity-verified bundled artifact/u);
  assert.equal(csv.record.sourceKind, "file");
  assert.equal(csv.record.integrityVerified, false);
  assert.equal(csv.record.id, `import:mine:${sha256Text(tinyCsv).slice(0, 16)}`);
  assert.equal(csv.source.path, csvPath);
  assert.equal(csv.source.stdin, false);
  assert.equal(csv.source.sha256, sha256Text(tinyCsv));
  assert.equal(csv.source.bytes, Buffer.byteLength(tinyCsv, "utf8"));

  const explicit = await runQcCommand({ datasetPath: csvPath, format: "csv", ...metadata, catalog: {} });
  assert.equal(explicit.format, "csv");
  assert.equal(explicit.stats.rowCount, 1);

  const [explicitCli, autoCli] = await runCliBatch([
    ["qc", "--dataset", csvPath, "--dataset-id", "mine", "--title", "Mine", "--license", "CC0-1.0", "--format", "csv"],
    ["qc", "--dataset", csvPath, "--dataset-id", "mine", "--title", "Mine", "--license", "CC0-1.0"],
  ]);
  for (const result of [explicitCli, autoCli]) {
    assert.equal(result.code, 0, result.stderr);
    const document = JSON.parse(result.stdout);
    assert.equal(document.format, "csv");
    assert.equal(document.stats.rowCount, 1);
    assert.equal(document.record.id, `import:mine:${sha256Text(tinyCsv).slice(0, 16)}`);
  }
});

test("qc refuses CSV without metadata before import and names exactly the missing flags", async (t) => {
  const dir = await withTempDir(t, "r20-qc-meta-");
  const csvPath = resolve(dir, "tiny.csv");
  await writeFile(csvPath, tinyCsv, "utf8");

  // B3 §4.3 known defect: zero metadata flags throw a raw Error with
  // CSV_METADATA_REQUIRED instead of CLI_CSV_METADATA_INCOMPLETE. This test
  // pins only that the refusal happens before import, not the error type/code.
  await assert.rejects(
    () => runQcCommand({ datasetPath: csvPath, catalog: {} }),
    (error) => {
      assert.match(error.message, /CSV import requires explicit datasetId, title, license/u);
      return true;
    },
  );

  const [cliResult] = await runCliBatch([["qc", "--dataset", csvPath]]);
  const cliError = errorOf(cliResult);
  assert.match(cliError.message, /CSV import requires explicit datasetId, title, license/u);

  const missingPath = resolve(dir, "does-not-exist.csv");
  const subsets = [
    { datasetId: "mine" },
    { title: "Mine" },
    { license: "CC0-1.0" },
    { datasetId: "mine", title: "Mine" },
    { datasetId: "mine", license: "CC0-1.0" },
    { title: "Mine", license: "CC0-1.0" },
  ];
  const flagOf = (key) => `--${key.replace(/[A-Z]/gu, (letter) => `-${letter.toLowerCase()}`)}`;
  for (const metadata of subsets) {
    const missingKeys = ["datasetId", "title", "license"].filter((key) => !(key in metadata));
    await assert.rejects(
      () => runQcCommand({ datasetPath: missingPath, catalog: {}, ...metadata }),
      (error) => {
        assert.equal(error.code, "CLI_CSV_METADATA_INCOMPLETE");
        assert.deepEqual(error.expected, ["datasetId", "title", "license"]);
        assert.deepEqual(error.actual, {
          datasetId: metadata.datasetId ?? null,
          title: metadata.title ?? null,
          license: metadata.license ?? null,
        });
        for (const key of missingKeys) {
          assert.ok(error.message.includes(flagOf(key)), `${JSON.stringify(metadata)} must name ${flagOf(key)}`);
        }
        for (const key of Object.keys(metadata)) {
          assert.ok(!error.message.includes(flagOf(key)), `${JSON.stringify(metadata)} must not name ${flagOf(key)}`);
        }
        return true;
      },
    );
  }
});

test("qc --out writes the normalized CSV with the record id stem and locale disclosures", async (t) => {
  const dir = await withTempDir(t, "r20-qc-out-");
  const csvPath = resolve(dir, "tiny.csv");
  const jsonPath = resolve(dir, "tiny.json");
  const jsonText = JSON.stringify(tinyDataset);
  await writeFile(csvPath, tinyCsv, "utf8");
  await writeFile(jsonPath, jsonText, "utf8");
  const outDir = resolve(dir, "nested", "out");

  const csvOut = await runQcCommand({
    datasetPath: csvPath,
    datasetId: "mine",
    title: "Mine",
    license: "CC0-1.0",
    outDir,
    catalog: {},
  });
  assert.equal(csvOut.artifacts.length, 1);
  const [csvArtifact] = csvOut.artifacts;
  assert.equal(csvArtifact.role, "normalized-dataset-csv");
  const csvHash16 = sha256Text(tinyCsv).slice(0, 16);
  assert.ok(csvArtifact.path.endsWith(`${outDir}/import-mine-${csvHash16}.normalized-dataset.csv`), csvArtifact.path);
  const csvText = await readFile(csvArtifact.path, "utf8");
  assert.equal(csvArtifact.bytes, Buffer.byteLength(csvText, "utf8"));
  assert.equal(csvArtifact.sha256, sha256Text(csvText));
  const csvLines = csvText.trimEnd().split("\n");
  assert.equal(csvLines[0], "# license: CC0-1.0");
  const csvBody = csvLines.slice(csvLines.findIndex((line) => !line.startsWith("#")));
  assert.match(csvBody[0], /^observationId,/u);
  assert.equal(csvBody.length, csvOut.stats.rowCount + 1);
  assert.match(csvBody[1], /^o1,/u);

  const jsonOut = await runQcCommand({ datasetPath: jsonPath, locale: "zh-CN", outDir, catalog: {} });
  assert.equal(jsonOut.artifacts.length, 1);
  const [jsonArtifact] = jsonOut.artifacts;
  const jsonHash16 = sha256Text(jsonText).slice(0, 16);
  assert.equal(jsonOut.record.id, `import:tiny-ds:${jsonHash16}`);
  assert.ok(jsonArtifact.path.endsWith(`${outDir}/import-tiny-ds-${jsonHash16}.normalized-dataset.csv`), jsonArtifact.path);
  const jsonCsv = await readFile(jsonArtifact.path, "utf8");
  assert.equal(jsonArtifact.bytes, Buffer.byteLength(jsonCsv, "utf8"));
  assert.equal(jsonArtifact.sha256, sha256Text(jsonCsv));
  assert.equal(jsonCsv.split("\n")[0], "# source_doi: 10.6084/m9.figshare.28342064.v1");
  assert.match(jsonCsv, /原始 OD600 不是 CFU\/mL/u);
  assert.match(jsonCsv, /^# license: CC0-1\.0$/mu);
  assert.match(jsonCsv, /^observationId,/mu);
});

test("qc reports bundled matching from the catalog hash and tolerates a catalog without datasetRegistry", async (t) => {
  const dir = await withTempDir(t, "r20-qc-catalog-");
  const jsonPath = resolve(dir, "tiny.json");
  const jsonText = JSON.stringify(tinyDataset);
  await writeFile(jsonPath, jsonText, "utf8");
  const contentHash = sha256Text(jsonText);

  const noRegistry = await runQcCommand({ datasetPath: jsonPath, catalog: {} });
  assert.equal(noRegistry.workflowEligibility.matchedBundledArtifact, false);
  assert.equal(noRegistry.record.sourceKind, "file");
  assert.equal(noRegistry.record.integrityVerified, false);
  assert.equal(noRegistry.record.registryRef, null);

  const record = {
    id: "figshare-bw25113-growth-v1",
    version: "1.0.0",
    bundled: true,
    artifactIntegrity: { normalizedDataSha256: contentHash },
  };
  const matched = await runQcCommand({
    datasetPath: jsonPath,
    catalog: { datasetRegistry: { records: [record] } },
  });
  assert.equal(matched.workflowEligibility.matchedBundledArtifact, true);
  assert.equal(matched.record.sourceKind, "bundled");
  assert.equal(matched.record.id, "figshare-bw25113-growth-v1@1.0.0");
  assert.equal(matched.record.integrityVerified, true);
  assert.equal(matched.record.registryRef, "figshare-bw25113-growth-v1@1.0.0");
  assert.equal(matched.workflowEligibility.eligible, false);
  assert.ok(matched.workflowEligibility.reasons.includes("Bundled normalized JSON artifact SHA-256 does not match the supported contract."));
  assert.ok(matched.workflowEligibility.reasons.includes("Normalized dataset ID must be figshare-bw25113-growth-v1."));

  const mismatch = await runQcCommand({
    datasetPath: jsonPath,
    catalog: {
      datasetRegistry: {
        records: [{ ...record, artifactIntegrity: { normalizedDataSha256: "0".repeat(64) } }],
      },
    },
  });
  assert.equal(mismatch.workflowEligibility.matchedBundledArtifact, false);
  assert.equal(mismatch.record.sourceKind, "file");
  assert.equal(mismatch.record.integrityVerified, false);
});

test("qc reads CSV from stdin with metadata flags", async () => {
  const result = await new Promise((resolveRun, rejectRun) => {
    const child = spawn(process.execPath, [
      cliPath,
      "qc",
      "--dataset",
      "-",
      "--dataset-id",
      "mine",
      "--title",
      "Mine",
      "--license",
      "CC0-1.0",
    ], { cwd: rootPath });
    child.stdout.setEncoding("utf8");
    child.stderr.setEncoding("utf8");
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (chunk) => { stdout += chunk; });
    child.stderr.on("data", (chunk) => { stderr += chunk; });
    child.on("error", rejectRun);
    child.on("close", (code) => resolveRun({ code, stdout, stderr }));
    child.stdin.end(tinyCsv);
  });
  assert.equal(result.code, 0, result.stderr);
  const document = JSON.parse(result.stdout);
  assert.equal(document.source.stdin, true);
  assert.equal(document.source.path, null);
  assert.equal(document.format, "csv");
  assert.equal(document.stats.rowCount, 1);
  assert.equal(document.record.id, `import:mine:${sha256Text(tinyCsv).slice(0, 16)}`);
});
