/**
 * R14 regression tests for the script defects recorded in R11 §五.
 *
 * Every fixture lives under the OS temp directory and is removed afterwards.
 * The tests only assert the fixed behaviour; they do not touch repository data
 * or rewrite any committed artifact.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { createServer } from "node:net";
import { access, copyFile, mkdir, mkdtemp, rm, symlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { openXlsx, worksheetRecords } from "../lib/xlsx-reader.js";
import { buildXlsx, columnLetters, workbookEntries } from "../../src/app/tests/xlsx-fixture.js";

const rootPath = fileURLToPath(new URL("../../", import.meta.url));
const nodePath = process.execPath;

function runNode(args, options = {}) {
  return spawnSync(nodePath, args, {
    cwd: rootPath,
    encoding: "utf8",
    timeout: 60_000,
    maxBuffer: 8 * 1024 * 1024,
    ...options,
  });
}

async function withFixture(prefix, callback) {
  const fixture = await mkdtemp(resolve(tmpdir(), prefix));
  try {
    return await callback(fixture);
  } finally {
    await rm(fixture, { recursive: true, force: true });
  }
}

function workbookBuffer(sheetXml) {
  const entries = workbookEntries({ sheetXml, sheetNames: ["Sheet1"] });
  entries.set(
    "xl/_rels/workbook.xml.rels",
    '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      + '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
      + "</Relationships>",
  );
  return Buffer.from(buildXlsx(entries));
}

test("xlsx-reader: a row whose only missing cells are empty is skipped", () => {
  const sheetXml = `<?xml version="1.0"?><worksheet><sheetData>`
    + `<row r="1"><c r="A1" t="inlineStr"><is><t>a</t></is></c><c r="B1" t="inlineStr"><is><t>b</t></is></c><c r="C1" t="inlineStr"><is><t>c</t></is></c></row>`
    + `<row r="2"><c r="A2"/><c r="B2"/></row>`
    + `<row r="3"><c r="A3"/><c r="B3"><v>2</v></c></row>`
    + `<row r="4"><c r="A4" t="inlineStr"><is><t>x</t></is></c></row>`
    + `<row r="5"></row>`
    + `</sheetData></worksheet>`;
  const sheet = openXlsx(workbookBuffer(sheetXml)).getSheet("Sheet1");
  const records = worksheetRecords(sheet);
  assert.deepEqual(records.headers, ["a", "b", "c"]);
  assert.deepEqual(records.records.map((record) => record.rowNumber), [3, 4]);
  assert.deepEqual({ ...records.records[0].values }, { a: null, b: 2, c: null });
  assert.deepEqual({ ...records.records[1].values }, { a: "x", b: null, c: null });
});

test("licence-deadline: invocation through a symlink still runs the CLI", async () => {
  await withFixture("ecolab-r14-licence-", async (fixture) => {
    await mkdir(resolve(fixture, "scripts"), { recursive: true });
    await mkdir(resolve(fixture, "data/derived"), { recursive: true });
    await copyFile(resolve(rootPath, "scripts/licence-deadline.js"), resolve(fixture, "scripts/licence-deadline.js"));
    await copyFile(resolve(rootPath, "data/derived/licence-deadline.json"), resolve(fixture, "data/derived/licence-deadline.json"));
    await writeFile(resolve(fixture, "package.json"), '{"type":"module"}\n', "utf8");
    const link = resolve(fixture, "licence-link.js");
    await symlink(resolve(fixture, "scripts/licence-deadline.js"), link);

    const direct = runNode([resolve(fixture, "scripts/licence-deadline.js")], { cwd: fixture });
    assert.equal(direct.status, 0, direct.stderr);
    assert.match(direct.stdout, /not scheduled/u);

    const viaLink = runNode([link], { cwd: fixture });
    assert.equal(viaLink.status, 0, viaLink.stderr);
    assert.equal(viaLink.stdout, direct.stdout);
  });
});

test("claims-ledger: invocation through a symlink still runs --check", async () => {
  await withFixture("ecolab-r14-claims-", async (fixture) => {
    const link = resolve(fixture, "claims-link.js");
    await symlink(resolve(rootPath, "scripts/benchmarks/claims-ledger.js"), link);
    const direct = runNode([resolve(rootPath, "scripts/benchmarks/claims-ledger.js"), "--check"]);
    assert.equal(direct.status, 0, direct.stderr);
    assert.match(direct.stdout, /claims-ledger: OK/u);

    const viaLink = runNode([link, "--check"]);
    assert.equal(viaLink.status, 0, viaLink.stderr);
    assert.equal(viaLink.stdout, direct.stdout);
  });
});

function escapeXml(value) {
  return String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

function sheetXmlFromRows(rows) {
  const rowXml = rows.map((row, rowIndex) => {
    const cells = row.map((value, columnIndex) => {
      if (value === null || value === undefined || value === "") return "";
      const reference = `${columnLetters(columnIndex)}${rowIndex + 1}`;
      return `<c r="${reference}" t="inlineStr"><is><t>${escapeXml(value)}</t></is></c>`;
    }).join("");
    return `<row r="${rowIndex + 1}">${cells}</row>`;
  }).join("");
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?>`
    + `<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>${rowXml}</sheetData></worksheet>`;
}

async function writeWorkbook(filePath, rows) {
  const entries = workbookEntries({ sheetXml: sheetXmlFromRows(rows), sheetNames: ["Sheet1"] });
  await writeFile(filePath, buildXlsx(entries));
}

const evaluationRows = [
  ["Label", "Assay ID", "Condition ID", "K", "r", "K_info", "r_info", "", "", ""],
  ["", "", "", "", "", "", "", "", "K_info", ""],
  ["", "", "", "", "", "", "", "", "0", "highly reliable and used in the study"],
  ["", "", "", "", "", "", "", "", "1", "reliable with caveat"],
  ["", "", "", "", "", "", "", "", "r_info", ""],
  ["", "", "", "", "", "", "", "", "0", "reliable"],
  ["", "", "", "", "", "", "", "", "1", "unreliable"],
  ["Curve00001", "Round01_0001", "CondA", 1, 0.5, 0, 0],
  ["Curve00002", "Round01_0002", "CondA", 1, 0.4, 0, 1],
  ["Curve00003", "Round02_0001", "CondB", 1, 0.6, 0, 0],
  ["Curve00004", "Round02_0002", "CondC", 1, -0.2, 0, 0],
  ["Curve00005", "Round02_0003", "CondD", 1, 0.3, 0, 0],
  ["Curve00006", "Round03_0001", "CondA", 1, 0.7, 0, 0],
  ["Curve00007", "Round03_0002", "CondE", 1, 0.8, 0, 0],
];

const compositionRows = [
  ["Label", "Assay ID", "Condition ID", "Glucose", "NaCl", "MgSO4"],
  ["Curve00001", "Round01_0001", "CondA", 10, 0, 1],
  ["Curve00002", "Round01_0002", "CondB", 10, 0, 1],
  ["Curve00003", "Round02_0001", "CondC", 20, 0, 1],
  ["Curve00004", "Round02_0002", "CondD", 10, 5, 1],
  ["Curve00005", "Round02_0003", "CondE", 20, 5, 1],
  ["Curve00006", "Round03_0001", "CondF", 10, 0, 2],
];

test("deposit-structure: invocation through a symlink still runs --check", async () => {
  await withFixture("ecolab-r14-deposit-", async (fixture) => {
    const scriptPath = resolve(fixture, "scripts/benchmarks/deposit-structure.js");
    const rawDirectory = resolve(fixture, "data/raw/figshare-bw25113-growth-v1");
    await mkdir(resolve(fixture, "scripts/benchmarks"), { recursive: true });
    await mkdir(resolve(fixture, "src/app/research"), { recursive: true });
    await mkdir(rawDirectory, { recursive: true });
    await mkdir(resolve(fixture, "data/derived"), { recursive: true });
    await copyFile(resolve(rootPath, "scripts/benchmarks/deposit-structure.js"), scriptPath);
    await copyFile(resolve(rootPath, "src/app/research/xlsx-import.js"), resolve(fixture, "src/app/research/xlsx-import.js"));
    await writeWorkbook(resolve(rawDirectory, "BW25113_GrowthDataEvaluation.xlsx"), evaluationRows);
    await writeWorkbook(resolve(rawDirectory, "BW25113_Medium composition.xlsx"), compositionRows);

    const write = runNode([scriptPath], { cwd: fixture });
    assert.equal(write.status, 0, write.stderr);
    assert.match(write.stdout, /wrote data\/derived\/accuracy-deposit-structure\.json/u);

    const link = resolve(fixture, "deposit-link.js");
    await symlink(scriptPath, link);
    const direct = runNode([scriptPath, "--check"], { cwd: fixture });
    assert.equal(direct.status, 0, direct.stderr);
    assert.match(direct.stdout, /deposit structure matches the frozen record/u);

    const viaLink = runNode([link, "--check"], { cwd: fixture });
    assert.equal(viaLink.status, 0, viaLink.stderr);
    assert.equal(viaLink.stdout, direct.stdout);
  });
});

const benchmarkEqualsCases = [
  ["time-weighted-band.js", ["--replicates=1"], /--replicates must be an integer of at least two/u],
  ["prediction-band-coverage.js", ["--replicates=0"], /--replicates must be a positive integer/u],
  ["prediction-band-coverage.js", ["--replicates=2", "--calibration-replicates=1"], /--calibration-replicates must be an integer of at least two/u],
  ["prediction-band-coverage.js", ["--replicates=2", "--future-replicates=0"], /--future-replicates must be a positive integer/u],
  ["conformal-cross-condition.js", ["--replicates=1"], /--replicates must be an integer of at least two/u],
  ["conformal-cross-condition.js", ["--replicates=2", "--source-conditions=1"], /--source-conditions must be an integer of at least two/u],
  ["conformal-cross-condition.js", ["--replicates=2", "--target-curves=0"], /--target-curves must be a positive integer/u],
  ["conformal-marginal-coverage.js", ["--replicates=1"], /--replicates must be an integer of at least two/u],
  ["conformal-marginal-coverage.js", ["--replicates=2", "--test-curves=0"], /--test-curves must be a positive integer/u],
  ["conformal-round-aware.js", ["--replicates=1"], /--replicates must be an integer of at least two/u],
  ["conformal-round-transfer.js", ["--replicates=1"], /--replicates must be an integer of at least two/u],
  ["conformal-selection-transfer.js", ["--replicates=1"], /--replicates must be an integer of at least two/u],
];

test("benchmark scripts: --name=value numeric options are parsed and validated", async () => {
  await withFixture("ecolab-r14-bench-", async (fixture) => {
    for (const [index, [name, args, pattern]] of benchmarkEqualsCases.entries()) {
      const outputPath = resolve(fixture, `out-${index}.json`);
      const result = runNode([resolve(rootPath, "scripts/benchmarks", name), ...args, `--json-out=${outputPath}`]);
      assert.equal(result.status, 1, `${name} ${args.join(" ")}: ${result.stderr}`);
      assert.match(result.stderr, pattern, `${name} ${args.join(" ")}`);
      assert.equal(result.stdout, "", `${name} ${args.join(" ")}`);
      await assert.rejects(access(outputPath), (error) => error?.code === "ENOENT");
    }

    const empty = runNode([
      resolve(rootPath, "scripts/benchmarks/time-weighted-band.js"),
      "--replicates=",
      `--json-out=${resolve(fixture, "empty.json")}`,
    ]);
    assert.equal(empty.status, 1, empty.stderr);
    assert.match(empty.stderr, /--replicates requires a value\./u);
  });
});

function freePort() {
  return new Promise((resolvePort, reject) => {
    const probe = createServer();
    probe.on("error", reject);
    probe.listen(0, "127.0.0.1", () => {
      const { port } = probe.address();
      probe.close(() => resolvePort(port));
    });
  });
}

async function startStaticServer(site) {
  const port = await freePort();
  const child = spawn(nodePath, [resolve(rootPath, "scripts/serve-static.js"), site, `--port=${port}`], {
    cwd: rootPath,
    stdio: ["ignore", "pipe", "pipe"],
  });
  let stderr = "";
  child.stderr.on("data", (chunk) => { stderr += chunk; });
  const base = `http://127.0.0.1:${port}`;
  const deadline = Date.now() + 20_000;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw new Error(`server exited early (${child.exitCode}): ${stderr}`);
    try {
      const response = await fetch(`${base}/ok.txt`);
      if (response.ok) {
        await response.arrayBuffer();
        return { base, child };
      }
    } catch {
      // not listening yet
    }
    await new Promise((resolveDelay) => setTimeout(resolveDelay, 50));
  }
  child.kill("SIGTERM");
  throw new Error(`server did not answer within 20 s: ${stderr}`);
}

async function stopStaticServer(child) {
  if (child.exitCode !== null || child.signalCode !== null) return;
  await new Promise((resolveExit) => {
    child.once("exit", resolveExit);
    child.kill("SIGTERM");
  });
}

test("serve-static: symlinks that escape the document root are refused", async () => {
  await withFixture("ecolab-r14-serve-", async (fixture) => {
    const site = resolve(fixture, "site");
    await mkdir(resolve(site, "real-dir"), { recursive: true });
    await mkdir(resolve(site, "empty"), { recursive: true });
    await mkdir(resolve(site, "escape-index"), { recursive: true });
    await mkdir(resolve(site, "inside-index"), { recursive: true });
    await mkdir(resolve(fixture, "outside-dir"), { recursive: true });
    await writeFile(resolve(site, "ok.txt"), "ok\n", "utf8");
    await writeFile(resolve(site, "real-dir/index.html"), "real-dir\n", "utf8");
    await writeFile(resolve(fixture, "secret.txt"), "SECRET\n", "utf8");
    await writeFile(resolve(fixture, "outside-dir/index.html"), "SECRET-DIR\n", "utf8");
    await symlink("ok.txt", resolve(site, "inside-link.txt"));
    await symlink("../secret.txt", resolve(site, "escape.txt"));
    await symlink("../outside-dir", resolve(site, "escape-dir"));
    await symlink("../../secret.txt", resolve(site, "escape-index/index.html"));
    await symlink("../ok.txt", resolve(site, "inside-index/index.html"));

    const { base, child } = await startStaticServer(site);
    try {
      const escapeFile = await fetch(`${base}/escape.txt`);
      assert.equal(escapeFile.status, 400);
      assert.equal(await escapeFile.text(), "Invalid path");

      const escapeDir = await fetch(`${base}/escape-dir/`);
      assert.equal(escapeDir.status, 400);
      assert.equal(await escapeDir.text(), "Invalid path");

      const escapeIndex = await fetch(`${base}/escape-index/`);
      assert.equal(escapeIndex.status, 400);
      assert.equal(await escapeIndex.text(), "Invalid path");

      const insideLink = await fetch(`${base}/inside-link.txt`);
      assert.equal(insideLink.status, 200);
      assert.equal(await insideLink.text(), "ok\n");

      const insideIndex = await fetch(`${base}/inside-index/`);
      assert.equal(insideIndex.status, 200);
      assert.equal(await insideIndex.text(), "ok\n");

      const realDir = await fetch(`${base}/real-dir/`);
      assert.equal(realDir.status, 200);
      assert.equal(await realDir.text(), "real-dir\n");

      const missing = await fetch(`${base}/absent`);
      assert.equal(missing.status, 404);
      assert.equal(await missing.text(), "Not found");

      const empty = await fetch(`${base}/empty/`);
      assert.equal(empty.status, 404);
      assert.equal(await empty.text(), "Not found");
    } finally {
      await stopStaticServer(child);
    }
  });
});
