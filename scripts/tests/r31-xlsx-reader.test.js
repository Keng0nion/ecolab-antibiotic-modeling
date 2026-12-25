import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { buildXlsx, workbookEntries } from "../../src/app/tests/xlsx-fixture.js";
import { openXlsx, readXlsx, worksheetRecords } from "../lib/xlsx-reader.js";

const SHEET_XML = `<?xml version="1.0" encoding="UTF-8"?><worksheet><sheetData>`
  + `<row r="1"><c r="A1" t="inlineStr"><is><t>name</t></is></c><c r="B1" t="inlineStr"><is><t>value</t></is></c></row>`
  + `<row r="2"><c r="A2" t="inlineStr"><is><t>alpha</t></is></c><c r="B2"><v>1.5</v></c></row>`
  + `</sheetData></worksheet>`;
const SECOND_SHEET_XML = `<?xml version="1.0"?><worksheet><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>second</t></is></c></row></sheetData></worksheet>`;

function relationshipsXml(count = 2) {
  const relationships = Array.from({ length: count }, (_, index) =>
    `<Relationship Id="rId${index + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${index + 1}.xml"/>`).join("");
  return `<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${relationships}</Relationships>`;
}

function standardEntries() {
  const entries = workbookEntries({
    sheetXml: SHEET_XML,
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

test("r31 xlsx-reader: readXlsx accepts a Buffer and a file path", async () => {
  const buffer = xlsxBuffer();
  const fromBuffer = await readXlsx(buffer);
  assert.deepEqual(fromBuffer.sheetNames, ["Observations", "Second"]);
  assert.equal(fromBuffer.getSheet("Observations").getValue("B2"), 1.5);
  const directory = await mkdtemp(resolve(tmpdir(), "ecolab-r31-xlsx-"));
  try {
    const filePath = join(directory, "workbook.xlsx");
    await writeFile(filePath, buffer);
    const fromPath = await readXlsx(filePath);
    assert.deepEqual(fromPath.sheetNames, ["Observations", "Second"]);
    assert.equal(fromPath.getSheet("Second").getValue("A1"), "second");
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test("r31 xlsx-reader: deflate entries inflate and corrupt deflate data is rejected", () => {
  const deflated = xlsxBuffer(standardEntries(), { deflate: true });
  const workbook = openXlsx(deflated);
  assert.equal(workbook.getSheet("Observations").getValue("B2"), 1.5);
  const corrupted = Buffer.from(deflated);
  const nameLength = corrupted.readUInt16LE(26);
  corrupted[30 + nameLength] = 0xff;
  corrupted[30 + nameLength + 1] = 0xff;
  assert.throws(() => openXlsx(corrupted), /could not be inflated/);
});

test("r31 xlsx-reader: ZIP container bounds, signatures and entry limits are enforced", () => {
  const centralOffset = (buffer) => buffer.readUInt32LE(buffer.length - 22 + 16);
  const endOffset = (buffer) => buffer.length - 22;

  const outside = xlsxBuffer();
  outside.writeUInt32LE(outside.length, endOffset(outside) + 16);
  assert.throws(() => openXlsx(outside), /ZIP central directory is outside the file bounds/);

  const trailing = Buffer.concat([xlsxBuffer(), Buffer.from([0])]);
  assert.throws(() => openXlsx(trailing), /end-of-central-directory record was not found/);

  const bounds = xlsxBuffer();
  bounds.writeUInt32LE(bounds.readUInt32LE(endOffset(bounds) + 12) - 1, endOffset(bounds) + 12);
  assert.throws(() => openXlsx(bounds), /central-directory bounds do not meet the end record/);

  const signature = xlsxBuffer();
  signature.writeUInt32LE(0, centralOffset(signature));
  assert.throws(() => openXlsx(signature), /central-directory entry 1 has an invalid signature/);

  const diskStart = xlsxBuffer();
  diskStart.writeUInt16LE(1, centralEntryOffsets(diskStart)[0] + 34);
  assert.throws(() => openXlsx(diskStart), /multi-disk ZIP entries are not supported/);

  for (const field of [20, 24, 42]) {
    const zip64 = xlsxBuffer();
    zip64.writeUInt32LE(0xffffffff, centralEntryOffsets(zip64)[0] + field);
    assert.throws(() => openXlsx(zip64), /ZIP64 entries are not supported/, `field ${field}`);
  }

  const tooLarge = xlsxBuffer();
  tooLarge.writeUInt32LE(256 * 1024 * 1024 + 1, centralEntryOffsets(tooLarge)[0] + 24);
  assert.throws(() => openXlsx(tooLarge), /an entry exceeds the 268435456-byte safety limit/);

  const tooMuch = xlsxBuffer();
  for (const offset of centralEntryOffsets(tooMuch).slice(0, 3)) {
    tooMuch.writeUInt32LE(200 * 1024 * 1024, offset + 24);
  }
  assert.throws(() => openXlsx(tooMuch), /entries exceed the 536870912-byte safety limit/);

  const countMismatch = xlsxBuffer();
  countMismatch.writeUInt16LE(1, endOffset(countMismatch) + 8);
  countMismatch.writeUInt16LE(1, endOffset(countMismatch) + 10);
  assert.throws(() => openXlsx(countMismatch), /central-directory entry count does not match its declared size/);
});

test("r31 xlsx-reader: non-canonical ZIP entry names are rejected", () => {
  for (const name of [".", "a//b", "./a"]) {
    const entries = standardEntries();
    entries.set(name, "<x/>");
    assert.throws(() => openXlsx(xlsxBuffer(entries)), /non-canonical ZIP entry path/, name);
  }
});

test("r31 xlsx-reader: cached entry content is reused across sheets", () => {
  const entries = new Map();
  entries.set("xl/workbook.xml", `<?xml version="1.0"?><workbook><sheets>`
    + `<sheet name="First" sheetId="1" r:id="rId1"/><sheet name="Second" sheetId="2" r:id="rId1"/>`
    + `</sheets></workbook>`);
  entries.set("xl/_rels/workbook.xml.rels", relationshipsXml(1));
  entries.set("xl/worksheets/sheet1.xml", `<worksheet><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>cached</t></is></c></row></sheetData></worksheet>`);
  const workbook = openXlsx(xlsxBuffer(entries));
  assert.equal(workbook.getSheet("First").getValue("A1"), "cached");
  assert.equal(workbook.getSheet("Second").getValue("A1"), "cached");
});

test("r31 xlsx-reader: local headers must agree with the central directory", () => {
  const buffer = xlsxBuffer(standardEntries(), { deflate: true });
  buffer.writeUInt16LE(0, 8);
  assert.throws(() => openXlsx(buffer), /inconsistent local and central headers/);
});

test("r31 xlsx-reader: single-quoted XML attributes and absolute relationship targets are accepted", () => {
  const entries = new Map();
  entries.set("xl/workbook.xml", `<?xml version="1.0"?><workbook><sheets>`
    + `<sheet name='Observations' sheetId='1' r:id='rId1'/></sheets></workbook>`);
  entries.set("xl/_rels/workbook.xml.rels", `<?xml version="1.0"?><Relationships>`
    + `<Relationship Id='rId1' Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet' Target='/xl/worksheets/sheet1.xml'/>`
    + `</Relationships>`);
  entries.set("xl/worksheets/sheet1.xml", `<worksheet><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>single</t></is></c></row></sheetData></worksheet>`);
  const workbook = openXlsx(xlsxBuffer(entries));
  assert.equal(workbook.getSheet("Observations").getValue("A1"), "single");
});

test("r31 xlsx-reader: relationship and worksheet metadata are validated", () => {
  const withRels = (rels) => {
    const entries = standardEntries();
    entries.set("xl/_rels/workbook.xml.rels", rels);
    return xlsxBuffer(entries);
  };
  assert.throws(
    () => openXlsx(withRels(`<Relationships><Relationship Id="rId1" Target="worksheets\\sheet1.xml"/></Relationships>`)),
    /unsafe relationship target/,
  );
  assert.throws(
    () => openXlsx(withRels(`<Relationships><Relationship Target="worksheets/sheet1.xml"/></Relationships>`)),
    /a workbook relationship is missing Id or Target/,
  );
  const withWorkbook = (workbookXml) => {
    const entries = standardEntries();
    entries.set("xl/workbook.xml", workbookXml);
    return xlsxBuffer(entries);
  };
  assert.throws(
    () => openXlsx(withWorkbook(`<workbook><sheets><sheet name="Observations" sheetId="1"/></sheets></workbook>`)),
    /a workbook sheet is missing name or r:id/,
  );
});

test("r31 xlsx-reader: worksheet row numbers must be safe integers", () => {
  const entries = workbookEntries({
    sheetXml: `<worksheet><sheetData><row r="1"><c r="A9007199254740992"><v>1</v></c></row></sheetData></worksheet>`,
    sheetNames: ["Observations"],
  });
  entries.set("xl/_rels/workbook.xml.rels", relationshipsXml(1));
  const workbook = openXlsx(xlsxBuffer(entries));
  assert.throws(() => workbook.getSheet("Observations"), /worksheet row is not a safe integer/);
});

test("r31 xlsx-reader: worksheetRecords handles a header row beyond the sheet", () => {
  const workbook = openXlsx(xlsxBuffer());
  const sheet = workbook.getSheet("Observations");
  const records = worksheetRecords(sheet, { headerRow: 99 });
  assert.deepEqual(records.headers, []);
  assert.deepEqual(records.records, []);
});
