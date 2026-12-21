import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

import { CHECKS, checkClaims, checkDocs } from "../benchmarks/claims-ledger.js";

const root = fileURLToPath(new URL("../../", import.meta.url));
const ledgerPath = `${root}data/derived/claims-ledger.json`;
const docPath = `${root}docs/claims-ledger.md`;

async function ledger() {
  return JSON.parse(await readFile(ledgerPath, "utf8"));
}

test("the claims ledger declares itself and its status vocabulary", async () => {
  const data = await ledger();
  assert.equal(data.kind, "ecolab.claims-ledger");
  assert.ok(data.claims.length >= 16, "the first batch must not shrink silently");
  for (const status of ["verified", "superseded", "unreproduced", "mislabeled"]) {
    assert.ok(data.conventions.status[status], `status ${status} needs a definition`);
  }
});

test("every claim carries the fields a reader needs to re-derive it", async () => {
  const data = await ledger();
  const required = [
    "id",
    "display",
    "value",
    "unit",
    "definition",
    "definitionSource",
    "originCommit",
    "recompute",
    "status",
    "statusNote",
    "citedIn",
  ];
  const seen = new Set();
  for (const claim of data.claims) {
    for (const field of required) {
      assert.ok(claim[field] !== undefined, `${claim.id} is missing ${field}`);
    }
    assert.equal(seen.has(claim.id), false, `${claim.id} appears twice`);
    seen.add(claim.id);
    assert.match(claim.originCommit, /^[0-9a-f]{7,40}$/, `${claim.id} originCommit`);
    assert.ok(claim.citedIn.length > 0, `${claim.id} must say where it is quoted`);
  }
});

test("a claim marked verified has an executable check, and no claim is silently unchecked", async () => {
  const data = await ledger();
  for (const claim of data.claims) {
    if (claim.status === "verified") {
      assert.ok(CHECKS[claim.id], `${claim.id} is verified but has no derivation`);
    }
  }
});

test("every verified claim reproduces from a committed artifact", async () => {
  const { failures } = await checkClaims();
  assert.deepEqual(failures, [], failures.join("; "));
});

test("an unreproduced claim stays unreproduced", async () => {
  const data = await ledger();
  const unreproduced = data.claims.filter((claim) => claim.status === "unreproduced");
  assert.ok(unreproduced.length > 0, "the ledger must record at least one failure");
  for (const claim of unreproduced) {
    assert.ok(
      claim.statusNote.length > 80,
      `${claim.id} needs an explanation, not a status`,
    );
  }
});

test("the generated document lists every claim and stays generated", async () => {
  const data = await ledger();
  const markdown = await readFile(docPath, "utf8");
  assert.match(markdown, /不要手改/, "the document must say it is generated");
  for (const claim of data.claims) {
    assert.ok(markdown.includes(`\`${claim.id}\``), `${claim.id} missing from the document`);
  }
});

test("quoting a superseded number without a correction marker is a warning", async () => {
  const data = await ledger();
  const warnings = await checkDocs(data);
  assert.deepEqual(warnings, [], warnings.join("; "));
});
