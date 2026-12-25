/**
 * R29 command smoke tests.
 *
 * Runs the fast command entry points the documentation tells readers to use:
 * `npm run check:version`, `npm run check:syntax`, the `audit:release` wiring
 * and its explicit missing-build failure, `validation/paper_number_check.py`,
 * a tiny `pytest` file, and `validation/run_validation.py --help`.
 *
 * The Python checks skip themselves when no interpreter with numpy, scipy, and
 * pandas is available (the Node coverage job installs none of them). The full
 * `paper_number_check.py --root <R07 evidence>` run is opt-in through
 * ECOLAB_R07_EVIDENCE_ROOT or the default local evidence path, because it reads
 * the multi-megabyte R07 evidence tables and takes several seconds.
 *
 * Heavy commands (full npm test, full pytest, builds, benchmarks) stay outside
 * the suite; the thread runs them under the shared heavy-test lock.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { access, mkdir, mkdtemp, readFile, rm } from "node:fs/promises";
import { homedir, tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../", import.meta.url));
const root = (relativePath) => resolve(rootPath, relativePath);
const packageJson = JSON.parse(await readFile(root("package.json"), "utf8"));
const applicationVersion = packageJson.version.replace(/[.*+?^${}()|[\]\\]/gu, "\\$&");

function runCommand(command, args, { input = null, cwd = rootPath, timeout = 60_000 } = {}) {
  return new Promise((resolveRun, rejectRun) => {
    const child = spawn(command, args, { cwd });
    let stdout = "";
    let stderr = "";
    const timer = setTimeout(() => {
      child.kill("SIGKILL");
      rejectRun(new Error(`Timed out after ${timeout} ms: ${command} ${args.join(" ")}`));
    }, timeout);
    child.stdout.on("data", (chunk) => { stdout += chunk; });
    child.stderr.on("data", (chunk) => { stderr += chunk; });
    child.on("error", (error) => { clearTimeout(timer); rejectRun(error); });
    child.on("close", (code) => {
      clearTimeout(timer);
      resolveRun({ code, stdout, stderr });
    });
    if (input !== null) child.stdin.write(input);
    child.stdin.end();
  });
}

function runNpmScript(name, timeout = 120_000) {
  const npmCli = process.env.npm_execpath;
  if (npmCli && /npm-cli\.js$/u.test(npmCli)) {
    return runCommand(process.execPath, [npmCli, "run", name], { timeout });
  }
  return runCommand(process.platform === "win32" ? "npm.cmd" : "npm", ["run", name], { timeout });
}

let pythonPromise;
function findPython() {
  pythonPromise ??= (async () => {
    const candidates = [
      process.env.ECOLAB_PYTHON,
      "/opt/anaconda3/bin/python3.12",
      "python3.12",
      "python3",
      "python",
    ].filter(Boolean);
    for (const candidate of candidates) {
      try {
        const probe = await runCommand(candidate, ["-c", "import numpy, scipy, pandas; print('ecolab-python-ok')"], { timeout: 30_000 });
        if (probe.code === 0 && probe.stdout.includes("ecolab-python-ok")) return candidate;
      } catch {
        // Try the next candidate.
      }
    }
    return null;
  })();
  return pythonPromise;
}

async function exists(path) {
  try {
    await access(path);
    return true;
  } catch (error) {
    if (error?.code === "ENOENT") return false;
    throw error;
  }
}

test("package.json script wiring points at existing files and keeps the documented chain", async () => {
  const packageJson = JSON.parse(await readFile(root("package.json"), "utf8"));
  const scripts = packageJson.scripts;
  for (const [name, command] of Object.entries(scripts)) {
    for (const match of command.matchAll(/\bnode\s+((?:scripts|bin)\/[A-Za-z0-9_./-]+\.js)/gu)) {
      assert.ok(await exists(match[1]), `${name} points at missing ${match[1]}`);
    }
  }
  assert.equal(scripts["audit:release"], "npm run check:version && node scripts/audit-release.js");
  assert.equal(scripts["check:syntax"], "node scripts/check-syntax.js");
  assert.equal(scripts["check:version"], "node scripts/check-version.js");
  for (const step of ["npm run check:syntax", "npm run check:version", "npm run audit:data", "npm test"]) {
    assert.ok(scripts.check.includes(step), `check must include ${step}`);
  }
  for (const step of ["npm run check", "npm run build:clean", "npm run build:core", "npm run build:web"]) {
    assert.ok(scripts.build.includes(step), `build must include ${step}`);
  }
  for (const step of ["npm run check:public", "npm run build:clean", "npm run build:core", "npm run build:web", "npm run audit:release"]) {
    assert.ok(scripts["build:public"].includes(step), `build:public must include ${step}`);
  }
  const releaseFiles = scripts["test:release"].split(/\s+/u).filter((part) => part.endsWith(".test.js"));
  assert.ok(releaseFiles.length >= 6, "test:release must list the release test files");
  for (const file of releaseFiles) {
    assert.ok(await exists(file), `test:release points at missing ${file}`);
  }
});

test("npm run check:version reports the documented version contract", async () => {
  const run = await runNpmScript("check:version", 60_000);
  assert.equal(run.code, 0, run.stderr);
  assert.match(run.stdout, new RegExp(`Application version ${applicationVersion} is consistent`, "u"));
  assert.match(run.stdout, /Analysis 2\.2\.0 \(ecolab-research-analysis-v2\)/u);
  assert.match(run.stdout, /core 2\.0\.0/u);
  assert.match(run.stdout, /model 1\.0\.0/u);
});

test("npm run check:syntax passes for every JavaScript file under bin, src, and scripts", async () => {
  const run = await runNpmScript("check:syntax", 180_000);
  assert.equal(run.code, 0, run.stderr);
  const match = /Syntax check passed for (\d+) JavaScript files\./u.exec(run.stdout);
  assert.ok(match, run.stdout);
  assert.ok(Number(match[1]) >= 225, `expected at least 225 checked files, saw ${match[1]}`);
});

test("audit:release wiring is explicit and fails clearly when no build exists", async (t) => {
  const temporaryRoot = await mkdtemp(resolve(tmpdir(), "ecolab-r29-audit-"));
  t.after(() => rm(temporaryRoot, { recursive: true, force: true }));
  const core = resolve(temporaryRoot, "core");
  const web = resolve(temporaryRoot, "web");
  await mkdir(core);
  await mkdir(web);
  const missingBuild = await runCommand(process.execPath, [
    "scripts/audit-release.js",
    "--core-dir", core,
    "--web-dir", web,
    "--manifest-out", resolve(temporaryRoot, "release-manifest.sha256"),
  ]);
  assert.equal(missingBuild.code, 1);
  assert.match(missingBuild.stderr, /Core (?:package metadata|model entry|analysis entry) is missing/u);
  const unknownOption = await runCommand(process.execPath, ["scripts/audit-release.js", "--bogus"]);
  assert.equal(unknownOption.code, 1);
  assert.match(unknownOption.stderr, /Unknown option: --bogus/u);

  const built = (await exists(root("dist/core/package.json"))) && (await exists(root("dist/web/index.html")));
  if (!built || process.env.ECOLAB_R29_FULL_AUDIT !== "1") {
    t.diagnostic("set ECOLAB_R29_FULL_AUDIT=1 with dist/ built to run the full npm run audit:release invocation");
    return;
  }
  const run = await runNpmScript("audit:release", 240_000);
  assert.equal(run.code, 0, run.stderr);
  assert.match(run.stdout, new RegExp(`Release audit passed for application ${applicationVersion}`, "u"));
  assert.match(run.stdout, /Markdown files checked: \d+/u);
});

test("paper_number_check.py --help and a missing evidence root behave as documented", async (t) => {
  const python = await findPython();
  if (!python) {
    t.skip("no Python interpreter with numpy, scipy, and pandas is available");
    return;
  }
  const help = await runCommand(python, ["validation/paper_number_check.py", "--help"], { timeout: 60_000 });
  assert.equal(help.code, 0, help.stderr);
  assert.match(help.stdout, /--root ROOT/u);
  assert.match(help.stdout, /--source-root SOURCE_ROOT/u);

  const emptyRoot = await mkdtemp(resolve(tmpdir(), "ecolab-r29-empty-root-"));
  t.after(() => rm(emptyRoot, { recursive: true, force: true }));
  const missing = await runCommand(python, ["validation/paper_number_check.py", "--root", emptyRoot], { timeout: 60_000 });
  assert.equal(missing.code, 1);
  assert.match(missing.stderr, /ERROR .*formal_trials\.csv/u);
});

test("paper_number_check.py passes against the R07 evidence package when it is present", async (t) => {
  const python = await findPython();
  if (!python) {
    t.skip("no Python interpreter with numpy, scipy, and pandas is available");
    return;
  }
  const evidenceRoot = process.env.ECOLAB_R07_EVIDENCE_ROOT
    ?? resolve(homedir(), ".capy/work/r08/r07-evidence/inspection");
  if (!(await exists(resolve(evidenceRoot, "evidence/formal-coverage/formal_trials.csv")))) {
    t.skip(`R07 evidence package not found at ${evidenceRoot}`);
    return;
  }
  const run = await runCommand(python, ["validation/paper_number_check.py", "--root", evidenceRoot], { timeout: 180_000 });
  assert.equal(run.code, 0, run.stderr);
  assert.match(run.stdout, /all manuscript number checks passed/u);
});

test("pytest runs the validation test package and run_validation.py lists its stages", async (t) => {
  const python = await findPython();
  if (!python) {
    t.skip("no Python interpreter with numpy, scipy, and pandas is available");
    return;
  }
  const pytest = await runCommand(python, ["-m", "pytest", "validation/tests/test_paper_number_check.py", "-q"], { timeout: 120_000 });
  assert.equal(pytest.code, 0, pytest.stderr);
  assert.match(pytest.stdout, /3 passed/u);

  const help = await runCommand(python, ["validation/run_validation.py", "--help"], { timeout: 60_000 });
  assert.equal(help.code, 0, help.stderr);
  for (const stage of ["benchmark", "identifiability", "recovery", "coverage", "design", "external", "replicates", "batch", "all"]) {
    assert.match(help.stdout, new RegExp(`\\b${stage}\\b`, "u"), `run_validation.py --help must list ${stage}`);
  }
});
