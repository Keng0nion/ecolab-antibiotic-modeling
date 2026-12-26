/**
 * Contract tests for the release, XLSX, CLI and fixture-driven scripts.
 *
 * Every fixture lives under the OS temp directory and is removed afterwards;
 * scripts that resolve paths relative to their own file are copied into the
 * fixture together with the modules they import.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { execFile, spawn } from "node:child_process";
import { access, cp, lstat, mkdir, mkdtemp, readFile, readdir, rm, symlink, writeFile } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import {
  assertKnownOptions,
  fileInventory,
  formatBytes,
  listFiles,
  resolveDirectoryOption,
  resolveFileOption,
  sha256,
  slashPath,
} from "../lib/release-utils.js";
import {
  columnNameToNumber,
  columnNumberToName,
  decodeXmlEntities,
  openXlsx,
  worksheetRecords,
} from "../lib/xlsx-reader.js";
import { evaluateDeadline } from "../licence-deadline.js";
import { buildXlsx, workbookEntries } from "../../src/app/tests/xlsx-fixture.js";

const execute = promisify(execFile);
const rootPath = fileURLToPath(new URL("../../", import.meta.url));
const nodePath = process.execPath;

async function withFixture(prefix, callback) {
  const fixture = await mkdtemp(resolve(tmpdir(), prefix));
  try {
    return await callback(fixture);
  } finally {
    await rm(fixture, { recursive: true, force: true });
  }
}

async function copyInto(fixture, paths) {
  await Promise.all(paths.map(async (path) => {
    const destination = resolve(fixture, path);
    await mkdir(dirname(destination), { recursive: true });
    await cp(resolve(rootPath, path), destination);
  }));
}

function runNode(args, options = {}) {
  return execute(nodePath, args, {
    cwd: rootPath,
    timeout: 30_000,
    maxBuffer: 4 * 1024 * 1024,
    ...options,
  });
}

async function runNodeFailure(args, options = {}) {
  let error = null;
  try {
    await runNode(args, options);
  } catch (caught) {
    error = caught;
  }
  assert.ok(error, `expected command to fail: ${args.join(" ")}`);
  return error;
}

async function missing(path) {
  await assert.rejects(access(path), (error) => error?.code === "ENOENT");
}

const SHEET_XML = `<?xml version="1.0" encoding="UTF-8"?><worksheet><sheetData>`
  + `<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c></row>`
  + `<row r="2"><c r="A2"><v>0.5</v></c><c r="B2"><v> 1.25 </v></c><c r="C2" t="inlineStr"><is><t>inline</t></is></c><c r="D2" t="b"><v>1</v></c><c r="E2"><f>1+1</f><v>2</v></c><c r="F2" t="str"><v>text</v></c><c r="G2" t="e"><v>#DIV/0!</v></c><c r="H2" t="d"><v>2026-01-01</v></c><c r="I2"/></row>`
  + `<row r="3"><c r="A3" t="s"><v>3</v></c><c r="B3"><v>0.125</v></c></row>`
  + `<row r="4"><c r="A4" t="inlineStr"><is><t>third</t></is></c><c r="B4"><v>2</v></c></row>`
  + `<row r="5"><c r="A5"/><c r="B5"/><c r="C5"/><c r="D5"/><c r="E5"/><c r="F5"/><c r="G5"/><c r="H5"/></row>`
  + `</sheetData></worksheet>`;
const SECOND_SHEET_XML = `<?xml version="1.0"?><worksheet><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>second</t></is></c></row></sheetData></worksheet>`;
const SHARED_STRINGS = ["time_hours", "od600", "note", "A &amp; B"];

function relationshipsXml(count = 2) {
  const relationships = Array.from({ length: count }, (_, index) =>
    `<Relationship Id="rId${index + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${index + 1}.xml"/>`).join("");
  return `<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${relationships}</Relationships>`;
}

function standardEntries() {
  const entries = workbookEntries({
    sheetXml: SHEET_XML,
    sharedStrings: SHARED_STRINGS,
    sheetNames: ["Observations", "Second"],
    extraSheets: { second: SECOND_SHEET_XML },
  });
  entries.set("xl/_rels/workbook.xml.rels", relationshipsXml(2));
  return entries;
}

function xlsxBuffer(entries = standardEntries(), options = {}) {
  return Buffer.from(buildXlsx(entries, options));
}

function centralEntryOffsets(buffer) {
  const end = buffer.length - 22;
  const count = buffer.readUInt16LE(end + 10);
  const start = buffer.readUInt32LE(end + 16);
  const offsets = [];
  let offset = start;
  for (let index = 0; index < count; index += 1) {
    offsets.push(offset);
    const nameLength = buffer.readUInt16LE(offset + 28);
    const extraLength = buffer.readUInt16LE(offset + 30);
    const commentLength = buffer.readUInt16LE(offset + 32);
    offset += 46 + nameLength + extraLength + commentLength;
  }
  return offsets;
}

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
    stdio: ["ignore", "ignore", "pipe"],
  });
  let stderr = "";
  child.stderr.on("data", (chunk) => { stderr += chunk; });
  const base = `http://127.0.0.1:${port}`;
  const deadline = Date.now() + 30_000;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw new Error(`server exited early (${child.exitCode}): ${stderr}`);
    try {
      const response = await fetch(`${base}/app.js`);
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
  throw new Error(`server did not answer within 30 s: ${stderr}`);
}

test("release-utils: resolveDirectoryOption forms and root/ancestor guards", () => {
  const root = resolve("/tmp", "ecolab-root");
  assert.equal(resolveDirectoryOption([], "--out-dir", "dist/core", root), resolve(root, "dist/core"));
  assert.equal(resolveDirectoryOption(["--out-dir", "out"], "--out-dir", "dist/core", root), resolve(root, "out"));
  assert.equal(resolveDirectoryOption(["--out-dir", "/tmp/ecolab-abs"], "--out-dir", "dist/core", root), "/tmp/ecolab-abs");
  assert.equal(resolveDirectoryOption(["--out-dir=dist/out"], "--out-dir", "dist/core", root), resolve(root, "dist/out"));
  for (const args of [["--out-dir"], ["--out-dir", "--"]]) {
    assert.throws(() => resolveDirectoryOption(args, "--out-dir", "dist/core", root), /requires a path/);
  }
  for (const args of [["--out-dir", "."], ["--out-dir", root], ["--out-dir", ".."], ["--out-dir", "/tmp"]]) {
    assert.throws(() => resolveDirectoryOption(args, "--out-dir", "dist/core", root), /must not resolve to the project root or one of its ancestors/);
  }
  const siblingRoot = resolve("/tmp", "root");
  assert.equal(resolveDirectoryOption(["--out-dir", "/tmp/root-other"], "--out-dir", "dist/core", siblingRoot), "/tmp/root-other");
});

test("release-utils: resolveFileOption forms and missing-value errors", () => {
  const root = resolve("/tmp", "ecolab-root");
  assert.equal(resolveFileOption([], "--json-out", "data/out.json", root), resolve(root, "data/out.json"));
  assert.equal(resolveFileOption(["--json-out", "out.json"], "--json-out", "data/out.json", root), resolve(root, "out.json"));
  assert.equal(resolveFileOption(["--json-out", "/tmp/out.json"], "--json-out", "data/out.json", root), "/tmp/out.json");
  assert.equal(resolveFileOption(["--json-out=out.json"], "--json-out", "data/out.json", root), resolve(root, "out.json"));
  for (const args of [["--json-out"], ["--json-out", "--"]]) {
    assert.throws(() => resolveFileOption(args, "--json-out", "data/out.json", root), /requires a path/);
  }
  assert.equal(resolveFileOption(["--json-out", "/var/tmp/outside.json"], "--json-out", "data/out.json", root), "/var/tmp/outside.json");
});

test("release-utils: assertKnownOptions accepts forms and rejects unknown", () => {
  assert.doesNotThrow(() => assertKnownOptions(["--a", "1", "--b=2", "--c"], ["--a", "--b", "--c"]));
  assert.doesNotThrow(() => assertKnownOptions([], ["--a"]));
  assert.throws(() => assertKnownOptions(["--x", "1"], ["--a"]), /Unknown option: --x/);
  assert.throws(() => assertKnownOptions(["--x=1"], ["--a"]), /Unknown option: --x=1/);
  assert.throws(() => assertKnownOptions(["--a", "--x"], ["--a"]), /Unknown option: --x/);
});

test("release-utils: listFiles/fileInventory ordering, prefix and symlink refusal", async () => {
  await withFixture("ecolab-r11-release-utils-", async (fixture) => {
    await mkdir(resolve(fixture, "a"), { recursive: true });
    await writeFile(resolve(fixture, "b.txt"), "bravo\n");
    await writeFile(resolve(fixture, "a/z.txt"), "zulu\n");
    await writeFile(resolve(fixture, "a/a.txt"), "alpha\n");
    const files = await listFiles(fixture);
    assert.deepEqual(files.map((file) => file.relativePath), ["a/a.txt", "a/z.txt", "b.txt"]);
    assert.ok(files.every((file) => !file.relativePath.includes("\\")));
    const inventory = await fileInventory(fixture, "core");
    assert.deepEqual(inventory.map((file) => file.path), ["core/a/a.txt", "core/a/z.txt", "core/b.txt"]);
    assert.deepEqual(inventory.map((file) => file.relativePath), ["a/a.txt", "a/z.txt", "b.txt"]);
    for (const file of inventory) {
      const content = await readFile(file.absolutePath);
      assert.equal(file.bytes, content.length);
      assert.equal(file.sha256, sha256(content));
    }
    await symlink("b.txt", resolve(fixture, "link"));
    await assert.rejects(listFiles(fixture), /symbolic links or special files/);
  });
});

test("release-utils: sha256 vector, slashPath and formatBytes boundaries", () => {
  assert.equal(sha256("abc"), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
  assert.equal(slashPath("a/b"), "a/b");
  const expectations = [
    [0, "0 B"],
    [1023, "1023 B"],
    [1024, "1.0 KiB"],
    [1536, "1.5 KiB"],
    [1048575, "1024.0 KiB"],
    [1048576, "1.00 MiB"],
    [1572864, "1.50 MiB"],
  ];
  for (const [bytes, expected] of expectations) assert.equal(formatBytes(bytes), expected, String(bytes));
});

test("xlsx-reader: column name/number mapping and XML entity decoding", () => {
  for (const [name, number] of [["A", 1], ["Z", 26], ["AA", 27], ["ZZ", 702], ["AAA", 703]]) {
    assert.equal(columnNameToNumber(name), number);
    assert.equal(columnNumberToName(number), name);
  }
  for (let number = 1; number <= 1000; number += 1) {
    assert.equal(columnNameToNumber(columnNumberToName(number)), number);
  }
  for (const invalid of ["", "a", "A1", "1"]) {
    assert.throws(() => columnNameToNumber(invalid), /Invalid XLSX column/);
  }
  for (const invalid of [0, -1, 1.5, Number.NaN, Number.MAX_SAFE_INTEGER + 1]) {
    assert.throws(() => columnNumberToName(invalid), /Invalid XLSX column/);
  }
  assert.equal(decodeXmlEntities("&amp;&lt;&gt;&quot;&apos;&#65;&#x42;"), `&<>"'AB`);
  assert.throws(() => decodeXmlEntities("&nbsp;"), /Invalid XLSX: unknown XML entity/);
  assert.throws(() => decodeXmlEntities("&#x110000;"), /Invalid XLSX: invalid XML character reference/);
  assert.throws(() => decodeXmlEntities("&#xD800;"), /Invalid XLSX: invalid XML character reference/);
});

test("xlsx-reader: openXlsx reads sheets, cell types, formulas and caches", () => {
  const workbook = openXlsx(xlsxBuffer());
  assert.deepEqual(workbook.sheetNames, ["Observations", "Second"]);
  assert.equal(workbook.sharedStringCount, 4);
  const sheet = workbook.getSheet("Observations");
  assert.equal(sheet.maxRow, 5);
  assert.equal(sheet.maxColumn, 9);
  assert.equal(sheet.getCell("a2").rawValue, "0.5");
  assert.equal(sheet.getValue("B2"), 1.25);
  assert.equal(sheet.getCell("B2").rawValue, "1.25");
  assert.equal(sheet.getValue("C2"), "inline");
  assert.equal(sheet.getValue("D2"), true);
  assert.equal(sheet.getCell("E2").formula, "1+1");
  assert.equal(sheet.getValue("E2"), 2);
  assert.equal(sheet.getValue("F2"), "text");
  assert.equal(sheet.getValue("G2"), "#DIV/0!");
  assert.equal(sheet.getValue("H2"), "2026-01-01");
  assert.equal(sheet.getCell("I2").value, null);
  assert.equal(sheet.getCell("Z99"), null);
  assert.equal(sheet.getValue("Z99"), null);
  assert.equal(sheet.getValue("A3"), "A & B");
  assert.equal(sheet.getValue("B3"), 0.125);
  assert.equal(workbook.getSheet("Second").getValue("A1"), "second");
  assert.equal(workbook.getSheet("Observations"), sheet);
  assert.throws(() => workbook.getSheet("Missing"), /XLSX worksheet not found/);
});

test("xlsx-reader: worksheetRecords headers, duplicate header and row skipping", () => {
  const workbook = openXlsx(xlsxBuffer());
  const sheet = workbook.getSheet("Observations");
  const records = worksheetRecords(sheet);
  assert.deepEqual(records.headers, ["time_hours", "od600", "note"]);
  assert.deepEqual(records.records.map((record) => record.rowNumber), [2, 3, 4]);
  assert.deepEqual({ ...records.records[0].values }, { time_hours: 0.5, od600: 1.25, note: "inline" });
  assert.deepEqual({ ...records.records[1].values }, { time_hours: "A & B", od600: 0.125, note: null });
  assert.deepEqual({ ...records.records[2].values }, { time_hours: "third", od600: 2, note: null });
  const secondHeader = worksheetRecords(sheet, { headerRow: 2 });
  assert.deepEqual(secondHeader.headers, ["0.5", "1.25", "inline", "true", "2", "text", "#DIV/0!", "2026-01-01"]);
  assert.deepEqual(secondHeader.records.map((record) => record.rowNumber), [3, 4]);
  const duplicateEntries = workbookEntries({
    sheetXml: `<worksheet><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>dup</t></is></c><c r="B1" t="inlineStr"><is><t>dup</t></is></c></row></sheetData></worksheet>`,
    sheetNames: ["Observations"],
  });
  duplicateEntries.set("xl/_rels/workbook.xml.rels", relationshipsXml(1));
  const duplicateWorkbook = openXlsx(xlsxBuffer(duplicateEntries));
  assert.throws(() => worksheetRecords(duplicateWorkbook.getSheet("Observations")), /Duplicate worksheet header/);
  for (const headerRow of [0, 1.5]) {
    assert.throws(() => worksheetRecords(sheet, { headerRow }), /positive safe integer/);
  }
});

test("xlsx-reader: ZIP container validation errors", () => {
  assert.throws(() => openXlsx("not a buffer"), /input is not a Buffer/);
  assert.throws(() => openXlsx(Buffer.alloc(10)), /too short/);
  assert.throws(() => openXlsx(Buffer.alloc(30)), /end-of-central-directory/);

  const multiDisk = xlsxBuffer();
  multiDisk.writeUInt16LE(1, multiDisk.length - 22 + 4);
  assert.throws(() => openXlsx(multiDisk), /multi-disk/);

  const zip64Counts = xlsxBuffer();
  const zip64End = zip64Counts.length - 22;
  zip64Counts.writeUInt16LE(0xffff, zip64End + 8);
  zip64Counts.writeUInt16LE(0xffff, zip64End + 10);
  assert.throws(() => openXlsx(zip64Counts), /ZIP64/);

  const zip64Size = xlsxBuffer();
  zip64Size.writeUInt32LE(0xffffffff, zip64Size.length - 22 + 12);
  assert.throws(() => openXlsx(zip64Size), /ZIP64/);

  assert.throws(() => openXlsx(xlsxBuffer(standardEntries(), { flags: 0x0001 })), /encrypted/);
  assert.throws(() => openXlsx(xlsxBuffer(standardEntries(), { methodOverride: 12 })), /compression method 12/);

  const badCrc = xlsxBuffer();
  const crcCentral = centralEntryOffsets(badCrc)[0];
  badCrc.writeUInt32LE((badCrc.readUInt32LE(crcCentral + 16) ^ 0xffffffff) >>> 0, crcCentral + 16);
  assert.throws(() => openXlsx(badCrc), /CRC-32/);

  const badSize = xlsxBuffer();
  const sizeCentral = centralEntryOffsets(badSize)[0];
  badSize.writeUInt32LE(badSize.readUInt32LE(sizeCentral + 24) + 1, sizeCentral + 24);
  assert.throws(() => openXlsx(badSize), /incorrect uncompressed size/);

  const missingWorkbook = standardEntries();
  missingWorkbook.delete("xl/workbook.xml");
  assert.throws(() => openXlsx(xlsxBuffer(missingWorkbook)), /required ZIP entry/);

  const badLocalSignature = xlsxBuffer();
  const signatureCentral = centralEntryOffsets(badLocalSignature)[0];
  badLocalSignature.writeUInt32LE(0, badLocalSignature.readUInt32LE(signatureCentral + 42));
  assert.throws(() => openXlsx(badLocalSignature), /invalid local-header signature/);

  const badLocalName = xlsxBuffer();
  const nameCentral = centralEntryOffsets(badLocalName)[0];
  const localOffset = badLocalName.readUInt32LE(nameCentral + 42);
  const nameLength = badLocalName.readUInt16LE(nameCentral + 28);
  badLocalName[localOffset + 30 + nameLength - 1] = 0x58;
  assert.throws(() => openXlsx(badLocalName), /inconsistent local name/);
});

test("xlsx-reader: path safety and relationship validation", () => {
  for (const [name, pattern] of [
    ["../evil", /traversing ZIP entry path/],
    ["/evil", /absolute ZIP entry path/],
    ["a\\b", /unsafe ZIP entry path/],
    ["xl/é.xml", /does not declare UTF-8/],
  ]) {
    const entries = standardEntries();
    entries.set(name, "<x/>");
    assert.throws(() => openXlsx(xlsxBuffer(entries)), pattern, name);
  }

  const duplicateBuffer = xlsxBuffer(standardEntries());
  const duplicateOffsets = centralEntryOffsets(duplicateBuffer);
  Buffer.from("xl/worksheets/sheet1.xml").copy(duplicateBuffer, duplicateOffsets[3] + 46);
  assert.throws(() => openXlsx(duplicateBuffer), /duplicate ZIP entry/);

  const withRels = (rels) => {
    const entries = standardEntries();
    entries.set("xl/_rels/workbook.xml.rels", rels);
    return xlsxBuffer(entries);
  };
  assert.throws(() => openXlsx(withRels(`<Relationships><Relationship Id="rId1" Target="worksheets/sheet1.xml"/><Relationship Id="rId1" Target="worksheets/sheet2.xml"/></Relationships>`)), /duplicate workbook relationship/);
  assert.throws(() => openXlsx(withRels(`<Relationships><Relationship Id="rId1" Target="https://example.com/x" TargetMode="External"/></Relationships>`)), /external workbook relationship/);
  assert.throws(() => openXlsx(withRels(`<Relationships><Relationship Id="rId1" Target="../../evil.xml"/></Relationships>`)), /relationship target escapes/);

  const withWorkbook = (workbookXml) => {
    const entries = standardEntries();
    entries.set("xl/workbook.xml", workbookXml);
    return xlsxBuffer(entries);
  };
  assert.throws(() => openXlsx(withWorkbook(`<workbook><sheets><sheet name="Same" sheetId="1" r:id="rId1"/><sheet name="Same" sheetId="2" r:id="rId2"/></sheets></workbook>`)), /duplicate worksheet name/);
  assert.throws(() => openXlsx(withWorkbook(`<workbook><sheets><sheet name="Observations" sheetId="1" r:id="rId9"/></sheets></workbook>`)), /missing relationship/);
  assert.throws(() => openXlsx(withWorkbook(`<workbook><sheets></sheets></workbook>`)), /no worksheets/);
});

test("xlsx-reader: cell and XML validation errors", () => {
  const sheetFailure = (sheetXml, pattern) => {
    const entries = workbookEntries({
      sheetXml,
      sharedStrings: SHARED_STRINGS,
      sheetNames: ["Observations"],
    });
    entries.set("xl/_rels/workbook.xml.rels", relationshipsXml(1));
    const workbook = openXlsx(xlsxBuffer(entries));
    assert.throws(() => workbook.getSheet("Observations"), pattern);
  };
  sheetFailure(`<worksheet><sheetData><row r="1"><c r="A1"><v>1</v></c><c r="A1"><v>2</v></c></row></sheetData></worksheet>`, /duplicate worksheet cell/);
  sheetFailure(`<worksheet><sheetData><row r="1"><c><v>1</v></c></row></sheetData></worksheet>`, /missing its reference/);
  sheetFailure(`<worksheet><sheetData><row r="1"><c r="A0"><v>1</v></c></row></sheetData></worksheet>`, /invalid worksheet cell reference/);
  sheetFailure(`<worksheet><sheetData><row r="1"><c r="A1" t="s"><v>9</v></c></row></sheetData></worksheet>`, /references missing string/);
  sheetFailure(`<worksheet><sheetData><row r="1"><c r="A1" t="s"><v>01</v></c></row></sheetData></worksheet>`, /invalid index/);
  sheetFailure(`<worksheet><sheetData><row r="1"><c r="A1" t="b"><v>2</v></c></row></sheetData></worksheet>`, /must contain 0 or 1/);
  sheetFailure(`<worksheet><sheetData><row r="1"><c r="A1"><v>abc</v></c></row></sheetData></worksheet>`, /not finite/);
  sheetFailure(`<worksheet><sheetData><row r="1"><c r="A1" t="zz"><v>1</v></c></row></sheetData></worksheet>`, /unsupported type/);
  sheetFailure(`<worksheet><sheetData><row r="1"><c r="A1" r="A2"><v>1</v></c></row></sheetData></worksheet>`, /duplicate XML attribute/);
  sheetFailure(`<worksheet><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>a&nbsp;b</t></is></c></row></sheetData></worksheet>`, /unknown XML entity/);
});

test("check-version: invalid semver, missing literal, wrong version and model drift", async () => {
  await withFixture("ecolab-r11-check-version-", async (fixture) => {
    await copyInto(fixture, [
      "package.json",
      "scripts/check-version.js",
      "src/app/version.js",
      "src/analysis/version.js",
      "src/model/version.js",
      "data/registry/model-definitions.json",
    ]);
    const packagePath = resolve(fixture, "package.json");
    const appVersionPath = resolve(fixture, "src/app/version.js");
    const modelPath = resolve(fixture, "data/registry/model-definitions.json");
    const originals = await Promise.all([packagePath, appVersionPath, modelPath].map((path) => readFile(path, "utf8")));
    const restore = () => Promise.all([packagePath, appVersionPath, modelPath].map((path, index) => writeFile(path, originals[index])));
    const run = () => execute(nodePath, ["scripts/check-version.js"], { cwd: fixture, timeout: 30_000 });

    try {
      const packageJson = JSON.parse(originals[0]);
      const currentVersion = packageJson.version;
      const nonLiteralVersion = `[${currentVersion.split(".").map((part) => `"${part}"`).join(", ")}].join(".")`;
      packageJson.version = "6.2";
      await writeFile(packagePath, `${JSON.stringify(packageJson, null, 2)}\n`);
      await assert.rejects(run(), /valid semantic version/);
      await restore();

      await writeFile(appVersionPath, originals[1].replace(`"${currentVersion}"`, nonLiteralVersion));
      await assert.rejects(run(), /literal APPLICATION_VERSION/);
      await restore();

      packageJson.version = "6.2.1";
      await writeFile(packagePath, `${JSON.stringify(packageJson, null, 2)}\n`);
      await writeFile(appVersionPath, originals[1].replace(`"${currentVersion}"`, '"6.2.1"'));
      await assert.rejects(run(), /requires application version 6\.2\.2/);
      await restore();

      const modelDefinitions = JSON.parse(originals[2]);
      const teachingModel = modelDefinitions.records.find(({ id }) => id === "ecolab.single-population.regoes-logistic");
      teachingModel.implementationId = "other-implementation";
      await writeFile(modelPath, `${JSON.stringify(modelDefinitions, null, 2)}\n`);
      await assert.rejects(run(), /teaching model must remain/);
      await restore();

      const renamedModel = JSON.parse(originals[2]);
      renamedModel.records.find(({ id }) => id === "ecolab.single-population.regoes-logistic").id = "ecolab.other";
      await writeFile(modelPath, `${JSON.stringify(renamedModel, null, 2)}\n`);
      await assert.rejects(run(), /teaching model must remain/);
    } finally {
      await restore();
    }
  });
});

test("audit-release CLI: unknown option, missing value, root guard and missing dirs", async () => {
  await withFixture("ecolab-r11-audit-cli-", async (fixture) => {
    const script = resolve(rootPath, "scripts/audit-release.js");
    const run = (args) => execute(nodePath, [script, ...args], {
      cwd: rootPath,
      timeout: 60_000,
      maxBuffer: 4 * 1024 * 1024,
    });
    await assert.rejects(run(["--unknown", "1"]), /Unknown option/);
    await assert.rejects(run(["--core-dir"]), /requires a path/);
    await assert.rejects(run(["--core-dir", "."]), /must not resolve to the project root/);
    await assert.rejects(run(["--core-dir", ".."]), /must not resolve to the project root/);
    const absent = resolve(fixture, "absent");
    const existing = resolve(fixture, "existing");
    await mkdir(existing);
    await assert.rejects(run(["--core-dir", absent, "--web-dir", absent]), /release directory is missing/);
    await assert.rejects(run(["--core-dir", absent, "--web-dir", existing]), /Core release directory is missing/);
  });
});

test("audit-release: fake minimal tree with wrong built version fails before replay", async () => {
  await withFixture("ecolab-r11-audit-version-", async (fixture) => {
    const core = resolve(fixture, "core");
    const web = resolve(fixture, "web");
    const manifest = resolve(fixture, "release-manifest.sha256");
    await mkdir(core, { recursive: true });
    await mkdir(resolve(web, "src/app/workers"), { recursive: true });
    await writeFile(resolve(core, "package.json"), `${JSON.stringify({ name: "@ecolab/scientific-core", version: "6.2.1", type: "module" })}\n`);
    await writeFile(resolve(core, "model.js"), "export const model = true;\n");
    await writeFile(resolve(core, "analysis.js"), "export const analysis = true;\n");
    await writeFile(resolve(web, "package.json"), '{"type":"module"}\n');
    await writeFile(resolve(web, "index.html"), "<!doctype html><title>web</title>\n");
    await writeFile(resolve(web, "_headers"), "Content-Security-Policy: default-src 'self'\n");
    await writeFile(resolve(web, "src/app/version.js"), 'export const APPLICATION_VERSION = "6.2.0";\n');
    await writeFile(resolve(web, "src/app/workers/analysis-worker.js"), "export {};\n");
    await assert.rejects(execute(nodePath, [
      resolve(rootPath, "scripts/audit-release.js"),
      "--core-dir", core,
      "--web-dir", web,
      "--manifest-out", manifest,
    ], { cwd: rootPath, timeout: 60_000, maxBuffer: 4 * 1024 * 1024 }), /Built application version differs from package\.json/);
    await missing(manifest);
  });
});

test("clean-dist: a symlink named dist is replaced by a real directory, target survives", async () => {
  await withFixture("ecolab-r11-clean-dist-", async (fixture) => {
    await mkdir(resolve(fixture, "scripts"), { recursive: true });
    await mkdir(resolve(fixture, "target"), { recursive: true });
    await writeFile(resolve(fixture, "package.json"), '{"type":"module"}\n');
    await cp(resolve(rootPath, "scripts/clean-dist.js"), resolve(fixture, "scripts/clean-dist.js"));
    await writeFile(resolve(fixture, "target/keep.txt"), "keep\n");
    await symlink(resolve(fixture, "target"), resolve(fixture, "dist"));
    const { stdout } = await execute(nodePath, [resolve(fixture, "scripts/clean-dist.js")], { cwd: fixture, timeout: 30_000 });
    assert.match(stdout, /Cleaned dist\//);
    const distStat = await lstat(resolve(fixture, "dist"));
    assert.equal(distStat.isDirectory(), true);
    assert.equal(distStat.isSymbolicLink(), false);
    assert.equal(await readFile(resolve(fixture, "target/keep.txt"), "utf8"), "keep\n");
  });
});

test("check-syntax: fixture tree counts .js, reports invalid file and exits 1", async () => {
  await withFixture("ecolab-r11-check-syntax-", async (fixture) => {
    await mkdir(resolve(fixture, "tools"), { recursive: true });
    await mkdir(resolve(fixture, "bin"), { recursive: true });
    await mkdir(resolve(fixture, "src/nested"), { recursive: true });
    await mkdir(resolve(fixture, "scripts"), { recursive: true });
    await writeFile(resolve(fixture, "package.json"), '{"type":"module"}\n');
    await cp(resolve(rootPath, "scripts/check-syntax.js"), resolve(fixture, "tools/check-syntax.js"));
    await writeFile(resolve(fixture, "bin/a.js"), "const a = 1;\n");
    await writeFile(resolve(fixture, "src/b.js"), "const b = 2;\n");
    await writeFile(resolve(fixture, "src/nested/d.js"), "const d = 3;\n");
    await writeFile(resolve(fixture, "src/notes.txt"), "not javascript\n");
    const script = resolve(fixture, "tools/check-syntax.js");
    const { stdout } = await execute(nodePath, [script], { cwd: fixture, timeout: 60_000 });
    assert.match(stdout, /Syntax check passed for 3 JavaScript files\./);
    await writeFile(resolve(fixture, "src/bad.js"), "const = ;\n");
    const error = await runNodeFailure([script], { cwd: fixture, timeout: 60_000 });
    assert.equal(error.code, 1);
    assert.match(error.stderr, /src\/bad\.js/);
  });
});

test("licence-deadline: boundary days, threshold variants, time-of-day and CLI guards", async () => {
  const today = new Date("2026-12-11T00:00:00Z");
  const sameDay = evaluateDeadline({ dueDate: "2026-12-11" }, today);
  assert.equal(sameDay.remaining, 0);
  assert.equal(sameDay.warned, true);
  assert.match(sameDay.lines.join(" "), /0 day\(s\) remaining/);

  const zeroThresholdToday = evaluateDeadline({ dueDate: "2026-12-11", reminderDaysBefore: 0 }, today);
  assert.equal(zeroThresholdToday.warned, true);
  const zeroThresholdTomorrow = evaluateDeadline({ dueDate: "2026-12-12", reminderDaysBefore: 0 }, today);
  assert.equal(zeroThresholdTomorrow.remaining, 1);
  assert.equal(zeroThresholdTomorrow.warned, false);

  const negativeThreshold = evaluateDeadline({ dueDate: "2026-12-11", reminderDaysBefore: -1 }, today);
  assert.equal(negativeThreshold.warned, false);
  assert.doesNotMatch(negativeThreshold.lines.join(" "), /WARNING/);

  const nullThresholdInside = evaluateDeadline({ dueDate: "2026-12-16", reminderDaysBefore: null }, today);
  assert.equal(nullThresholdInside.remaining, 5);
  assert.equal(nullThresholdInside.warned, true);
  const nullThresholdOutside = evaluateDeadline({ dueDate: "2026-12-19", reminderDaysBefore: null }, today);
  assert.equal(nullThresholdOutside.remaining, 8);
  assert.equal(nullThresholdOutside.warned, false);

  const lateToday = evaluateDeadline({ dueDate: "2026-12-12" }, new Date("2026-12-11T23:00:00Z"));
  assert.equal(lateToday.remaining, 0);
  assert.equal(lateToday.warned, true);

  await withFixture("ecolab-r11-licence-deadline-", async (fixture) => {
    await copyInto(fixture, ["scripts/licence-deadline.js", "data/derived/licence-deadline.json"]);
    await writeFile(resolve(fixture, "package.json"), '{"type":"module"}\n');
    const script = "scripts/licence-deadline.js";
    const status = await execute(nodePath, [script], { cwd: fixture, timeout: 30_000 });
    assert.match(status.stdout, /not scheduled/);
    const snapshot = await execute(nodePath, [script, "--snapshot"], { cwd: fixture, timeout: 30_000 });
    assert.match(snapshot.stdout, /refusing to snapshot/);
    await missing(resolve(fixture, "docs/provenance"));
  });
});

test("serve-static: extra MIME types, query, encoded space, dir without index, HEAD 404", async () => {
  await withFixture("ecolab-r11-serve-static-", async (fixture) => {
    const site = resolve(fixture, "site");
    await mkdir(resolve(site, "empty"), { recursive: true });
    await writeFile(resolve(site, "app.js"), "console.log('app');\n");
    await writeFile(resolve(site, "data.csv"), "a,b\n1,2\n");
    await writeFile(resolve(site, "image.svg"), "<svg xmlns=\"http://www.w3.org/2000/svg\"></svg>\n");
    await writeFile(resolve(site, "a b.txt"), "spaced\n");
    const { base, child } = await startStaticServer(site);
    try {
      const script = await fetch(`${base}/app.js?x=1`);
      assert.equal(script.status, 200);
      assert.equal(script.headers.get("content-type"), "text/javascript; charset=utf-8");
      assert.equal(await script.text(), "console.log('app');\n");

      const csv = await fetch(`${base}/data.csv`);
      assert.equal(csv.status, 200);
      assert.equal(csv.headers.get("content-type"), "text/csv; charset=utf-8");
      await csv.arrayBuffer();

      const svg = await fetch(`${base}/image.svg`);
      assert.equal(svg.status, 200);
      assert.equal(svg.headers.get("content-type"), "image/svg+xml; charset=utf-8");
      await svg.arrayBuffer();

      const spaced = await fetch(`${base}/a%20b.txt`);
      assert.equal(spaced.status, 200);
      assert.equal(await spaced.text(), "spaced\n");

      const directory = await fetch(`${base}/empty/`);
      assert.equal(directory.status, 404);
      assert.equal(await directory.text(), "Not found");

      const headMissing = await fetch(`${base}/absent`, { method: "HEAD" });
      assert.equal(headMissing.status, 404);
      await headMissing.arrayBuffer();
    } finally {
      await new Promise((resolveExit) => {
        if (child.exitCode !== null || child.signalCode !== null) {
          resolveExit();
          return;
        }
        child.once("exit", resolveExit);
        child.kill("SIGTERM");
      });
    }
  });
});

test("generate-example-research: directory destination and malformed values rejected pre-compute", async () => {
  await withFixture("ecolab-r11-generate-example-", async (fixture) => {
    const outputDirectory = resolve(fixture, "out");
    await mkdir(outputDirectory);
    const script = resolve(rootPath, "scripts/generate-example-research.js");
    const run = (args) => execute(nodePath, [script, ...args], {
      cwd: fixture,
      timeout: 60_000,
      maxBuffer: 4 * 1024 * 1024,
    });
    await assert.rejects(run(["--json-out", outputDirectory]), /Output destinations must be files/);
    await assert.rejects(run(["--json-out", "--markdown-out", "x"]), /requires a path/);
    await assert.rejects(run(["--json-out", "   "]), /requires a path/);
    assert.deepEqual(await readdir(outputDirectory), []);
    assert.deepEqual(await readdir(fixture), ["out"]);
  });
});

test("claims-ledger fixture: checkClaims failures and checkDocs warnings", async () => {
  await withFixture("ecolab-r11-claims-ledger-check-", async (fixture) => {
    await mkdir(resolve(fixture, "scripts/benchmarks"), { recursive: true });
    await mkdir(resolve(fixture, "data/derived"), { recursive: true });
    await mkdir(resolve(fixture, "validation/results"), { recursive: true });
    await mkdir(resolve(fixture, "docs"), { recursive: true });
    await writeFile(resolve(fixture, "package.json"), '{"type":"module"}\n');
    await cp(resolve(rootPath, "scripts/benchmarks/claims-ledger.js"), resolve(fixture, "scripts/benchmarks/claims-ledger.js"));
    const ledger = {
      kind: "ecolab.claims-ledger",
      schemaVersion: "1.0.0",
      conventions: { status: { verified: "verified", superseded: "superseded", unreproduced: "unreproduced", mislabeled: "mislabeled" } },
      watchlist: [],
      claims: [
        { id: "dup-claim", display: "dup", value: 1, status: "unverified" },
        { id: "dup-claim", display: "dup", value: 1, status: "unverified" },
        { id: "no-such-check", display: "none", value: 1, status: "verified" },
        { id: "external-band-coverage", display: "0.5", value: 0.5, status: "verified" },
        { id: "psi-n0-correlation", display: "correlation", value: [1], status: "unreproduced" },
        { id: "cond00007-round-psi", display: "0.12346", value: [0.12346], status: "verified" },
        { id: "read-noise-upper", display: "0.01-0.05", value: { lower: 0.01, upper: 0.05 }, status: "verified" },
        { id: "old-number", display: "0.002475", value: 0.002475, status: "superseded" },
      ],
    };
    await writeFile(resolve(fixture, "data/derived/claims-ledger.json"), `${JSON.stringify(ledger, null, 2)}\n`);
    await writeFile(resolve(fixture, "data/derived/external-model-test.json"), `${JSON.stringify({ sameLaboratoryNewConditions: { bandCoverage: { covered: 1, curves: 4 } } })}\n`);
    await writeFile(resolve(fixture, "data/derived/accuracy-sigma-audit.json"), `${JSON.stringify({
      datasets: {
        "figshare-cond00007-cross-round-v1": {
          perCurve: [
            { psiMax: 1, log10InitialFraction: 1 },
            { psiMax: 2, log10InitialFraction: 2 },
            { psiMax: 3, log10InitialFraction: 3 },
          ],
        },
      },
      summary: { readNoiseLowerBound: 0.01, readNoiseUpperBound: 0.05 },
    })}\n`);
    await writeFile(resolve(fixture, "validation/results/batch.json"), `${JSON.stringify({ rounds: { R01: { psi: { mean: 0.123456 } } } })}\n`);
    await writeFile(resolve(fixture, "docs/a.md"), "The old value 0.002475 was quoted here.\n");
    await writeFile(resolve(fixture, "docs/b.md"), "勘误：0.002475 已废弃。\n");
    for (const readme of ["README.md", "README.en.md", "README.ja.md"]) {
      await writeFile(resolve(fixture, readme), "# Fixture\n");
    }
    const error = await runNodeFailure(["scripts/benchmarks/claims-ledger.js", "--check"], { cwd: fixture, timeout: 30_000 });
    assert.equal(error.code, 1);
    for (const expected of [
      "duplicate id",
      "marked verified but has no executable check",
      "ledger says 0.5, derivation gives 0.25",
      "status is unreproduced but the check now reproduces it",
    ]) {
      assert.ok(error.stderr.includes(expected), `stderr missing ${expected}`);
    }
    assert.match(error.stdout, /warning: docs\/a\.md quotes \/.*0\\\.002475/);
    assert.doesNotMatch(error.stdout, /docs\/b\.md/);
    assert.equal(error.stdout.trim().split("\n").length, 1);
  });
});

test("claims-ledger fixture: --write renders markdown and exits 0 on clean ledger", async () => {
  await withFixture("ecolab-r11-claims-ledger-write-", async (fixture) => {
    await mkdir(resolve(fixture, "scripts/benchmarks"), { recursive: true });
    await mkdir(resolve(fixture, "data/derived"), { recursive: true });
    await mkdir(resolve(fixture, "docs"), { recursive: true });
    await writeFile(resolve(fixture, "package.json"), '{"type":"module"}\n');
    await cp(resolve(rootPath, "scripts/benchmarks/claims-ledger.js"), resolve(fixture, "scripts/benchmarks/claims-ledger.js"));
    const ledger = {
      kind: "ecolab.claims-ledger",
      schemaVersion: "1.0.0",
      conventions: { status: { verified: "a committed derivation reproduces the value", superseded: "the value is real but no longer the answer" } },
      watchlist: [],
      claims: [],
    };
    await writeFile(resolve(fixture, "data/derived/claims-ledger.json"), `${JSON.stringify(ledger, null, 2)}\n`);
    for (const readme of ["README.md", "README.en.md", "README.ja.md"]) {
      await writeFile(resolve(fixture, readme), "# Fixture\n");
    }
    const { stdout } = await execute(nodePath, ["scripts/benchmarks/claims-ledger.js", "--write"], { cwd: fixture, timeout: 30_000 });
    assert.match(stdout, /wrote docs\/claims-ledger\.md/);
    const markdown = await readFile(resolve(fixture, "docs/claims-ledger.md"), "utf8");
    for (const expected of ["不要手改", "## 台账", "## 状态说明", "## 未进台账的数字"]) {
      assert.ok(markdown.includes(expected), `markdown missing ${expected}`);
    }
  });
});

test("build-core: invalid package version and --out-dir guards fail before copying", async () => {
  await withFixture("ecolab-r11-build-core-", async (fixture) => {
    await copyInto(fixture, ["scripts/build-core.js", "scripts/lib/release-utils.js"]);
    await writeFile(resolve(fixture, "package.json"), `${JSON.stringify({ name: "fixture", version: "bad", type: "module" })}\n`);
    const script = resolve(fixture, "scripts/build-core.js");
    const run = (args) => execute(nodePath, [script, ...args], { cwd: fixture, timeout: 30_000 });
    await assert.rejects(run(["--out-dir", "."]), /must not resolve to the project root/);
    await assert.rejects(run(["--out-dir"]), /requires a path/);
    await assert.rejects(run(["--out-dir", "out"]), /valid semantic version/);
    await missing(resolve(fixture, "out"));
  });
});
