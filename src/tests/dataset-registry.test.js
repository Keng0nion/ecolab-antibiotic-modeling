import test from "node:test";
import assert from "node:assert/strict";
import { readProjectJson } from "./helpers/fixtures.js";

test("unlicensed candidate datasets are never marked as bundled", async () => {
  const registry = await readProjectJson("data/registry/datasets.json");
  assert.ok(registry.records.length >= 2);
  for (const dataset of registry.records) {
    if (dataset.licenseStatus.includes("unknown")) {
      assert.equal(dataset.bundled, false, dataset.id);
    }
  }
});

test("a bundled dataset with an unverified licence records it, with evidence, and never claims verification", async () => {
  const registry = await readProjectJson("data/registry/datasets.json");
  const unverified = registry.records.filter(
    (dataset) => dataset.bundled === true && dataset.licenseStatus.startsWith("unverified"),
  );
  // This is the honest state of the bundled Figshare subset: the deposit's two
  // official registries disagree, so the record says "unverified" instead of
  // quoting a grant. The risk this accepts is written down in
  // docs/data-license-note.md; what this test prevents is the metadata drifting
  // back into an unqualified claim.
  assert.ok(unverified.length >= 1);
  for (const dataset of unverified) {
    assert.equal(dataset.licenseEvidence?.sourceLicenseVerified, false, dataset.id);
    assert.equal(dataset.licenseEvidence?.attributionRequired, true, dataset.id);
    assert.equal(dataset.licenseEvidence?.registriesDisagree, true, dataset.id);
    assert.match(dataset.licenseEvidence?.evidenceArchive ?? "", /^docs\/provenance\//u, dataset.id);
    assert.match(dataset.licenseEvidence?.note ?? "", /^docs\//u, dataset.id);
    assert.equal(Object.hasOwn(dataset, "redistributionLicense"), false, dataset.id);
  }
});

test("current evidence registry does not pretend to contain matched validation data", async () => {
  const registry = await readProjectJson("data/registry/datasets.json");
  assert.equal(
    registry.records.some(
      (dataset) => dataset.bundled && dataset.status === "independent_validation",
    ),
    false,
  );
});
