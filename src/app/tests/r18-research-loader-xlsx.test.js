import test from "node:test";
import assert from "node:assert/strict";
import { inflateRawSync } from "node:zlib";
import {
  KILL_MEASUREMENT_TYPE,
  SUPPORTED_DATASET_ID,
  SUPPORTED_DATASET_REF,
  assessKillEligibility,
  assessWorkflowEligibility,
  buildDatasetRecord,
  bundledDatasetRecord,
  bundledDatasetSource,
  conditionComparison,
  createGenericDatasetRecord,
  datasetSummary,
  fetchBundledDatasetText,
  validateCsvMetadata,
} from "../research/dataset-loader.js";
import { rowsToCsv, xlsxToCsv } from "../research/xlsx-import.js";
import {
  TEST_HASH,
  createCatalogFixture,
  createDatasetRecord,
  createNormalizedDataset,
  createQualityReport,
} from "./research-test-fixtures.js";
import { buildXlsx, workbookEntries } from "./xlsx-fixture.js";

function contractDataset(overrides = {}) {
  const base = createNormalizedDataset();
  const observations = [];
  for (let unit = 0; unit < 12; unit += 1) {
    const role = unit < 8 ? "training" : "validation";
    for (let time = 0; time < 44; time += 1) {
      observations.push({
        ...base.observations[0],
        observationId: `o-${unit}-${time}`,
        seriesId: `unit-${unit}`,
        independentUnitId: `unit-${unit}`,
        role,
        timeHours: (time + 1) / 2,
        value: 0.08 + time / 1000,
      });
    }
  }
  return createNormalizedDataset({ observations, ...overrides });
}

function contractRecord(overrides = {}) {
  return createDatasetRecord({
    normalizedDataset: contractDataset(),
    contentHash: TEST_HASH,
    registryRef: SUPPORTED_DATASET_REF,
    qualityReport: createQualityReport(),
    ...overrides,
  });
}

test("workflow eligibility reports every contract mismatch separately", () => {
  assert.deepEqual(assessWorkflowEligibility(contractRecord(), { trustedBundledArtifact: true }), {
    eligible: true,
    reasons: [],
  });

  const missingDataset = assessWorkflowEligibility(contractRecord({ normalizedDataset: undefined }), { trustedBundledArtifact: true });
  assert.ok(missingDataset.reasons.some((reason) => /Normalized dataset ID/.test(reason)));
  assert.ok(missingDataset.reasons.some((reason) => /Observation count/.test(reason)));
  assert.ok(missingDataset.reasons.some((reason) => /Training\/validation observation counts/.test(reason)));
  assert.ok(missingDataset.reasons.some((reason) => /Independent-unit counts/.test(reason)));

  const wrongUnits = contractDataset();
  wrongUnits.observations = wrongUnits.observations.map((observation) => ({
    ...observation,
    independentUnitId: "unit-0",
  }));
  const unitReasons = assessWorkflowEligibility(contractRecord({ normalizedDataset: wrongUnits }), { trustedBundledArtifact: true });
  assert.ok(unitReasons.reasons.some((reason) => /Independent-unit counts/.test(reason)));

  const wrongMeasurement = contractDataset();
  wrongMeasurement.observations[0] = { ...wrongMeasurement.observations[0], measurementType: "log10_cfu_per_ml" };
  const measurementReasons = assessWorkflowEligibility(contractRecord({ normalizedDataset: wrongMeasurement }), { trustedBundledArtifact: true });
  assert.ok(measurementReasons.reasons.some((reason) => /OD600 semantics/.test(reason)));

  const zeroTime = contractDataset();
  zeroTime.observations[0] = { ...zeroTime.observations[0], timeHours: 0 };
  const timeReasons = assessWorkflowEligibility(contractRecord({ normalizedDataset: zeroTime }), { trustedBundledArtifact: true });
  assert.ok(timeReasons.reasons.some((reason) => /no t0 observation/.test(reason)));

  const invalidQc = assessWorkflowEligibility(contractRecord({ qualityReport: createQualityReport({ valid: false }) }), { trustedBundledArtifact: true });
  assert.ok(invalidQc.reasons.some((reason) => /Dataset QC must be valid/.test(reason)));

  const wrongCounts = contractDataset();
  wrongCounts.observations = wrongCounts.observations.slice(0, 527);
  const countReasons = assessWorkflowEligibility(contractRecord({ normalizedDataset: wrongCounts }), { trustedBundledArtifact: true });
  assert.ok(countReasons.reasons.some((reason) => /Observation count/.test(reason)));
});

test("bundled registry lookups reject missing, unbundled, and pathless records", () => {
  const catalog = createCatalogFixture();
  assert.equal(bundledDatasetRecord(catalog.datasetRegistry).id, SUPPORTED_DATASET_ID);
  assert.equal(bundledDatasetSource(catalog.sourceRegistry).id, SUPPORTED_DATASET_ID);
  assert.equal(bundledDatasetSource({ records: [] }), null);
  assert.equal(bundledDatasetSource(undefined), null);

  const unbundled = { records: [{ ...catalog.datasetRegistry.records[0], bundled: false }] };
  assert.throws(() => bundledDatasetRecord(unbundled), /unavailable/);
  const pathless = { records: [{ ...catalog.datasetRegistry.records[0], paths: { normalizedJson: "" } }] };
  assert.throws(() => bundledDatasetRecord(pathless), /unavailable/);
  assert.throws(() => bundledDatasetRecord({ records: [] }), /unavailable/);
});

test("bundled fetch reports HTTP failures with and without a status", async () => {
  const record = bundledDatasetRecord(createCatalogFixture().datasetRegistry);
  await assert.rejects(
    () => fetchBundledDatasetText({ registryRecord: record, fetchImpl: async () => ({ ok: false, status: 404 }) }),
    /BUNDLED_DATASET_HTTP_ERROR:404/,
  );
  await assert.rejects(
    () => fetchBundledDatasetText({ registryRecord: record, fetchImpl: async () => ({ ok: false }) }),
    /BUNDLED_DATASET_HTTP_ERROR:unknown/,
  );
  await assert.rejects(
    () => fetchBundledDatasetText({ registryRecord: record, fetchImpl: async () => null }),
    /BUNDLED_DATASET_HTTP_ERROR:unknown/,
  );
});

test("kill eligibility reports missing data, mixed roles, single units, and invalid QC", () => {
  const base = createNormalizedDataset();
  const killObservation = (id, unit, role) => ({
    ...base.observations[0],
    observationId: id,
    independentUnitId: unit,
    role,
    measurementType: KILL_MEASUREMENT_TYPE,
  });
  const record = (observations, qualityReport = createQualityReport()) => ({
    normalizedDataset: { observations },
    qualityReport,
  });

  assert.deepEqual(assessKillEligibility(record(undefined)), {
    eligible: false,
    reasons: ["Dataset has no observations."],
  });
  assert.deepEqual(assessKillEligibility({ normalizedDataset: { observations: [] }, qualityReport: createQualityReport() }), {
    eligible: false,
    reasons: ["Dataset has no observations."],
  });
  const wrongMeasurement = assessKillEligibility(record([{ ...killObservation("o1", "u1", "training"), measurementType: "od600" }]));
  assert.ok(wrongMeasurement.reasons.some((reason) => /Every observation must be log10_cfu_per_ml/.test(reason)));
  const noValidation = assessKillEligibility(record([killObservation("o1", "u1", "training")]));
  assert.ok(noValidation.reasons.some((reason) => /at least one training and one validation/.test(reason)));
  const singleUnit = assessKillEligibility(record([
    killObservation("o1", "u1", "training"),
    killObservation("o2", "u1", "validation"),
  ]));
  assert.ok(singleUnit.reasons.some((reason) => /at least two independent units/.test(reason)));
  const invalidQc = assessKillEligibility(record([
    killObservation("o1", "u1", "training"),
    killObservation("o2", "u2", "validation"),
  ], createQualityReport({ valid: false })));
  assert.ok(invalidQc.reasons.some((reason) => /Dataset QC must be valid/.test(reason)));
  assert.deepEqual(assessKillEligibility(record([
    killObservation("o1", "u1", "training"),
    killObservation("o2", "u2", "validation"),
  ])), { eligible: true, reasons: [] });
});

test("dataset records fill optional metadata, warnings, stats, and formats", async () => {
  assert.throws(() => buildDatasetRecord({ imported: {} }), TypeError);
  assert.throws(() => buildDatasetRecord({ imported: { dataset: createNormalizedDataset() } }), TypeError);

  const dataset = createNormalizedDataset();
  delete dataset.metadata.license;
  const record = buildDatasetRecord({
    imported: { dataset, qualityReport: createQualityReport() },
    sourceText: "text",
    contentHash: TEST_HASH,
    sourceKind: "file",
  });
  assert.equal(record.license, "");
  assert.deepEqual(record.importWarnings, []);
  assert.equal(record.importStats, null);
  assert.equal(record.registryRef, null);
  assert.equal(record.sourceFormat, undefined);
  assert.equal(record.id, `import:${dataset.metadata.datasetId}:${TEST_HASH.slice(0, 16)}`);

  const generic = await createGenericDatasetRecord({
    imported: { dataset, qualityReport: createQualityReport() },
    sourceText: "text",
    sourceFormat: "csv",
    hashImpl: async () => TEST_HASH,
  });
  assert.equal(generic.sourceFormat, "csv");
  assert.equal(generic.sourceKind, "file");

  const explicit = await createGenericDatasetRecord({
    imported: { dataset, qualityReport: createQualityReport(), format: "json" },
    sourceText: "text",
    sourceFormat: "csv",
    hashImpl: async () => TEST_HASH,
  });
  assert.equal(explicit.sourceFormat, "json");
});

test("condition comparison covers object labels, mixed measurements, blank correction, and target fallbacks", () => {
  const catalog = createCatalogFixture();
  const registryRecord = bundledDatasetRecord(catalog.datasetRegistry);

  const objectLabel = createNormalizedDataset({
    metadata: {
      datasetId: "object-label",
      title: "Object label",
      license: "CC0",
      conditions: { strain: { foo: "bar" }, medium: "M9" },
    },
  });
  const objectRows = conditionComparison(registryRecord, catalog.resolvedModel, objectLabel);
  assert.equal(objectRows[0].dataset, '{"foo":"bar"}');
  assert.equal(objectRows[0].status, "mismatch");

  const mixed = createNormalizedDataset();
  mixed.observations[0] = { ...mixed.observations[0], measurementType: "log10_cfu_per_ml" };
  const mixedRows = conditionComparison(registryRecord, catalog.resolvedModel, mixed);
  assert.equal(mixedRows[2].status, "mixed");
  assert.equal(mixedRows[2].detailKey, "measurementMixed");

  const blankCorrected = createNormalizedDataset({
    metadata: {
      datasetId: "blank-corrected",
      title: "Blank corrected",
      license: "CC0",
      conditions: {
        strain: "BW25113",
        medium: "M9 salts + 0.1% casamino acids + 0.2% glucose",
        rawOdBlankCorrection: "subtracted",
      },
    },
  });
  const blankRows = conditionComparison(registryRecord, catalog.resolvedModel, blankCorrected);
  assert.equal(blankRows[2].dataset, "OD600 (subtracted)");

  const odAlias = createNormalizedDataset();
  odAlias.observations = odAlias.observations.map((observation) => ({ ...observation, measurementType: "od" }));
  const odRows = conditionComparison(registryRecord, catalog.resolvedModel, odAlias);
  assert.equal(odRows[2].dataset, "od (blank-correction status unknown)");

  const optical = createNormalizedDataset();
  optical.observations = optical.observations.map((observation) => ({ ...observation, measurementType: "optical_density_600" }));
  const opticalRows = conditionComparison(registryRecord, catalog.resolvedModel, optical);
  assert.equal(opticalRows[2].dataset, "optical_density_600 (blank-correction status unknown)");

  const unknownMeasurement = createNormalizedDataset();
  unknownMeasurement.observations = unknownMeasurement.observations.map((observation) => ({ ...observation, measurementType: "fluorescence" }));
  const unknownRows = conditionComparison(registryRecord, catalog.resolvedModel, unknownMeasurement);
  assert.equal(unknownRows[2].status, "incompatible");
  assert.equal(unknownRows[2].dataset, "fluorescence");

  const noTarget = conditionComparison(registryRecord, {}, createNormalizedDataset());
  assert.equal(noTarget[0].status, "unknown");
  assert.equal(noTarget[1].status, "unknown");

  const provenanceTarget = conditionComparison(registryRecord, {
    provenance: { parameterSet: { conditions: { target: { strain: "BW25113", medium: "M9" } } } },
  }, createNormalizedDataset());
  assert.equal(provenanceTarget[0].status, "match");
  assert.equal(provenanceTarget[1].status, "mismatch");

  const conditionsTarget = conditionComparison(registryRecord, {
    conditions: { target: { strain: "BW25113", medium: "M9" } },
  }, createNormalizedDataset());
  assert.equal(conditionsTarget[0].status, "match");

  const trustedWithoutStrain = createDatasetRecord({
    normalizedDataset: createNormalizedDataset({
      metadata: {
        datasetId: SUPPORTED_DATASET_ID,
        title: "Trusted without strain",
        license: "CC0",
        conditions: { medium: "M9 salts + 0.1% casamino acids + 0.2% glucose" },
      },
    }),
    sourceKind: "bundled",
    integrityVerified: true,
    registryRef: SUPPORTED_DATASET_REF,
  });
  const trustedRows = conditionComparison(registryRecord, catalog.resolvedModel, trustedWithoutStrain);
  assert.equal(trustedRows[0].dataset, "BW25113");
  assert.equal(trustedRows[0].status, "match");

  const untrustedRows = conditionComparison(registryRecord, catalog.resolvedModel, trustedWithoutStrain.normalizedDataset);
  assert.equal(untrustedRows[0].status, "unknown");
});

test("dataset summary tolerates missing records and empty observations", () => {
  assert.deepEqual(datasetSummary({}), {
    observationCount: 0,
    independentUnitCount: 0,
    trainingObservationCount: 0,
    validationObservationCount: 0,
    trainingUnitCount: 0,
    validationUnitCount: 0,
  });
  assert.deepEqual(datasetSummary({ normalizedDataset: { observations: [] } }), {
    observationCount: 0,
    independentUnitCount: 0,
    trainingObservationCount: 0,
    validationObservationCount: 0,
    trainingUnitCount: 0,
    validationUnitCount: 0,
  });
  assert.deepEqual(datasetSummary(contractRecord()), {
    observationCount: 528,
    independentUnitCount: 12,
    trainingObservationCount: 352,
    validationObservationCount: 176,
    trainingUnitCount: 8,
    validationUnitCount: 4,
  });
});

test("CSV metadata rejects each missing field and trims valid values", () => {
  assert.throws(() => validateCsvMetadata({}), (error) => {
    assert.equal(error.code, "CSV_METADATA_REQUIRED");
    assert.deepEqual(error.missing, ["datasetId", "title", "license"]);
    return true;
  });
  assert.throws(() => validateCsvMetadata({ datasetId: "id", title: " ", license: "CC0" }), (error) => {
    assert.deepEqual(error.missing, ["title"]);
    return true;
  });
  assert.deepEqual(validateCsvMetadata({ datasetId: " id ", title: " title ", license: " CC0 " }), {
    datasetId: "id",
    title: "title",
    license: "CC0",
  });
});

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
    ...options,
  });
}

test("xlsxToCsv decodes every XML entity, single-quoted attributes, and sparse rows", async () => {
  const entities = `&amp;&lt;&gt;&quot;&apos;&#65;&#x41;&#x110000;&unknown;`;
  const sheet = `<worksheet><sheetData>`
    + `<row r="1"><c r='A1' t='inlineStr'><is><t>${entities}</t></is></c></row>`
    + `<row r="3"><c r="A3"/><c r="B3"><v>7</v></c></row>`
    + `<row r="4"><c r="1"><v>8</v></c><c r="A"><v>9</v></c><c r="C4"><v>10</v></c></row>`
    + `</sheetData></worksheet>`;
  const converted = await xlsxToCsv(buildXlsx(workbookEntries({ sheetXml: sheet })), { inflateRaw: null });
  assert.equal(converted.csv, [
    `"&<>""'AA&#x110000;&unknown;",,`,
    "",
    ",7,",
    ",,10",
  ].join("\r\n"));
  assert.equal(converted.rowCount, 4);
  assert.equal(converted.columnCount, 3);
});

test("xlsxToCsv tolerates trailing ZIP comments and a workbook without a named sheet", async () => {
  const base = buildXlsx(standardWorkbook());
  const oldEnd = base.byteLength - 22;
  const withComment = new Uint8Array(base.byteLength + 4);
  withComment.set(base, 0);
  withComment.set([0, 0, 0, 0], base.byteLength);
  const view = new DataView(withComment.buffer);
  view.setUint16(oldEnd + 20, 4, true);
  const converted = await xlsxToCsv(withComment, { inflateRaw: null });
  assert.match(converted.csv, /^time_hours,od600,/u);

  const entries = standardWorkbook();
  entries.set("xl/workbook.xml", "<workbook/>");
  const unnamed = await xlsxToCsv(buildXlsx(entries), { inflateRaw: null });
  assert.equal(unnamed.worksheetName, null);

  const emptyName = standardWorkbook();
  emptyName.set("xl/workbook.xml", `<workbook><sheets><sheet name=""/></sheets></workbook>`);
  const emptyNamed = await xlsxToCsv(buildXlsx(emptyName), { inflateRaw: null });
  assert.equal(emptyNamed.worksheetName, null);
});

test("xlsxToCsv rejects truncated local headers and inconsistent inflater results", async () => {
  const base = buildXlsx(standardWorkbook());
  const oldEnd = base.byteLength - 22;
  const baseView = new DataView(base.buffer, base.byteOffset, base.byteLength);
  const centralOffset = baseView.getUint32(oldEnd + 16, true);
  const patched = new Uint8Array(base.byteLength + 4);
  patched.set(base, 0);
  patched.set([0x50, 0x4b, 0x03, 0x04], base.byteLength);
  const patchedView = new DataView(patched.buffer);
  patchedView.setUint16(oldEnd + 20, 4, true);
  patchedView.setUint32(centralOffset + 42, patched.byteLength - 4, true);
  await assert.rejects(xlsxToCsv(patched, { inflateRaw: null }), (error) => error.code === "XLSX_TRUNCATED");

  const deflated = buildXlsx(standardWorkbook(), { deflate: true });
  await assert.rejects(
    xlsxToCsv(deflated, { inflateRaw: async () => "not-bytes" }),
    (error) => error.code === "XLSX_CORRUPT",
  );
  await assert.rejects(
    xlsxToCsv(deflated, { inflateRaw: async () => new Uint8Array(1) }),
    (error) => error.code === "XLSX_CORRUPT",
  );
  await assert.rejects(
    xlsxToCsv(deflated, {
      inflateRaw: async () => {
        const error = new Error("unavailable");
        error.code = "XLSX_INFLATE_UNAVAILABLE";
        throw error;
      },
    }),
    (error) => error.code === "XLSX_INFLATE_UNAVAILABLE",
  );
  await assert.rejects(
    xlsxToCsv(deflated, {
      inflateRaw: async () => {
        throw new Error("plain failure");
      },
    }),
    (error) => error.code === "XLSX_CORRUPT",
  );
});

test("xlsxToCsv maps corrupt deflate payloads to XLSX_INFLATE_UNAVAILABLE with the default inflater", async () => {
  const deflated = buildXlsx(standardWorkbook(), { deflate: true });
  const view = new DataView(deflated.buffer, deflated.byteOffset, deflated.byteLength);
  const nameLength = view.getUint16(26, true);
  const extraLength = view.getUint16(28, true);
  const payloadStart = 30 + nameLength + extraLength;
  const centralOffset = view.getUint32(deflated.byteLength - 22 + 16, true);
  const compressedSize = view.getUint32(centralOffset + 20, true);
  const corrupted = Uint8Array.from(deflated);
  for (let index = 0; index < Math.min(compressedSize, 8); index += 1) {
    corrupted[payloadStart + index] = 0xff;
  }
  await assert.rejects(
    xlsxToCsv(corrupted),
    (error) => error.code === "XLSX_INFLATE_UNAVAILABLE",
  );
});

test("rowsToCsv handles empty rows and non-string cells", () => {
  assert.equal(rowsToCsv([[1, null, undefined], ["a,b", 'q"q', "x\ny"]]), '1,,\r\n"a,b","q""q","x\ny"');
  assert.equal(rowsToCsv([]), "");
});
