// R20 coverage tests for src/app/export.js (E1-E14 in B2 design).
import test from "node:test";
import assert from "node:assert/strict";
import {
  buildRunManifest,
  downloadBlob,
  downloadText,
  projectToJson,
  trajectoryToCsv,
} from "../export.js";

function minimalExportModel(overrides = {}) {
  return {
    ref: { id: "m", version: "1", parameterSetId: "p", parameterSetVersion: "1" },
    parameters: { drugs: {} },
    warnings: [],
    ...overrides,
  };
}

function minimalRow(overrides = {}) {
  return {
    timeHours: 1.5,
    drugId: "none",
    concentrationMgPerL: 0,
    netGrowthLog10PerHour: 0.5,
    latentLog10PopulationDensity: 6,
    belowDetectionLimit: false,
    detectionLimitLog10: 4,
    ...overrides,
  };
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const STRING_CHARS = [
  "a", "b", "Z", "0", "9", " ", "\"", ",", "\n", "\\", "=", "+", "-", "@", "é", "中", "\t",
];
const KEY_POOL = ["a", "b", "10", "2", "a\"b", "c\nd", "键", "x,y", "=k", "z"];

function randomString(rand) {
  const length = Math.floor(rand() * 10);
  let out = "";
  for (let i = 0; i < length; i++) {
    out += STRING_CHARS[Math.floor(rand() * STRING_CHARS.length)];
  }
  return out;
}

function randomJson(rand, depth = 0) {
  const maxKind = depth >= 3 ? 4 : 6;
  const kind = Math.floor(rand() * maxKind);
  switch (kind) {
    case 0:
      return null;
    case 1:
      return rand() < 0.5;
    case 2:
      return randomString(rand);
    case 3: {
      const n = Math.round((rand() * 2000 - 1000) * 100) / 100;
      return n === 0 ? 0 : n;
    }
    case 4: {
      const length = Math.floor(rand() * 4);
      const out = [];
      for (let i = 0; i < length; i++) out.push(randomJson(rand, depth + 1));
      return out;
    }
    default: {
      const count = Math.floor(rand() * 4);
      const out = {};
      for (let i = 0; i < count; i++) {
        out[KEY_POOL[Math.floor(rand() * KEY_POOL.length)]] = randomJson(rand, depth + 1);
      }
      return out;
    }
  }
}

async function withDownloadStubs(fn) {
  const originalCreate = URL.createObjectURL;
  const originalRevoke = URL.revokeObjectURL;
  const originalDocument = globalThis.document;
  const originalSetTimeout = globalThis.setTimeout;
  const calls = { created: [], revoked: [], clicks: [], timeouts: [] };
  try {
    URL.createObjectURL = (blob) => {
      calls.created.push(blob);
      return "blob:test-url";
    };
    URL.revokeObjectURL = (url) => calls.revoked.push(url);
    globalThis.document = {
      createElement(tag) {
        const anchor = {
          tag,
          href: "",
          download: "",
          click() {
            calls.clicks.push({ href: anchor.href, download: anchor.download });
          },
        };
        return anchor;
      },
    };
    globalThis.setTimeout = (callback, ms) => {
      calls.timeouts.push(ms);
      callback();
      return 0;
    };
    return await fn(calls);
  } finally {
    URL.createObjectURL = originalCreate;
    URL.revokeObjectURL = originalRevoke;
    if (originalDocument === undefined) delete globalThis.document;
    else globalThis.document = originalDocument;
    globalThis.setTimeout = originalSetTimeout;
  }
}

function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = "";
  let inQuotes = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          inQuotes = false;
        }
      } else {
        field += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ",") {
      row.push(field);
      field = "";
    } else if (ch === "\n") {
      row.push(field);
      field = "";
      rows.push(row);
      row = [];
    } else {
      field += ch;
    }
  }
  if (field !== "" || row.length > 0) {
    row.push(field);
    rows.push(row);
  }
  return rows;
}

function parseCsvRaw(text) {
  const rows = [];
  let row = [];
  let field = "";
  let inQuotes = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (inQuotes) {
      field += ch;
      if (ch === '"') {
        if (text[i + 1] === '"') {
          field += text[i + 1];
          i++;
        } else {
          inQuotes = false;
        }
      }
    } else if (ch === '"') {
      inQuotes = true;
      field += ch;
    } else if (ch === ",") {
      row.push(field);
      field = "";
    } else if (ch === "\n") {
      row.push(field);
      field = "";
      rows.push(row);
      row = [];
    } else {
      field += ch;
    }
  }
  if (field !== "" || row.length > 0) {
    row.push(field);
    rows.push(row);
  }
  return rows;
}

test("E1 trajectoryToCsv writes the exact header and numeric columns", () => {
  const model = minimalExportModel();
  const result = { protocol: { drugId: "none" }, trajectory: [minimalRow()] };
  const csv = trajectoryToCsv(result, model);
  const header = [
    "time_h",
    "time_min",
    "drug_id",
    "concentration_mg_per_L",
    "concentration_x_zMIC",
    "net_growth_log10_fold_per_h",
    "latent_population_log10_CFU_per_mL",
    "population_CFU_per_mL",
    "below_detection_limit",
    "detection_limit_log10_CFU_per_mL",
    "model_id",
    "model_version",
    "parameter_set_id",
    "parameter_set_version",
    "warning_codes",
  ].join(",");
  const lines = csv.split("\n");
  assert.equal(lines[0], header);
  assert.equal(lines[1], "1.5,90,none,0,0,0.5,6,1000000,false,4,m,1,p,1,");
  assert.ok(csv.endsWith("\n"));
  assert.equal(lines.length, 3);
  assert.equal(lines[1].split(",").length, 15);
});

test("E2 trajectoryToCsv handles the no-drug control with null zMIC and detection limit", () => {
  const model = minimalExportModel({ warnings: [] });
  const result = {
    protocol: { drugId: "none" },
    trajectory: [
      minimalRow({ detectionLimitLog10: null }),
      minimalRow({ detectionLimitLog10: undefined }),
    ],
  };
  const csv = trajectoryToCsv(result, model);
  const rows = parseCsv(csv);
  assert.equal(rows.length, 3);
  assert.equal(rows[1][4], "0");
  assert.equal(rows[1][8], "false");
  assert.equal(rows[1][9], "");
  assert.equal(rows[1][14], "");
  assert.equal(rows[2][4], "0");
  assert.equal(rows[2][9], "");
  assert.equal(csv.split("\n")[1], "1.5,90,none,0,0,0.5,6,1000000,false,,m,1,p,1,");
});

test("E3 trajectoryToCsv computes concentration_x_zMIC from the protocol drug", () => {
  const model = minimalExportModel({
    parameters: { drugs: { ciprofloxacin: { zMicMgPerL: 0.017 } } },
  });
  const result = {
    protocol: { drugId: "ciprofloxacin" },
    trajectory: [0, 0.017, 0.034, 0.0085].map((concentrationMgPerL) =>
      minimalRow({ drugId: "ciprofloxacin", concentrationMgPerL }),
    ),
  };
  const rows = parseCsv(trajectoryToCsv(result, model));
  assert.deepEqual(
    rows.slice(1).map((row) => row[4]),
    ["0", "1", "2", "0.5"],
  );
  assert.deepEqual(
    rows.slice(1).map((row) => row[2]),
    ["ciprofloxacin", "ciprofloxacin", "ciprofloxacin", "ciprofloxacin"],
  );
});

test("E4 trajectoryToCsv protects formula prefixes and escapes quotes, commas and newlines", () => {
  const model = minimalExportModel();
  const drugIds = ["=SUM(A1)", "+1", "@cmd", "-2+3", "a,b\"c\nd"];
  const result = {
    protocol: { drugId: "none" },
    trajectory: drugIds.map((drugId) => minimalRow({ drugId })),
  };
  const csv = trajectoryToCsv(result, model);
  const rawRows = parseCsvRaw(csv);
  const decodedRows = parseCsv(csv);
  assert.equal(rawRows.length, 6);
  assert.equal(rawRows[1][2], "'=SUM(A1)");
  assert.equal(rawRows[2][2], "'+1");
  assert.equal(rawRows[3][2], "'@cmd");
  assert.equal(rawRows[4][2], "'-2+3");
  assert.equal(rawRows[5][2], "\"a,b\"\"c\nd\"");
  assert.deepEqual(
    decodedRows.slice(1).map((row) => row[2]),
    drugIds.map((drugId) => (/^[=+\-@]/.test(drugId) ? `'${drugId}` : drugId)),
  );

  const warningCsv = (warnings) =>
    trajectoryToCsv(
      { protocol: { drugId: "none" }, trajectory: [minimalRow()] },
      minimalExportModel({ warnings }),
    );
  assert.equal(
    parseCsvRaw(warningCsv([{ code: "=WEBSERVICE(...)" }]))[1][14],
    "'=WEBSERVICE(...)",
  );
  assert.equal(parseCsvRaw(warningCsv([{ code: "A,B" }]))[1][14], "\"A,B\"");
  assert.equal(parseCsvRaw(warningCsv([{ code: "A\"B" }]))[1][14], "\"A\"\"B\"");

  const evilModel = minimalExportModel({
    ref: { id: "=evil", version: "1", parameterSetId: "p", parameterSetVersion: "1" },
  });
  const evilCsv = trajectoryToCsv(
    { protocol: { drugId: "none" }, trajectory: [minimalRow()] },
    evilModel,
  );
  assert.equal(parseCsvRaw(evilCsv)[1][10], "'=evil");
});

test("E5 trajectoryToCsv joins warnings and handles empty warnings", () => {
  const csvFor = (warnings) =>
    trajectoryToCsv(
      { protocol: { drugId: "none" }, trajectory: [minimalRow()] },
      minimalExportModel({ warnings }),
    );
  assert.equal(parseCsv(csvFor([]))[1][14], "");
  assert.equal(parseCsv(csvFor([{ code: "A" }, { code: "B" }]))[1][14], "A|B");
  assert.equal(parseCsvRaw(csvFor([{ code: "A,B" }]))[1][14], "\"A,B\"");
  assert.equal(
    parseCsvRaw(csvFor([{ code: "A" }, { code: "B,C" }]))[1][14],
    "\"A|B,C\"",
  );
});

test("E6 trajectoryToCsv handles population underflow, overflow and detection flags", () => {
  const model = minimalExportModel();
  const rows = [
    minimalRow({ latentLog10PopulationDensity: -400 }),
    minimalRow({ latentLog10PopulationDensity: 400 }),
    minimalRow({ latentLog10PopulationDensity: 6 }),
    minimalRow({ latentLog10PopulationDensity: 0 }),
    minimalRow({ belowDetectionLimit: true, detectionLimitLog10: 4 }),
    minimalRow({ belowDetectionLimit: false, detectionLimitLog10: null }),
    minimalRow({ detectionLimitLog10: undefined }),
  ];
  const parsed = parseCsv(
    trajectoryToCsv({ protocol: { drugId: "none" }, trajectory: rows }, model),
  );
  assert.deepEqual(
    parsed.slice(1).map((row) => row[7]),
    ["", "", "1000000", "1", "1000000", "1000000", "1000000"],
  );
  assert.deepEqual(
    parsed.slice(1).map((row) => row[8]),
    ["false", "false", "false", "false", "true", "false", "false"],
  );
  assert.deepEqual(
    parsed.slice(1).map((row) => row[9]),
    ["4", "4", "4", "4", "4", "", ""],
  );
});

test("E7 trajectoryToCsv preserves row count, column count and numeric invariants", () => {
  const rand = mulberry32(20261227);
  const model = minimalExportModel({
    parameters: { drugs: { ciprofloxacin: { zMicMgPerL: 0.017 } } },
    warnings: [],
  });
  for (let iteration = 0; iteration < 50; iteration++) {
    const rowCount = 1 + Math.floor(rand() * 5);
    const protocolDrug = rand() < 0.5 ? "none" : "ciprofloxacin";
    const rows = [];
    for (let i = 0; i < rowCount; i++) {
      rows.push({
        timeHours: Math.floor(rand() * 49) * 0.5,
        drugId: protocolDrug,
        concentrationMgPerL: Math.round(rand() * 1000) / 100,
        netGrowthLog10PerHour: Math.round(rand() * 500) / 100,
        latentLog10PopulationDensity: Math.floor(rand() * 301),
        belowDetectionLimit: rand() < 0.5,
        detectionLimitLog10: rand() < 0.5 ? null : Math.floor(rand() * 7),
      });
    }
    const csv = trajectoryToCsv({ protocol: { drugId: protocolDrug }, trajectory: rows }, model);
    const lines = csv.split("\n");
    assert.equal(lines.length, rows.length + 2);
    const parsed = parseCsv(csv);
    assert.equal(parsed.length, rows.length + 1);
    for (let i = 0; i < rows.length; i++) {
      const row = rows[i];
      const cells = lines[i + 1].split(",");
      assert.equal(cells.length, 15);
      assert.equal(cells[0], String(row.timeHours));
      assert.equal(cells[1], String(row.timeHours * 60));
      assert.equal(cells[2], row.drugId);
      assert.equal(cells[3], String(row.concentrationMgPerL));
      assert.equal(
        cells[4],
        protocolDrug === "none" ? "0" : String(row.concentrationMgPerL / 0.017),
      );
      assert.equal(cells[5], String(row.netGrowthLog10PerHour));
      assert.equal(cells[6], String(row.latentLog10PopulationDensity));
      assert.equal(cells[7], String(10 ** row.latentLog10PopulationDensity));
      assert.equal(cells[8], String(row.belowDetectionLimit));
      assert.equal(
        cells[9],
        row.detectionLimitLog10 === null ? "" : String(row.detectionLimitLog10),
      );
      assert.equal(cells[10], "m");
      assert.equal(cells[11], "1");
      assert.equal(cells[12], "p");
      assert.equal(cells[13], "1");
      assert.equal(cells[14], "");
      assert.deepEqual(parsed[i + 1], cells);
    }
  }
});

test("E8 projectToJson exports a versioned pretty-printed project snapshot", () => {
  const project = {
    schemaVersion: "1.0.0",
    id: "p1",
    nested: { b: 2, a: 1 },
    list: [1, 2, 3],
  };
  const json = projectToJson(project);
  const parsed = JSON.parse(json);
  assert.equal(parsed.schemaVersion, "1.0.0");
  assert.equal(parsed.kind, "ecolab.project-export");
  assert.match(parsed.exportedAt, /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/);
  assert.ok(!Number.isNaN(Date.parse(parsed.exportedAt)));
  assert.deepEqual(parsed.project, project);
  assert.ok(json.includes("\n  \"schemaVersion\": \"1.0.0\""));
  assert.ok(json.indexOf("\"b\"") < json.indexOf("\"a\""));
  project.id = "changed";
  assert.equal(JSON.parse(json).project.id, "p1");
});

test("E9 downloadBlob sanitizes filenames and drives the anchor download", async () => {
  const cases = [
    ["my file/报告 (1).csv", "my-file-1-.csv"],
    ["plain.csv", "plain.csv"],
    ["a b.csv", "a-b.csv"],
    ["a//b.csv", "a-b.csv"],
    ["报告.csv", "-.csv"],
    ["a_b-c.d.csv", "a_b-c.d.csv"],
    ["a\tb\nc.csv", "a-b-c.csv"],
    ["", ""],
    ["///", "-"],
  ];
  for (const [filename, expected] of cases) {
    await withDownloadStubs((calls) => {
      const blob = new Blob(["x"], { type: "text/plain" });
      const returned = downloadBlob(blob, filename);
      assert.equal(returned, undefined);
      assert.equal(calls.created.length, 1);
      assert.equal(calls.created[0], blob);
      assert.equal(calls.clicks.length, 1);
      assert.equal(calls.clicks[0].href, "blob:test-url");
      assert.equal(calls.clicks[0].download, expected);
      assert.deepEqual(calls.timeouts, [0]);
      assert.deepEqual(calls.revoked, ["blob:test-url"]);
    });
  }
});

test("E10 downloadText wraps text in a typed Blob and downloads it", async () => {
  await withDownloadStubs(async (calls) => {
    const first = downloadText("a,b\n1,2\n", "traj data.csv", "text/csv;charset=utf-8");
    const second = downloadText("{\"a\":1}", "result.json", "application/json;charset=utf-8");
    assert.equal(first, undefined);
    assert.equal(second, undefined);
    assert.equal(calls.created.length, 2);
    assert.ok(calls.created[0] instanceof Blob);
    assert.equal(calls.created[0].type, "text/csv;charset=utf-8");
    assert.equal(await calls.created[0].text(), "a,b\n1,2\n");
    assert.equal(calls.created[1].type, "application/json;charset=utf-8");
    assert.equal(await calls.created[1].text(), "{\"a\":1}");
    assert.equal(calls.clicks[0].download, "traj-data.csv");
    assert.equal(calls.clicks[1].download, "result.json");
    assert.deepEqual(calls.revoked, ["blob:test-url", "blob:test-url"]);
  });
});

test("E11 buildRunManifest derives runId from project time and stamps an ISO timestamp", () => {
  const resolvedModel = minimalExportModel({
    ref: {
      id: "m",
      version: "1",
      implementationId: "impl",
      parameterSetId: "p",
      parameterSetVersion: "1",
    },
    evidenceLevel: "E2",
    conditionMatch: "transferred_calibration",
    capabilityLevel: "L1",
    sourceIds: [],
  });
  const build = (project) =>
    buildRunManifest({
      project,
      resolvedModel,
      request: {},
      result: { model: {}, trajectory: [], diagnostics: {} },
      applicationVersion: "6.2.1",
    });
  const cases = [
    [{ id: "p1", currentTimeMinutes: 1.5 }, "p1-90000"],
    [{ id: "p1", currentTimeMinutes: 0 }, "p1-0"],
    [{ id: "p1", currentTimeMinutes: 0.001 }, "p1-60"],
    [{ id: "my project", currentTimeMinutes: 1.5 }, "my project-90000"],
  ];
  for (const [project, expectedRunId] of cases) {
    const manifest = build(project);
    assert.equal(manifest.runId, expectedRunId);
    assert.match(manifest.createdAt, /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/);
    assert.ok(!Number.isNaN(Date.parse(manifest.createdAt)));
    assert.equal(manifest.application.version, "6.2.1");
    assert.deepEqual(manifest.model, { id: "m", version: "1" });
    assert.equal(manifest.parameterSet.id, "p");
    assert.equal(manifest.parameterSet.version, "1");
    assert.equal(manifest.parameterSet.evidenceLevel, "E2");
    assert.equal(manifest.parameterSet.conditionMatch, "transferred_calibration");
    assert.equal(manifest.parameterSet.capabilityLevel, "L1");
    assert.deepEqual(manifest.parameterSet.sourceIds, []);
    assert.ok(Object.isFrozen(manifest));
    assert.deepEqual(JSON.parse(JSON.stringify(manifest)), manifest);
  }
});

test("E12 projectToJson round-trips random JSON projects", () => {
  const rand = mulberry32(20261228);
  for (let iteration = 0; iteration < 30; iteration++) {
    const project = randomJson(rand);
    const parsed = JSON.parse(projectToJson(project));
    assert.deepStrictEqual(parsed.project, JSON.parse(JSON.stringify(project)));
    assert.match(parsed.exportedAt, /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/);
    assert.ok(!Number.isNaN(Date.parse(parsed.exportedAt)));
    assert.equal(parsed.schemaVersion, "1.0.0");
    assert.equal(parsed.kind, "ecolab.project-export");
  }
});

test("E13 downloadBlob sanitizes arbitrary filenames", async () => {
  const rand = mulberry32(20261229);
  const chars = [
    "a", "Z", "0", "9", ".", "_", "-", " ", "/", "(", ")", "\t", "报", "告", "é", "=", "+", "@",
  ];
  await withDownloadStubs((calls) => {
    const blob = new Blob(["x"]);
    for (let iteration = 0; iteration < 50; iteration++) {
      const length = Math.floor(rand() * 16);
      let filename = "";
      for (let i = 0; i < length; i++) {
        filename += chars[Math.floor(rand() * chars.length)];
      }
      downloadBlob(blob, filename);
      const expected = filename.replace(/[^a-zA-Z0-9._-]+/g, "-");
      assert.equal(calls.clicks[iteration].download, expected);
      assert.match(calls.clicks[iteration].download, /^[a-zA-Z0-9._-]*$/);
      assert.equal(calls.created.length, iteration + 1);
      assert.equal(calls.revoked.length, iteration + 1);
      assert.equal(calls.timeouts.length, iteration + 1);
    }
  });
});

test("E14 trajectoryToCsv round-trips arbitrary drugId strings through CSV escaping", () => {
  const rand = mulberry32(20261230);
  const chars = ["a", "Z", "0", "9", " ", "=", "+", "-", "@", "\"", ",", "\n"];
  const model = minimalExportModel();
  for (let iteration = 0; iteration < 50; iteration++) {
    const length = Math.floor(rand() * 13);
    let value = "";
    for (let i = 0; i < length; i++) {
      value += chars[Math.floor(rand() * chars.length)];
    }
    const csv = trajectoryToCsv(
      { protocol: { drugId: "none" }, trajectory: [minimalRow({ drugId: value })] },
      model,
    );
    const decoded = parseCsv(csv);
    const raw = parseCsvRaw(csv);
    assert.equal(decoded.length, 2);
    assert.equal(raw.length, 2);
    const protectedText = /^[=+\-@]/.test(value) ? `'${value}` : value;
    assert.equal(decoded[1][2], protectedText);
    const expectedRaw = /[",\n]/.test(protectedText)
      ? `"${protectedText.replaceAll("\"", "\"\"")}"`
      : protectedText;
    assert.equal(raw[1][2], expectedRaw);
  }
});
