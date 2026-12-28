/**
 * R27 release-contract regression tests.
 *
 * Pins the release manifest hash, dist file counts and byte totals, and the
 * fast rejection paths of scripts/audit-release.js (version, layout and option
 * drift before scientific replay). The full replay path stays covered by
 * scripts/tests/release.test.js; these tests add the drift guards that were
 * missing without duplicating the heavy replay. Application-version
 * assertions derive from package.json, with pinned expectations for 6.2.1,
 * 6.2.2, 6.2.3 and the approved 6.2.4 upgrade, so a deliberate upgrade keeps
 * the contract checks meaningful.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { access, cp, mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import { fileInventory, sha256 } from "../lib/release-utils.js";

const execute = promisify(execFile);
const rootPath = fileURLToPath(new URL("../../", import.meta.url));
const packageJson = JSON.parse(await readFile(resolve(rootPath, "package.json"), "utf8"));
const APPLICATION_VERSION = packageJson.version;
const NEXT_APPLICATION_VERSION = bumpPatch(APPLICATION_VERSION);

const ANALYSIS_VERSION = "2.2.0";
const CORE_VERSION = "2.0.0";
const MODEL_VERSION = "1.0.0";
const TOTAL_BUDGET_BYTES = 10 * 1024 * 1024;
const FILE_BUDGET_BYTES = 5 * 1024 * 1024;
const RELEASE_EXPECTATIONS = {
  "6.2.1": {
    manifestSha256: "396bde9b3a99f776c43264fd5a5dcd0c937da4245adbf37edfe003ddfc52c15b",
    coreFiles: 73,
    coreBytes: 7_679_483,
    webFiles: 107,
    webBytes: 8_275_190,
    totalFiles: 180,
    totalBytes: 15_954_673,
    largestPath: "core/data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json",
    largestBytes: 4_295_960,
  },
  "6.2.2": {
    manifestSha256: "8799792d4a2236c0d70d3d68b75a10007f05e20a6114234d0f4a1645b9846571",
    coreFiles: 73,
    coreBytes: 7_679_483,
    webFiles: 107,
    webBytes: 8_279_146,
    totalFiles: 180,
    totalBytes: 15_958_629,
    largestPath: "core/data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json",
    largestBytes: 4_295_960,
  },
  "6.2.3": {
    manifestSha256: "9936d8005da2ba71918473f84b32356bd20f1334756e44109c2419c5bcb8f7ce",
    coreFiles: 73,
    coreBytes: 7_679_483,
    webFiles: 107,
    webBytes: 8_279_146,
    totalFiles: 180,
    totalBytes: 15_958_629,
    largestPath: "core/data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json",
    largestBytes: 4_295_960,
  },
  "6.2.4": {
    manifestSha256: "6a3a22228e792be287b0c9f51e02049846785205d80b8f11a167b170bb8e17cc",
    coreFiles: 73,
    coreBytes: 7_679_483,
    webFiles: 107,
    webBytes: 8_279_146,
    totalFiles: 180,
    totalBytes: 15_958_629,
    largestPath: "core/data/datasets/figshare-bw25113-growth-v1/figshare-bw25113-growth-v1.json",
    largestBytes: 4_295_960,
  },
};

function bumpPatch(version) {
  const match = /^(\d+)\.(\d+)\.(\d+)$/u.exec(version);
  assert.ok(match, `Unsupported application version: ${version}`);
  return `${match[1]}.${match[2]}.${Number(match[3]) + 1}`;
}

function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/gu, "\\$&");
}

function runNode(args, cwd, timeout = 240_000) {
  return execute(process.execPath, args, {
    cwd,
    timeout,
    maxBuffer: 4 * 1024 * 1024,
  });
}

async function createAuditFixture(t) {
  const fixture = await mkdtemp(resolve(tmpdir(), "ecolab-r27-audit-"));
  t.after(() => rm(fixture, { recursive: true, force: true }));
  await Promise.all(["package.json", "index.html", "scripts", "src"].map(async (path) => {
    await mkdir(dirname(resolve(fixture, path)), { recursive: true });
    await cp(resolve(rootPath, path), resolve(fixture, path), {
      recursive: true,
      filter: (source) => !source.split(/[\\/]/u).includes("tests"),
    });
  }));
  await Promise.all(["docs", "blueprints", "data/examples", "data/datasets"].map((path) =>
    mkdir(resolve(fixture, path), { recursive: true })));
  await writeFile(resolve(fixture, "README.md"), "# Isolated R27 audit fixture\n");
  await mkdir(resolve(fixture, "core"), { recursive: true });
  await writeFile(resolve(fixture, "core/package.json"), `${JSON.stringify({
    name: "@ecolab/scientific-core",
    version: APPLICATION_VERSION,
    private: true,
    type: "module",
  }, null, 2)}\n`);
  await writeFile(resolve(fixture, "core/model.js"), "export {};\n");
  await writeFile(resolve(fixture, "core/analysis.js"), "export {};\n");
  await mkdir(resolve(fixture, "web/src/app/workers"), { recursive: true });
  await writeFile(resolve(fixture, "web/index.html"), "<!doctype html><html><body></body></html>\n");
  await writeFile(resolve(fixture, "web/_headers"),
    "Content-Security-Policy: default-src 'self'; worker-src 'self'; navigate-to 'self' blob:; object-src 'none'\n");
  await writeFile(resolve(fixture, "web/src/app/version.js"),
    `export const APPLICATION_VERSION = "${APPLICATION_VERSION}";\n`);
  await writeFile(resolve(fixture, "web/src/app/workers/analysis-worker.js"), "export {};\n");
  return fixture;
}

function auditArgs(overrides = {}) {
  return [
    "scripts/audit-release.js",
    "--core-dir", overrides.coreDir ?? "core",
    "--web-dir", overrides.webDir ?? "web",
    "--manifest-out", overrides.manifestOut ?? "manifest.sha256",
    ...(overrides.extra ?? []),
  ];
}

async function withMutations(fixture, mutations, run) {
  const originals = new Map();
  for (const { path, transform } of mutations) {
    const file = resolve(fixture, path);
    const current = await readFile(file, "utf8");
    if (!originals.has(file)) originals.set(file, current);
    const changed = transform(current);
    assert.notEqual(changed, current, `${path} mutation must change the file`);
    await writeFile(file, changed);
  }
  try {
    await run();
  } finally {
    for (const [file, text] of originals) await writeFile(file, text);
  }
}

async function withRemovedFile(fixture, path, run) {
  const file = resolve(fixture, path);
  const original = await readFile(file, "utf8");
  await rm(file, { force: true });
  try {
    await run();
  } finally {
    await writeFile(file, original);
  }
}

async function expectAuditRejects(fixture, args, pattern) {
  const manifestPath = resolve(fixture, "manifest.sha256");
  await rm(manifestPath, { force: true });
  await assert.rejects(runNode(args, fixture, 30_000), pattern);
  await assert.rejects(access(manifestPath), (error) => error?.code === "ENOENT");
}

test("release manifest hash, dist file counts and byte totals are pinned", async (t) => {
  const temporaryRoot = await mkdtemp(resolve(tmpdir(), "ecolab-r27-release-"));
  t.after(() => rm(temporaryRoot, { recursive: true, force: true }));
  const corePath = resolve(temporaryRoot, "core");
  const webPath = resolve(temporaryRoot, "web");
  await runNode(["scripts/build-core.js", "--out-dir", corePath], rootPath);
  await runNode(["scripts/build-web.js", "--out-dir", webPath], rootPath);

  const [core, web] = await Promise.all([
    fileInventory(corePath, "core"),
    fileInventory(webPath, "web"),
  ]);
  const coreBytes = core.reduce((sum, file) => sum + file.bytes, 0);
  const webBytes = web.reduce((sum, file) => sum + file.bytes, 0);
  const inventory = [...core, ...web].sort((left, right) => left.path.localeCompare(right.path, "en"));
  const manifest = `${inventory.map(({ sha256: hash, path }) => `${hash}  ${path}`).join("\n")}\n`;
  const manifestSha256 = sha256(manifest);
  const largest = [...inventory].sort((left, right) => right.bytes - left.bytes)[0];
  const expected = RELEASE_EXPECTATIONS[APPLICATION_VERSION];

  if (expected) {
    assert.equal(core.length, expected.coreFiles);
    assert.equal(coreBytes, expected.coreBytes);
    assert.equal(web.length, expected.webFiles);
    assert.equal(webBytes, expected.webBytes);
    assert.equal(core.length + web.length, expected.totalFiles);
    assert.equal(coreBytes + webBytes, expected.totalBytes);
    assert.equal(manifestSha256, expected.manifestSha256);
    assert.equal(largest.path, expected.largestPath);
    assert.equal(largest.bytes, expected.largestBytes);
  } else {
    assert.ok(core.length > 0 && web.length > 0);
    assert.match(manifestSha256, /^[0-9a-f]{64}$/u);
  }

  const lines = manifest.trimEnd().split("\n");
  assert.equal(lines.length, core.length + web.length);
  assert.ok(lines.every((line) => /^[0-9a-f]{64}  (?:core|web)\//u.test(line)));
  const paths = lines.map((line) => line.slice(66));
  assert.deepEqual(paths, [...paths].sort((left, right) => left.localeCompare(right, "en")));
  assert.equal(paths.some((path) => /(?:^|\/)raw(?:\/|$)|(?:^|\/)tests?(?:\/|$)|\.xlsx$/iu.test(path)), false);
  assert.ok(coreBytes <= TOTAL_BUDGET_BYTES);
  assert.ok(webBytes <= TOTAL_BUDGET_BYTES);
  assert.ok(largest.bytes <= FILE_BUDGET_BYTES);

  const [corePackage, coreAnalysisVersion, coreModelVersion, coreRegistry, webVersion] = await Promise.all([
    readFile(resolve(corePath, "package.json"), "utf8").then(JSON.parse),
    readFile(resolve(corePath, "analysis/version.js"), "utf8"),
    readFile(resolve(corePath, "model/version.js"), "utf8"),
    readFile(resolve(corePath, "data/registry/model-definitions.json"), "utf8").then(JSON.parse),
    readFile(resolve(webPath, "src/app/version.js"), "utf8"),
  ]);
  assert.equal(corePackage.name, "@ecolab/scientific-core");
  assert.equal(corePackage.version, APPLICATION_VERSION);
  assert.deepEqual(Object.keys(corePackage.exports).sort(), [".", "./analysis", "./model"]);
  assert.match(coreAnalysisVersion, new RegExp(`ANALYSIS_ENGINE_VERSION = "${escapeRegExp(ANALYSIS_VERSION)}"`, "u"));
  assert.match(coreModelVersion, new RegExp(`ENGINE_VERSION = "${escapeRegExp(CORE_VERSION)}"`, "u"));
  assert.equal(coreRegistry.records.find(({ id }) => id === "ecolab.single-population.regoes-logistic").version, MODEL_VERSION);
  assert.match(webVersion, new RegExp(`APPLICATION_VERSION = "${escapeRegExp(APPLICATION_VERSION)}"`, "u"));
});

test("release audit rejects version, layout and option drift before scientific replay", async (t) => {
  const fixture = await createAuditFixture(t);
  const cases = [
    ["stale package.json version", {
      mutations: [{ path: "package.json", transform: (text) => text.replace(`"version": "${APPLICATION_VERSION}"`, `"version": "${NEXT_APPLICATION_VERSION}"`) }],
    }, new RegExp(`Stage 6\\.2 release must be ${escapeRegExp(APPLICATION_VERSION)}, found ${escapeRegExp(NEXT_APPLICATION_VERSION)}`, "u")],
    ["stale source application version", {
      mutations: [{ path: "src/app/version.js", transform: (text) => text.replace(`"${APPLICATION_VERSION}"`, '"6.2.0"') }],
    }, /Source application version differs from package\.json/],
    ["stale built web application version", {
      mutations: [{ path: "web/src/app/version.js", transform: (text) => text.replace(`"${APPLICATION_VERSION}"`, '"6.2.0"') }],
    }, /Built application version differs from package\.json/],
    ["stale built core package version", {
      mutations: [{ path: "core/package.json", transform: (text) => text.replace(`"version": "${APPLICATION_VERSION}"`, '"version": "6.2.0"') }],
    }, /Built core package version differs from package\.json/],
    ["missing web headers", { remove: "web/_headers" }, /Static deployment headers is missing/],
    ["missing core model entry", { remove: "core/model.js" }, /Core model entry is missing/],
    ["missing core analysis entry", { remove: "core/analysis.js" }, /Core analysis entry is missing/],
    ["missing built module worker", { remove: "web/src/app/workers/analysis-worker.js" }, /Built module Worker is missing/],
    ["unknown option", { args: auditArgs({ extra: ["--bogus"] }) }, /Unknown option: --bogus/],
    ["core directory at project root", { args: auditArgs({ coreDir: "." }) }, /must not resolve to the project root/],
    ["missing core directory", { args: auditArgs({ coreDir: "missing-core" }) }, /Core release directory is missing/],
    ["missing web directory", { args: auditArgs({ webDir: "missing-web" }) }, /Web release directory is missing/],
  ];
  for (const [name, scenario, pattern] of cases) {
    await t.test(name, async () => {
      const args = scenario.args ?? auditArgs();
      if (scenario.mutations) {
        await withMutations(fixture, scenario.mutations, () => expectAuditRejects(fixture, args, pattern));
      } else if (scenario.remove) {
        await withRemovedFile(fixture, scenario.remove, () => expectAuditRejects(fixture, args, pattern));
      } else {
        await expectAuditRejects(fixture, args, pattern);
      }
    });
  }
});
