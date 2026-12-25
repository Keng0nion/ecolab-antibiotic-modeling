import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createRequire, syncBuiltinESMExports } from "node:module";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/benchmarks/claims-ledger.js");
const originalReadFile = readFile;

function patchFs(ledger, writes) {
  const require = createRequire(import.meta.url);
  const fsp = require("node:fs/promises");
  const originalRead = fsp.readFile;
  const originalWrite = fsp.writeFile;
  fsp.readFile = async (path, ...rest) => {
    if (String(path).endsWith("data/derived/claims-ledger.json")) return JSON.stringify(ledger);
    return originalRead(path, ...rest);
  };
  fsp.writeFile = async (path, data) => {
    writes.push({ path: String(path), data: String(data) });
  };
  syncBuiltinESMExports();
  return () => {
    fsp.readFile = originalRead;
    fsp.writeFile = originalWrite;
    syncBuiltinESMExports();
  };
}

async function withLedger(ledger, callback) {
  const writes = [];
  const restore = patchFs(ledger, writes);
  try {
    return await callback(writes);
  } finally {
    restore();
  }
}

function baseLedger(claims, extra = {}) {
  return {
    kind: "ecolab.claims-ledger",
    schemaVersion: "1.0.0",
    conventions: { status: { verified: "verified", superseded: "superseded", unreproduced: "unreproduced" } },
    watchlist: [],
    claims,
    ...extra,
  };
}

function renderClaim(id, overrides = {}) {
  return {
    id,
    display: "n/a",
    unit: "OD",
    status: "superseded",
    definition: `definition ${id}`,
    citedIn: ["a", "b"],
    statusNote: `note ${id}`,
    originCommit: "abc1234",
    script: null,
    recompute: { command: `npm run ${id}` },
    ...overrides,
  };
}

function checkClaim(id, overrides = {}) {
  return renderClaim(id, { value: 1, ...overrides });
}

let modulePromise;
let mainResult;

async function loadModule() {
  if (!modulePromise) {
    modulePromise = (async () => {
      const ledger = baseLedger([
        checkClaim("dup-claim", { display: "dup", status: "unverified" }),
        checkClaim("dup-claim", { display: "dup", status: "unverified" }),
        checkClaim("no-such-check", { display: "none", status: "verified" }),
        checkClaim("external-band-coverage", { display: "0.5", value: 0.5, status: "verified" }),
        checkClaim("cond00007-round-psi", { display: "0.1", value: [0.1, 0.2], status: "verified" }),
        checkClaim("cond00007-round-psi", { display: "text", value: "not-a-number", status: "verified" }),
        checkClaim("read-noise-upper", { display: "0.01", value: { lower: 0.01, upper: 0.05, extra: 1 }, status: "verified" }),
        checkClaim("psi-n0-correlation", { display: "still", value: [1], status: "unreproduced" }),
        checkClaim("old-number", { display: "0.002475", value: 0.002475, status: "superseded" }),
        renderClaim("claim-one", { citedIn: ["a", "b", "c", "d", "e"], script: "scripts/foo.js" }),
        renderClaim("claim-two"),
      ], { watchlist: [{ pattern: "antibiotic", claimId: "synthetic-warning" }] });
      const writes = [];
      const logs = [];
      const errors = [];
      const originalLog = console.log;
      const originalError = console.error;
      const originalArgv = process.argv;
      const originalExitCode = process.exitCode;
      const restore = patchFs(ledger, writes);
      console.log = (...args) => logs.push(args.join(" "));
      console.error = (...args) => errors.push(args.join(" "));
      process.argv = [process.execPath, scriptPath, "--write"];
      process.exitCode = 0;
      try {
        const module = await import(pathToFileURL(scriptPath).href);
        mainResult = { writes, logs, errors, exitCode: process.exitCode };
        return module;
      } finally {
        process.argv = originalArgv;
        process.exitCode = originalExitCode;
        console.log = originalLog;
        console.error = originalError;
        restore();
      }
    })();
  }
  return modulePromise;
}

test("r31 claims-ledger: main --write renders claims and reports checkClaims failures", async () => {
  await loadModule();
  assert.equal(mainResult.exitCode, 1);
  assert.equal(mainResult.writes.length, 1);
  assert.ok(mainResult.writes[0].path.endsWith("docs/claims-ledger.md"));
  const markdown = mainResult.writes[0].data;
  for (const expected of [
    "…共 5 处",
    "**无**（手工冻结）",
    "`scripts/foo.js`",
    "note claim-one",
    "note claim-two",
    "abc1234",
    "npm run claim-one",
    "## 台账",
    "## 状态说明",
    "claim-one",
    "claim-two",
  ]) {
    assert.ok(markdown.includes(expected), `markdown missing ${expected}`);
  }
  assert.ok(mainResult.logs.some((line) => line.includes("wrote docs/claims-ledger.md")));
  const errors = mainResult.errors.join("\n");
  assert.match(errors, /FAIL dup-claim: duplicate id/);
  assert.match(errors, /FAIL no-such-check: marked verified but has no executable check/);
  assert.match(errors, /FAIL external-band-coverage: ledger says 0\.5/);
  assert.match(errors, /FAIL cond00007-round-psi: ledger says \[0\.1,0\.2\]/);
  assert.match(errors, /FAIL cond00007-round-psi: ledger says "not-a-number"/);
  assert.match(errors, /FAIL read-noise-upper: ledger says/);
  assert.match(errors, /claims-ledger: 7 failure\(s\)/);
  assert.ok(mainResult.logs.some((line) => line.includes("psi-n0-correlation: still unreproduced")));
  assert.ok(mainResult.logs.some((line) => line.includes("warning:") && line.includes("(synthetic-warning)")));
});

test("r31 claims-ledger: the committed ledger reproduces and its documents are clean", async () => {
  const { checkClaims, checkDocs } = await loadModule();
  const { failures, notes, ledger } = await checkClaims();
  assert.deepEqual(failures, []);
  assert.ok(notes.length > 0);
  assert.deepEqual(await checkDocs(ledger), []);
  const committed = JSON.parse(await originalReadFile(resolve(rootPath, "data/derived/claims-ledger.json"), "utf8"));
  assert.deepEqual(await checkDocs(committed), []);
});

test("r31 claims-ledger: checkClaims reports clean ledgers, notes and now-reproduced unreproduced claims", async () => {
  const { CHECKS, checkClaims } = await loadModule();
  await withLedger(baseLedger([renderClaim("old-number")]), async () => {
    const { failures, notes } = await checkClaims();
    assert.deepEqual(failures, []);
    assert.deepEqual(notes, []);
  });
  await withLedger(baseLedger([
    { id: "psi-n0-correlation", display: "still", value: [1], status: "unreproduced" },
  ]), async () => {
    const { failures, notes } = await checkClaims();
    assert.deepEqual(failures, []);
    assert.ok(notes.some((note) => note.includes("psi-n0-correlation: still unreproduced")));
  });
  const produced = await CHECKS["psi-n0-correlation"]();
  await withLedger(baseLedger([
    { id: "psi-n0-correlation", display: "reproduced", value: produced.value, status: "unreproduced" },
  ]), async () => {
    const { failures } = await checkClaims();
    assert.ok(failures.some((line) => line.includes("status is unreproduced but the check now reproduces it")));
  });
});

test("r31 claims-ledger: checkDocs skips invalid patterns and non-numeric displays, and warns on marker-free quotes", async () => {
  const { checkDocs } = await loadModule();
  const warnings = await checkDocs({
    watchlist: [
      { pattern: "(", claimId: "bad-regex" },
      { pattern: "antibiotic", claimId: "synthetic-warning" },
    ],
    claims: [{ id: "no-number", status: "superseded", display: "n/a" }],
  });
  assert.ok(warnings.some((warning) => warning.includes("README.en.md") && warning.includes("(synthetic-warning)")));
  assert.ok(warnings.every((warning) => !warning.includes("bad-regex")));
  assert.deepEqual(await checkDocs({ claims: [] }), []);
});

test("r31 claims-ledger: the committed ledger passes the CLI without failures", () => {
  const result = spawnSync(process.execPath, [scriptPath], {
    cwd: rootPath,
    encoding: "utf8",
    timeout: 60_000,
  });
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /claims-ledger: OK — \d+ claims, \d+ verified and reproduced, \d+ warning\(s\)/);
});
