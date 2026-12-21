import test from "node:test";
import assert from "node:assert/strict";
import { inflateRawSync } from "node:zlib";
import { rowsToCsv, xlsxToCsv } from "../research/xlsx-import.js";
import { buildXlsx, columnLetters, workbookEntries } from "./xlsx-fixture.js";

const SHEET = `<?xml version="1.0" encoding="UTF-8"?><worksheet><sheetData>`
  + `<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>`
  + `<row r="2"><c r="A2"><v>0.5</v></c><c r="C2" t="inlineStr"><is><t>inline</t></is></c></row>`
  + `<row r="3"><c r="A3" t="s"><v>2</v></c><c r="B3"><v>0.125</v></c></row>`
  + `</sheetData></worksheet>`;

function standardWorkbook(options = {}) {
  return workbookEntries({
    sheetXml: SHEET,
    sharedStrings: ["time_hours", "od600", "A &amp; B"],
    sheetNames: ["Observations", "Ignored"],
    extraSheets: { ignored: `<?xml version="1.0"?><worksheet><sheetData><row r="1"><c r="A1"><v>999</v></c></row></sheetData></worksheet>` },
    ...options,
  });
}

function firstCentralEntryOffset(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  for (let offset = 0; offset + 4 <= bytes.byteLength; offset += 1) {
    if (view.getUint32(offset, true) === 0x02014b50) return offset;
  }
  return -1;
}

/** Every central-directory entry offset, in file order. */
function centralEntryOffsets(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const end = bytes.byteLength - 22;
  const count = view.getUint16(end + 10, true);
  const start = view.getUint32(end + 16, true);
  const offsets = [];
  let offset = start;
  for (let index = 0; index < count; index += 1) {
    offsets.push(offset);
    const nameLength = view.getUint16(offset + 28, true);
    const extraLength = view.getUint16(offset + 30, true);
    const commentLength = view.getUint16(offset + 32, true);
    offset += 46 + nameLength + extraLength + commentLength;
  }
  return offsets;
}

/** Clone the bytes so each case can patch an independent copy. */
function patchable(bytes) {
  const copy = Uint8Array.from(bytes);
  return { bytes: copy, view: new DataView(copy.buffer, copy.byteOffset, copy.byteLength) };
}

test("xlsxToCsv converts shared strings, inline strings, numbers, entities and sparse cells", async () => {
  const converted = await xlsxToCsv(buildXlsx(standardWorkbook()), { inflateRaw: null });
  assert.equal(converted.csv, [
    "time_hours,od600,",
    "0.5,,inline",
    "A & B,0.125,",
  ].join("\r\n"));
  assert.equal(converted.worksheetName, "Observations");
  assert.equal(converted.worksheetCount, 2);
  assert.equal(converted.rowCount, 3);
  assert.equal(converted.columnCount, 3);
});

test("rows are padded to a rectangle so the strict CSV importer sees one column count", async () => {
  const cells = `<c r="A1" t="inlineStr"><is><t>a</t></is></c><c r="${columnLetters(26)}3"><v>1</v></c>`;
  const converted = await xlsxToCsv(buildXlsx(workbookEntries({
    sheetXml: `<worksheet><sheetData><row r="1">${cells}</row><row r="2"><c r="A2"><v>2</v></c></row></sheetData></worksheet>`,
  })), { inflateRaw: null });
  const rows = converted.csv.split("\r\n");
  assert.equal(converted.columnCount, 27);
  assert.ok(rows.every((row) => row.split(",").length === 27));
  assert.match(rows[0], /^a,{26}$/u);
  assert.match(rows[1], /^2,{26}$/u);
});

test("deflated entries inflate to the same CSV as stored entries", async () => {
  const stored = await xlsxToCsv(buildXlsx(standardWorkbook()), { inflateRaw: null });
  const deflated = await xlsxToCsv(buildXlsx(standardWorkbook(), { deflate: true }), { inflateRaw: inflateRawSync });
  assert.deepEqual(deflated, stored);
});

test("the default inflater handles deflated workbooks without injection", async () => {
  const converted = await xlsxToCsv(buildXlsx(standardWorkbook(), { deflate: true }));
  assert.match(converted.csv, /^time_hours,od600,/u);
});

test("rowsToCsv quotes separators, quotes and newlines", () => {
  assert.equal(rowsToCsv([["a,b", 'say "hi"', "line\nbreak"]]), '"a,b","say ""hi""","line\nbreak"');
});

test("non-ZIP input is rejected with a stable code", async () => {
  await assert.rejects(xlsxToCsv(new Uint8Array([1, 2, 3, 4])), (error) => error.code === "XLSX_NOT_ZIP");
});

test("encrypted workbooks are rejected", async () => {
  const bytes = buildXlsx(standardWorkbook(), { flags: 0x0001 });
  await assert.rejects(xlsxToCsv(bytes, { inflateRaw: null }), (error) => error.code === "XLSX_ENCRYPTED");
});

test("unsupported compression methods are rejected", async () => {
  const bytes = buildXlsx(standardWorkbook(), { methodOverride: 12 });
  await assert.rejects(xlsxToCsv(bytes, { inflateRaw: null }), (error) => error.code === "XLSX_COMPRESSION");
});

test("unsafe entry names are rejected", async () => {
  const entries = standardWorkbook();
  entries.set("../evil.xml", "<x/>");
  await assert.rejects(xlsxToCsv(buildXlsx(entries), { inflateRaw: null }), (error) => error.code === "XLSX_UNSAFE_PATH");
});

test("ZIP64 markers are rejected instead of being misread", async () => {
  const bytes = buildXlsx(standardWorkbook());
  const patched = Uint8Array.from(bytes);
  new DataView(patched.buffer).setUint16(patched.length - 22 + 10, 0xffff, true);
  await assert.rejects(xlsxToCsv(patched, { inflateRaw: null }), (error) => error.code === "XLSX_ZIP64");
});

test("worksheets wider than the import grid are rejected", async () => {
  const cells = Array.from({ length: 257 }, (_, index) => `<c r="${columnLetters(index)}1"><v>${index}</v></c>`).join("");
  const bytes = buildXlsx(workbookEntries({ sheetXml: `<worksheet><sheetData><row r="1">${cells}</row></sheetData></worksheet>` }));
  await assert.rejects(xlsxToCsv(bytes, { inflateRaw: null }), (error) => error.code === "XLSX_TOO_WIDE");
});

test("workbooks without a worksheet are rejected", async () => {
  const entries = new Map([["xl/workbook.xml", "<workbook><sheets/></workbook>"]]);
  await assert.rejects(xlsxToCsv(buildXlsx(entries), { inflateRaw: null }), (error) => error.code === "XLSX_NO_WORKSHEET");
});

test("an empty worksheet is rejected", async () => {
  const bytes = buildXlsx(workbookEntries({ sheetXml: "<worksheet><sheetData></sheetData></worksheet>" }));
  await assert.rejects(xlsxToCsv(bytes, { inflateRaw: null }), (error) => error.code === "XLSX_EMPTY");
});

test("a deflated entry whose declared size disagrees with its payload is rejected", async () => {
  const bytes = buildXlsx(standardWorkbook(), { deflate: true });
  const patched = Uint8Array.from(bytes);
  const central = firstCentralEntryOffset(patched);
  assert.ok(central > 0);
  // Claim one compressed byte while the payload is longer: the inflated length
  // then cannot match the declared uncompressed size.
  new DataView(patched.buffer).setUint32(central + 20, 1, true);
  await assert.rejects(
    xlsxToCsv(patched, { inflateRaw: inflateRawSync }),
    (error) => ["XLSX_CORRUPT", "XLSX_TRUNCATED"].includes(error.code),
  );
});

// --- Error-code and message contract -------------------------------------
//
// The codes below are the import path's stable user-facing contract: the
// controller surfaces them to the research workspace, so a rename or a
// swallowed branch is a behaviour change, not an internal refactor. Each case
// asserts both the code and the message text.

async function rejectsWith(bytes, expected, options) {
  await assert.rejects(xlsxToCsv(bytes, options), (error) => {
    assert.equal(error.code, expected.code);
    if (expected.message instanceof RegExp) assert.match(error.message, expected.message);
    else assert.equal(error.message, expected.message);
    return true;
  });
}

test("non-byte input is rejected with XLSX_INVALID_INPUT and a fixed message", async () => {
  for (const input of [[], "PK", null, 42]) {
    await rejectsWith(input, {
      code: "XLSX_INVALID_INPUT",
      message: "XLSX input must be a Uint8Array.",
    });
  }
});

test("a central directory pointing outside the file is XLSX_TRUNCATED", async () => {
  const { bytes, view } = patchable(buildXlsx(standardWorkbook()));
  view.setUint32(bytes.byteLength - 22 + 16, bytes.byteLength + 4096, true);
  await rejectsWith(bytes, {
    code: "XLSX_TRUNCATED",
    message: "The central directory is outside the file.",
  }, { inflateRaw: null });
});

test("an entry whose payload runs past the file end is XLSX_TRUNCATED", async () => {
  const { bytes, view } = patchable(buildXlsx(standardWorkbook()));
  const first = centralEntryOffsets(bytes)[0];
  view.setUint32(first + 20, bytes.byteLength + 1024, true);
  await rejectsWith(bytes, {
    code: "XLSX_TRUNCATED",
    message: /^Entry xl\/workbook\.xml is truncated\.$/u,
  }, { inflateRaw: null });
});

test("a declared entry size over the per-entry limit is XLSX_TOO_LARGE", async () => {
  const { bytes, view } = patchable(buildXlsx(standardWorkbook()));
  const first = centralEntryOffsets(bytes)[0];
  view.setUint32(first + 24, 64 * 1024 * 1024 + 1, true);
  await rejectsWith(bytes, {
    code: "XLSX_TOO_LARGE",
    message: "A workbook entry exceeds the size limit.",
  }, { inflateRaw: null });
});

test("a cumulative uncompressed size over the total limit is XLSX_TOO_LARGE", async () => {
  const { bytes, view } = patchable(buildXlsx(standardWorkbook()));
  const justUnderPerEntryLimit = 64 * 1024 * 1024 - 1;
  for (const offset of centralEntryOffsets(bytes)) view.setUint32(offset + 24, justUnderPerEntryLimit, true);
  await rejectsWith(bytes, {
    code: "XLSX_TOO_LARGE",
    message: "The workbook exceeds the uncompressed size limit.",
  }, { inflateRaw: null });
});

test("a deflated workbook with no inflater is XLSX_INFLATE_REQUIRED", async () => {
  await rejectsWith(buildXlsx(standardWorkbook(), { deflate: true }), {
    code: "XLSX_INFLATE_REQUIRED",
    message: "This environment cannot inflate the workbook.",
  }, { inflateRaw: null });
});

test("a runtime without DecompressionStream surfaces XLSX_INFLATE_UNAVAILABLE, not XLSX_CORRUPT", async () => {
  // Regression test for a swallowed error code.
  //
  // `defaultInflateRaw` raises XLSX_INFLATE_UNAVAILABLE with an actionable
  // "re-export the sheet as CSV" message. `readEntry` used to catch every
  // thrown error and relabel it XLSX_CORRUPT, so that message could never reach
  // the user and the documented code was unreachable for deflated entries.
  // The catch now only converts genuine decompression failures.
  const original = Object.getOwnPropertyDescriptor(globalThis, "DecompressionStream");
  assert.ok(original, "this runtime is expected to expose DecompressionStream");
  delete globalThis.DecompressionStream;
  try {
    await rejectsWith(buildXlsx(standardWorkbook(), { deflate: true }), {
      code: "XLSX_INFLATE_UNAVAILABLE",
      message: /^This browser cannot decompress XLSX files\. Re-export the sheet as CSV and import that file instead\.$/u,
    });
  } finally {
    Object.defineProperty(globalThis, "DecompressionStream", original);
  }
  // The default inflater must work again once the constructor is restored.
  const converted = await xlsxToCsv(buildXlsx(standardWorkbook(), { deflate: true }));
  assert.match(converted.csv, /^time_hours,od600,/u);
});

test("a genuinely undecodable deflated entry is still XLSX_CORRUPT", async () => {
  // The fix must not turn every decompression failure into a "your browser is
  // too old" message: an inflater that throws on real corruption still has to
  // report damage, and it must keep the entry name in the text.
  await rejectsWith(buildXlsx(standardWorkbook(), { deflate: true }), {
    code: "XLSX_CORRUPT",
    message: /^Entry xl\/workbook\.xml could not be inflated; the workbook may be damaged or truncated\.$/u,
  }, {
    inflateRaw: () => {
      throw new Error("invalid distance too far back");
    },
  });
});

test("a corrupt central directory signature is XLSX_CORRUPT", async () => {
  const { bytes, view } = patchable(buildXlsx(standardWorkbook()));
  view.setUint32(centralEntryOffsets(bytes)[0], 0x02014b51, true);
  await rejectsWith(bytes, {
    code: "XLSX_CORRUPT",
    message: "The central directory is corrupt.",
  }, { inflateRaw: null });
});

test("an entry without a local header is XLSX_CORRUPT", async () => {
  const { bytes, view } = patchable(buildXlsx(standardWorkbook()));
  view.setUint32(0, 0x04034b51, true);
  await rejectsWith(bytes, {
    code: "XLSX_CORRUPT",
    message: /^Entry xl\/workbook\.xml has no local header\.$/u,
  }, { inflateRaw: null });
});

test("a stored entry whose declared size disagrees with its payload is XLSX_CORRUPT", async () => {
  const { bytes, view } = patchable(buildXlsx(standardWorkbook()));
  const first = centralEntryOffsets(bytes)[0];
  const declared = view.getUint32(first + 24, true);
  view.setUint32(first + 24, declared - 1, true);
  await rejectsWith(bytes, {
    code: "XLSX_CORRUPT",
    message: /^Entry xl\/workbook\.xml has an inconsistent stored size\.$/u,
  }, { inflateRaw: null });
});

test("unsafe entry names are rejected by category, not by accident", async () => {
  const cases = [
    ["/etc/passwd", "The workbook contains an absolute entry name."],
    ["C:/Windows/evil.xml", "The workbook contains an absolute entry name."],
    ["xl\\worksheets\\sheet1.xml", "The workbook contains an unsafe entry name."],
    ["xl/worksheets/\u0000.xml", "The workbook contains an unsafe entry name."],
    ["xl/../../evil.xml", "The workbook contains a traversing entry name."],
  ];
  for (const [name, message] of cases) {
    const entries = standardWorkbook();
    entries.set(name, "<x/>");
    await rejectsWith(buildXlsx(entries), { code: "XLSX_UNSAFE_PATH", message }, { inflateRaw: null });
  }
});

test("a workbook without workbook.xml still converts and reports no sheet name", async () => {
  const entries = workbookEntries({ sheetXml: SHEET, sharedStrings: ["time_hours", "od600", "A &amp; B"] });
  entries.delete("xl/workbook.xml");
  const converted = await xlsxToCsv(buildXlsx(entries), { inflateRaw: null });
  assert.equal(converted.worksheetName, null);
  assert.equal(converted.worksheetCount, 1);
  assert.match(converted.csv, /^time_hours,od600,/u);
});

test("worksheet parts are ordered numerically, so sheet2 precedes sheet10", async () => {
  const entries = new Map([
    ["xl/worksheets/sheet10.xml", SHEET],
    ["xl/worksheets/sheet2.xml", "<worksheet><sheetData><row r=\"1\"><c r=\"A1\"><v>7</v></c></row></sheetData></worksheet>"],
  ]);
  const converted = await xlsxToCsv(buildXlsx(entries), { inflateRaw: null });
  assert.equal(converted.worksheetCount, 2);
  assert.equal(converted.csv, "7");
});
