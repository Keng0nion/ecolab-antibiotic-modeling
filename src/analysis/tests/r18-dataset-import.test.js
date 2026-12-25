import test from "node:test";
import assert from "node:assert/strict";
import {
  DatasetImportError,
  importObservationDataset,
  normalizeObservationDataset,
  parseCsv,
  parseJsonStrict,
} from "../dataset-import.js";

function observation(overrides = {}) {
  return {
    observationId: "obs-1",
    seriesId: "series-1",
    independentUnitId: "flask-1",
    role: "training",
    timeHours: 2,
    drugId: "ciprofloxacin",
    concentrationMgPerL: 0.02,
    measurementType: "od600",
    value: 0.31,
    censoring: "none",
    censoringBounds: null,
    replicate: "biological-1/technical-2",
    conditions: { organism: "Escherichia coli" },
    ...overrides,
  };
}

function dataset(overrides = {}) {
  return {
    schemaVersion: "1.0.0",
    kind: "observation-dataset",
    metadata: { datasetId: "dataset-1", title: "Strict observations" },
    observations: [observation()],
    ...overrides,
  };
}

const CSV_HEADERS = [
  "observationId",
  "seriesId",
  "independentUnitId",
  "role",
  "timeHours",
  "drugId",
  "concentrationMgPerL",
  "measurementType",
  "value",
  "censoring",
  "censoringBounds",
  "replicate",
  "conditions",
];

function csvRow(overrides = {}) {
  const values = {
    observationId: "obs-csv",
    seriesId: "series-csv",
    independentUnitId: "flask-csv",
    role: "training",
    timeHours: "1.5",
    drugId: "ampicillin",
    concentrationMgPerL: "2",
    measurementType: "od595",
    value: "0.12",
    censoring: "none",
    censoringBounds: "null",
    replicate: "rep-1",
    conditions: "{}",
    ...overrides,
  };
  return CSV_HEADERS.map((header) => values[header]).join(",");
}

test("DatasetImportError defaults path and offset to null and serializes to JSON", () => {
  const bare = new DatasetImportError("BARE", "No details.");
  assert.equal(bare.name, "DatasetImportError");
  assert.equal(bare.path, null);
  assert.equal(bare.offset, null);
  assert.deepEqual(bare.toJSON(), {
    name: "DatasetImportError",
    code: "BARE",
    message: "No details.",
    path: null,
    offset: null,
    expected: undefined,
    actual: undefined,
  });
  const detailed = new DatasetImportError("DETAILED", "Details.", { path: "x", offset: 3, expected: 1, actual: 2 });
  assert.equal(detailed.path, "x");
  assert.equal(detailed.offset, 3);
  assert.equal(detailed.expected, 1);
  assert.equal(detailed.actual, 2);
});

test("CSV parser validates limits, text input, delimiters, and empty input", () => {
  for (const limits of [[], "x", 42]) {
    assert.throws(() => parseCsv("a", { limits }), { code: "INVALID_LIMITS" });
  }
  assert.throws(() => parseCsv("a", { limits: { warningBytes: 20, blockBytes: 10 } }), { code: "INVALID_LIMIT_ORDER" });
  assert.throws(() => parseCsv("a", { limits: { warningRows: 20, blockRows: 10 } }), { code: "INVALID_LIMIT_ORDER" });
  assert.throws(() => parseCsv("a", { limits: { unknownLimit: 1 } }), { code: "UNKNOWN_LIMIT" });
  assert.throws(() => parseCsv("a", { limits: { blockRows: 0 } }), { code: "INVALID_LIMIT" });
  for (const text of [42, null, undefined, {}]) {
    assert.throws(() => parseCsv(text), { code: "INVALID_TEXT_INPUT" });
  }
  for (const delimiter of ["ab", "\"", "\r", "\n", 42]) {
    assert.throws(() => parseCsv("a", { limits: {}, delimiter }), { code: "INVALID_CSV_DELIMITER" });
  }
  assert.deepEqual(parseCsv("a;b", { limits: {}, delimiter: ";" }).rows, [["a", "b"]]);
  const empty = parseCsv("");
  assert.deepEqual(empty.rows, []);
  assert.equal(empty.stats.columnCount, 0);
  assert.equal(empty.stats.dataRowCount, 0);
  const quotedDelimiter = parseCsv('"a",b');
  assert.deepEqual(quotedDelimiter.rows, [["a", "b"]]);
});

test("strict JSON parser covers literals, numbers, escapes, and structural errors", () => {
  assert.equal(parseJsonStrict("true"), true);
  assert.equal(parseJsonStrict("false"), false);
  assert.equal(parseJsonStrict("null"), null);
  assert.equal(parseJsonStrict("123"), 123);
  assert.equal(parseJsonStrict("-123"), -123);
  assert.equal(parseJsonStrict("1.5e+2"), 150);
  assert.equal(parseJsonStrict("1e-2"), 0.01);
  assert.equal(parseJsonStrict('"\\"\\\\\\/\\b\\f\\n\\r\\t\\u0041"'), "\"\\/\b\f\n\r\tA");
  assert.deepEqual(parseJsonStrict("[]"), []);
  assert.deepEqual(Object.keys(parseJsonStrict("{}")), []);
  assert.equal(Object.getPrototypeOf(parseJsonStrict("{}")), null);

  assert.throws(() => parseJsonStrict("tru"), { code: "INVALID_JSON_LITERAL" });
  assert.throws(() => parseJsonStrict("fals"), { code: "INVALID_JSON_LITERAL" });
  assert.throws(() => parseJsonStrict("nul"), { code: "INVALID_JSON_LITERAL" });
  assert.throws(() => parseJsonStrict("01"), { code: "INVALID_JSON_NUMBER" });
  assert.throws(() => parseJsonStrict("-"), { code: "INVALID_JSON_NUMBER" });
  assert.throws(() => parseJsonStrict("-x"), { code: "INVALID_JSON_NUMBER" });
  assert.throws(() => parseJsonStrict("1."), { code: "INVALID_JSON_NUMBER" });
  assert.throws(() => parseJsonStrict("1e"), { code: "INVALID_JSON_NUMBER" });
  assert.throws(() => parseJsonStrict("1e999"), { code: "NON_FINITE_JSON_NUMBER" });
  assert.throws(() => parseJsonStrict("[1 2]"), { code: "INVALID_JSON_ARRAY" });
  assert.throws(() => parseJsonStrict("[1,]"), { code: "JSON_TRAILING_COMMA" });
  assert.throws(() => parseJsonStrict('{"a" 1}'), { code: "JSON_MISSING_COLON" });
  assert.throws(() => parseJsonStrict('{"a":1,}'), { code: "JSON_TRAILING_COMMA" });
  assert.throws(() => parseJsonStrict('{"a":1 "b":2}'), { code: "INVALID_JSON_OBJECT" });
  assert.throws(() => parseJsonStrict("{"), { code: "JSON_OBJECT_KEY" });
  assert.throws(() => parseJsonStrict('"a\u0001b"'), { code: "JSON_CONTROL_CHARACTER" });
  assert.throws(() => parseJsonStrict('"\\q"'), { code: "INVALID_JSON_ESCAPE" });
  assert.throws(() => parseJsonStrict('"\\u12"'), { code: "INVALID_JSON_ESCAPE" });
  assert.throws(() => parseJsonStrict('"unterminated'), { code: "JSON_UNTERMINATED_STRING" });
  assert.throws(() => parseJsonStrict("1 2"), { code: "JSON_TRAILING_CONTENT" });
  assert.throws(() => parseJsonStrict("+1"), { code: "INVALID_JSON_VALUE" });
  assert.throws(() => parseJsonStrict('"' + "a".repeat(20) + '"', { limits: { maxStringLength: 10 } }), {
    code: "JSON_STRING_TOO_LONG",
  });
  assert.throws(() => parseJsonStrict("[[[1]]]", { limits: { maxDepth: 2 } }), { code: "JSON_DEPTH_LIMIT" });
  assert.throws(() => parseJsonStrict("[1,2,3]", { limits: { maxNodes: 2 } }), { code: "JSON_NODE_LIMIT" });
  assert.throws(() => parseJsonStrict(null), { code: "INVALID_TEXT_INPUT" });
});

test("normalization rejects unsafe keys, bad kinds, roles, measurements, censoring, and limits", () => {
  const unsafeMetadata = JSON.parse('{"datasetId":"d","title":"t","__proto__":{"x":1}}');
  assert.throws(
    () => normalizeObservationDataset(dataset({ metadata: unsafeMetadata })),
    { code: "UNSAFE_OBJECT_KEY" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ kind: "other" })),
    { code: "INVALID_DATASET_KIND" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: "x" })),
    { code: "INVALID_OBSERVATIONS" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation(), observation({ observationId: "obs-2" })] }), {
      limits: { blockRows: 1, warningRows: 1 },
    }),
    { code: "TOO_MANY_OBSERVATIONS" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ role: "test" })] })),
    { code: "INVALID_ROLE" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ measurementType: "fluorescence" })] })),
    { code: "INVALID_MEASUREMENT_TYPE" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ censoring: "weird" })] })),
    { code: "INVALID_CENSORING" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ censoring: "none", censoringBounds: { lower: 1 } })] })),
    { code: "INVALID_CENSORING_BOUNDS" },
  );
  assert.deepEqual(
    normalizeObservationDataset(dataset({ observations: [observation({ censoring: "right", censoringBounds: { lower: 1 } })] }))
      .observations[0].censoringBounds,
    { lower: 1 },
  );
  assert.deepEqual(
    normalizeObservationDataset(dataset({ observations: [observation({ censoring: "left", censoringBounds: { upper: 1 } })] }))
      .observations[0].censoringBounds,
    { upper: 1 },
  );
  assert.deepEqual(
    normalizeObservationDataset(dataset({ observations: [observation({ censoring: "interval", censoringBounds: { lower: 1, upper: 2 } })] }))
      .observations[0].censoringBounds,
    { lower: 1, upper: 2 },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ censoring: "right", censoringBounds: { lower: 1, upper: 2 } })] })),
    { code: "UNKNOWN_PROPERTY" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ censoring: "right", censoringBounds: {} })] })),
    { code: "INVALID_NUMBER" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ censoring: "left", censoringBounds: {} })] })),
    { code: "INVALID_NUMBER" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ censoring: "interval", censoringBounds: { lower: 2, upper: 1 } })] })),
    { code: "INVALID_CENSORING_INTERVAL" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ conditions: { a: { b: { c: 1 } } } })] }), {
      limits: { maxDepth: 2 },
    }),
    { code: "JSON_DEPTH_LIMIT" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ conditions: { a: 1, b: 2 } })] }), {
      limits: { maxNodes: 1 },
    }),
    { code: "JSON_NODE_LIMIT" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ conditions: { bad: () => {} } })] })),
    { code: "NON_JSON_VALUE" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ conditions: { bad: undefined } })] })),
    { code: "NON_JSON_VALUE" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ conditions: { bad: 1n } })] })),
    { code: "NON_JSON_VALUE" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ conditions: { bad: Symbol("x") } })] })),
    { code: "NON_JSON_VALUE" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ conditions: { bad: NaN } })] })),
    { code: "NON_FINITE_JSON_NUMBER" },
  );
  assert.throws(
    () => normalizeObservationDataset(dataset({ observations: [observation({ conditions: { bad: "x".repeat(20) } })] }), {
      limits: { maxStringLength: 10 },
    }),
    { code: "JSON_STRING_TOO_LONG" },
  );
});

test("CSV import covers empty input, header errors, nested JSON errors, and non-finite numbers", () => {
  const metadata = { datasetId: "csv-dataset", title: "CSV dataset" };
  assert.throws(
    () => importObservationDataset("", { format: "csv", datasetMetadata: metadata }),
    { code: "EMPTY_CSV" },
  );
  const emptyHeader = `${CSV_HEADERS.map((header, index) => (index === 1 ? "" : header)).join(",")}\r\n${csvRow()}\r\n`;
  assert.throws(
    () => importObservationDataset(emptyHeader, { format: "csv", datasetMetadata: metadata }),
    { code: "EMPTY_CSV_HEADER" },
  );
  const duplicateHeader = `${CSV_HEADERS.map((header, index) => (index === 1 ? CSV_HEADERS[0] : header)).join(",")}\r\n${csvRow()}\r\n`;
  assert.throws(
    () => importObservationDataset(duplicateHeader, { format: "csv", datasetMetadata: metadata }),
    { code: "DUPLICATE_CSV_HEADER" },
  );
  const missingHeader = `${CSV_HEADERS.slice(0, -1).join(",")}\r\n${csvRow().split(",").slice(0, -1).join(",")}\r\n`;
  assert.throws(
    () => importObservationDataset(missingHeader, { format: "csv", datasetMetadata: metadata }),
    { code: "INVALID_CSV_HEADERS" },
  );
  const unknownHeader = `${[...CSV_HEADERS, "extra"].join(",")}\r\n${csvRow()},x\r\n`;
  assert.throws(
    () => importObservationDataset(unknownHeader, { format: "csv", datasetMetadata: metadata }),
    { code: "INVALID_CSV_HEADERS" },
  );
  const badConditions = `${CSV_HEADERS.join(",")}\r\n${csvRow({ conditions: "{" })}\r\n`;
  assert.throws(
    () => importObservationDataset(badConditions, { format: "csv", datasetMetadata: metadata }),
    (error) => {
      assert.equal(error.code, "JSON_OBJECT_KEY");
      assert.equal(error.path, "csv.rows[1].conditions");
      return true;
    },
  );
  const badBounds = `${CSV_HEADERS.join(",")}\r\n${csvRow({ censoringBounds: "x" })}\r\n`;
  assert.throws(
    () => importObservationDataset(badBounds, { format: "csv", datasetMetadata: metadata }),
    (error) => {
      assert.equal(error.code, "INVALID_JSON_VALUE");
      assert.equal(error.path, "csv.rows[1].censoringBounds");
      return true;
    },
  );
  const nonFinite = `${CSV_HEADERS.join(",")}\r\n${csvRow({ value: "1e999" })}\r\n`;
  assert.throws(
    () => importObservationDataset(nonFinite, { format: "csv", datasetMetadata: metadata }),
    { code: "INVALID_CSV_NUMBER" },
  );
});

test("importObservationDataset rejects unknown formats and emits JSON size warnings", () => {
  assert.throws(
    () => importObservationDataset("x", { format: "xml" }),
    { code: "INVALID_IMPORT_FORMAT" },
  );
  const payload = JSON.stringify(dataset({
    observations: [observation(), observation({ observationId: "obs-2" })],
  }));
  const result = importObservationDataset(payload, {
    format: "json",
    limits: { warningBytes: 10, blockBytes: 100_000, warningRows: 1, blockRows: 100 },
  });
  assert.equal(result.format, "json");
  assert.deepEqual(result.warnings.map((entry) => entry.code), ["LARGE_INPUT", "MANY_ROWS"]);
  assert.equal(result.stats.rowCount, 2);
  assert.equal(result.stats.columnCount, null);
});
