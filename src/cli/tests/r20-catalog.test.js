/**
 * The CLI catalog adapter is the only file-reading seam shared by every command
 * that needs registries or the bundled dataset. The browser loader and the
 * bundled-dataset reader are reused unchanged, so the failure path of
 * `fileFetch` is what turns a missing repository file into a CLI error instead
 * of an unhandled ENOENT.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { sha256Hex } from "../../analysis/fingerprint.js";
import { fileFetch, loadCatalog, readBundledDataset } from "../catalog.js";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));

test("fileFetch returns a fetch-shaped response for a repository file", async () => {
  const packagePath = resolve(rootPath, "package.json");
  for (const source of [packagePath, pathToFileURL(packagePath)]) {
    const response = await fileFetch(source);
    assert.equal(response.ok, true);
    assert.equal(response.status, 200);
    assert.equal(response.headers.get("content-length"), null);
    assert.match(await response.text(), /ecolab-antibiotic-sandbox/u);
  }
});

test("fileFetch reports missing files and directories as CLI_CATALOG_FILE_UNAVAILABLE", async () => {
  const missing = resolve(rootPath, "r20-no-such-catalog-file.json");
  await assert.rejects(
    () => fileFetch(missing),
    (error) => error.code === "CLI_CATALOG_FILE_UNAVAILABLE"
      && error.actual === "ENOENT"
      && /Repository file not found/u.test(error.message),
  );
  await assert.rejects(
    () => fileFetch(resolve(rootPath, "src/cli")),
    (error) => error.code === "CLI_CATALOG_FILE_UNAVAILABLE" && error.actual === "EISDIR",
  );
  const missingUrl = pathToFileURL(missing);
  await assert.rejects(
    () => fileFetch(missingUrl),
    (error) => error.code === "CLI_CATALOG_FILE_UNAVAILABLE"
      && error.actual === "ENOENT"
      && error.message.includes(String(missingUrl)),
  );
});

test("loadCatalog resolves the model and all five registries from repository files", async () => {
  const catalog = await loadCatalog();
  assert.equal(catalog.resolvedModel.ref.id, "ecolab.single-population.regoes-logistic");
  assert.ok(catalog.datasetRegistry.records.some(
    (record) => record.bundled === true && record.id === "figshare-bw25113-growth-v1",
  ));
  assert.deepEqual(
    catalog.drugRegistry.records.map(({ id }) => id),
    ["none", "ampicillin", "tetracycline", "ciprofloxacin", "streptomycin", "rifampicin"],
  );
  for (const name of ["modelRegistry", "parameterRegistry", "sourceRegistry", "datasetRegistry", "drugRegistry"]) {
    assert.ok(Array.isArray(catalog[name].records), name);
    assert.ok(catalog[name].records.length > 0, name);
  }
});

test("readBundledDataset verifies the registry hash and reports mismatch or missing records", async () => {
  const relativePath = "data/datasets/figshare-bw25113-growth-v1/checksums.json";
  const text = await readFile(resolve(rootPath, relativePath), "utf8");
  const hash = await sha256Hex(text);
  const record = {
    id: "figshare-bw25113-growth-v1",
    version: "1.0.0",
    bundled: true,
    paths: { normalizedJson: relativePath },
    artifactIntegrity: { normalizedDataSha256: hash },
  };
  const result = await readBundledDataset({ datasetRegistry: { records: [record] } });
  assert.equal(result.registryRecord, record);
  assert.equal(result.text, text);
  assert.equal(result.contentHash, hash);

  const bad = structuredClone(record);
  bad.artifactIntegrity.normalizedDataSha256 = "0".repeat(64);
  await assert.rejects(
    () => readBundledDataset({ datasetRegistry: { records: [bad] } }),
    (error) => error.code === "BUNDLED_DATASET_HASH_MISMATCH"
      && error.expected === "0".repeat(64)
      && error.actual === hash,
  );

  for (const catalog of [{ datasetRegistry: { records: [] } }, {}]) {
    await assert.rejects(
      () => readBundledDataset(catalog),
      /Bundled dataset figshare-bw25113-growth-v1@1\.0\.0 is unavailable/u,
    );
  }
});
