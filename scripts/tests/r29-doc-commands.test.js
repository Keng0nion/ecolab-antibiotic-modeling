/**
 * R29 documentation command and example smoke tests.
 *
 * The documentation quotes many commands, paths, and runnable examples. This
 * file keeps the cheap, deterministic half of that contract honest:
 *
 *   1. every `npm run <script>`, `node <entry>`, `python <entry>`, `pytest
 *      <path>`, `bash <script>`, and `Rscript <file>` named in the READMEs,
 *      SOURCE-README, validation/README, and docs/*.md resolves to a real
 *      script, file, or package.json entry;
 *   2. the three README language variants carry the same runnable ES module
 *      example, and that example actually runs against the repository
 *      registries;
 *   3. the CLI commands and the simulation-plan JSON example documented in
 *      docs/cli.md run through bin/ecolab.js;
 *   4. local Markdown links in the README variants, SOURCE-README, and
 *      validation/README resolve (audit-release.js covers README.md, docs/,
 *      blueprints/, data/examples/, and data/datasets/ only).
 *
 * Heavy commands (full npm test, full pytest, builds, benchmarks) are not run
 * here; scripts/tests/r29-command-smoke.test.js covers the fast command
 * entry points and skips Python-dependent checks when the interpreter or its
 * scientific stack is unavailable.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { access, readFile, readdir } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../", import.meta.url));
const root = (relativePath) => resolve(rootPath, relativePath);

function runNode(args, { input = null, cwd = rootPath, timeout = 30_000 } = {}) {
  return new Promise((resolveRun, rejectRun) => {
    const child = spawn(process.execPath, args, { cwd });
    let stdout = "";
    let stderr = "";
    const timer = setTimeout(() => {
      child.kill("SIGKILL");
      rejectRun(new Error(`Timed out after ${timeout} ms: node ${args.join(" ")}`));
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

async function exists(relativePath) {
  try {
    await access(root(relativePath));
    return true;
  } catch (error) {
    if (error?.code === "ENOENT") return false;
    throw error;
  }
}

async function documentationFiles() {
  const docsDirectory = root("docs");
  const nested = await readdir(docsDirectory, { recursive: true });
  const docs = nested
    .map((entry) => String(entry).split("\\").join("/"))
    .filter((entry) => entry.endsWith(".md"))
    .sort()
    .map((entry) => `docs/${entry}`);
  return ["README.md", "README.en.md", "README.ja.md", "SOURCE-README.md", "validation/README.md", ...docs];
}

function matches(text, pattern) {
  return [...text.matchAll(pattern)].map((match) => match[1]);
}

function isPlaceholder(value) {
  return /[<*{}]|\.\.\.|^path\/to\//u.test(value);
}

test("every npm script named in the documentation exists in package.json", async () => {
  const packageJson = JSON.parse(await readFile(root("package.json"), "utf8"));
  const scripts = new Set(Object.keys(packageJson.scripts));
  const missing = [];
  for (const file of await documentationFiles()) {
    const text = await readFile(root(file), "utf8");
    for (const name of matches(text, /\bnpm run ([A-Za-z0-9:_-]+)/gu)) {
      if (!scripts.has(name)) missing.push(`${file}: npm run ${name}`);
    }
  }
  assert.deepEqual(missing, [], `documented npm scripts missing from package.json:\n${missing.join("\n")}`);
});

test("every node, python, pytest, shell, and R entry point named in the documentation exists", async () => {
  const missing = [];
  const check = async (file, value, label) => {
    if (isPlaceholder(value) || value.startsWith("-")) return;
    if (!(await exists(value))) missing.push(`${file}: ${label} ${value}`);
  };
  for (const file of await documentationFiles()) {
    const text = await readFile(root(file), "utf8");
    for (const value of matches(text, /\bnode\s+((?:scripts|bin|src|validation)\/[A-Za-z0-9_./-]+\.js)/gu)) {
      await check(file, value, "node");
    }
    for (const value of matches(text, /\bnode\s+--test\s+((?:scripts|bin|src|validation)\/[A-Za-z0-9_./-]+\.js)/gu)) {
      await check(file, value, "node --test");
    }
    for (const value of matches(text, /\bpython3?(?:\.12)?\s+((?:validation|scripts)\/[A-Za-z0-9_./-]+\.py)/gu)) {
      await check(file, value, "python");
    }
    for (const value of matches(text, /\bpytest\s+((?:validation|scripts|src)\/[A-Za-z0-9_./*-]+)/gu)) {
      await check(file, value, "pytest");
    }
    for (const value of matches(text, /\bpython3?(?:\.12)?\s+-m\s+pytest\s+((?:validation|scripts|src)\/[A-Za-z0-9_./*-]+)/gu)) {
      await check(file, value, "python -m pytest");
    }
    for (const value of matches(text, /\b(?:bash|sh)\s+(?:-n\s+)?((?:validation|scripts|research-audit)\/[A-Za-z0-9_./-]+\.sh)/gu)) {
      await check(file, value, "shell");
    }
    for (const value of matches(text, /\bRscript\s+((?:research-audit|validation|scripts)\/[A-Za-z0-9_./-]+\.R)/gu)) {
      await check(file, value, "Rscript");
    }
  }
  assert.deepEqual(missing, [], `documented entry points missing from the repository:\n${missing.join("\n")}`);
});

test("every validation stage named in the documentation is accepted by run_validation.py", async () => {
  const source = await readFile(root("validation/run_validation.py"), "utf8");
  const declaration = /STAGES\s*=\s*\(([^)]+)\)/u.exec(source);
  assert.ok(declaration, "validation/run_validation.py must declare STAGES");
  const stages = new Set([...declaration[1].matchAll(/"([a-z]+)"/gu)].map((match) => match[1]));
  assert.ok(stages.size >= 6, `expected at least six stages, found ${[...stages].join(", ")}`);
  const documented = new Set();
  for (const file of await documentationFiles()) {
    const text = await readFile(root(file), "utf8");
    for (const stage of matches(text, /\bpython3?(?:\.12)?\s+validation\/run_validation\.py\s+([a-z]+)/gu)) {
      documented.add(stage);
      if (stage !== "all") assert.ok(stages.has(stage), `${file}: unknown validation stage ${stage}`);
    }
  }
  assert.ok(documented.has("all"), "validation/README.md must document the all stage");
  for (const stage of ["benchmark", "identifiability", "recovery", "coverage", "design", "external"]) {
    assert.ok(documented.has(stage), `validation/README.md must document the ${stage} stage`);
  }
});

test("the three README language variants share one runnable ES module example", async () => {
  const blocks = await Promise.all(["README.md", "README.en.md", "README.ja.md"].map(async (file) => {
    const text = await readFile(root(file), "utf8");
    return [...text.matchAll(/```js\n([\s\S]*?)\n```/gu)].map((match) => match[1]);
  }));
  for (const [index, file] of ["README.md", "README.en.md", "README.ja.md"].entries()) {
    assert.equal(blocks[index].length, 1, `${file} must contain exactly one js example block`);
  }
  assert.equal(blocks[1][0], blocks[0][0], "README.en.md js example drifted from README.md");
  assert.equal(blocks[2][0], blocks[0][0], "README.ja.md js example drifted from README.md");
});

test("the README ES module example runs against the repository registries", async () => {
  const text = await readFile(root("README.md"), "utf8");
  const example = [...text.matchAll(/```js\n([\s\S]*?)\n```/gu)][0][1];
  const run = await runNode(["--input-type=module"], { input: example, timeout: 30_000 });
  assert.equal(run.code, 0, run.stderr);
  assert.match(run.stdout, /timeHours/u);
  assert.match(run.stdout, /latentLog10PopulationDensity/u);
  assert.match(run.stdout, /'ciprofloxacin'/u);
  assert.match(run.stdout, /│ 2\s+│ 1\s+│ 'ciprofloxacin' │ 0\.068\s+│/u);
});

test("documented CLI subcommands answer help and info reports the version contract", async () => {
  const help = await runNode(["bin/ecolab.js", "help"]);
  assert.equal(help.code, 0, help.stderr);
  const commands = ["info", "simulate", "qc", "research", "replay", "task", "serve", "help"];
  for (const command of commands) {
    assert.match(help.stdout, new RegExp(`\\b${command}\\b`, "u"), `help must list ${command}`);
  }
  for (const command of commands.filter((name) => name !== "help")) {
    const result = await runNode(["bin/ecolab.js", "help", command]);
    assert.equal(result.code, 0, `help ${command}: ${result.stderr}`);
    assert.match(result.stdout, new RegExp(`ecolab ${command}`, "u"));
  }
  const info = await runNode(["bin/ecolab.js", "info"]);
  assert.equal(info.code, 0, info.stderr);
  const document = JSON.parse(info.stdout);
  assert.equal(document.kind, "ecolab.cli.info");
  const packageJson = JSON.parse(await readFile(root("package.json"), "utf8"));
  assert.equal(document.application.version, packageJson.version);
  const listed = document.commands.map((entry) => entry.name);
  for (const command of commands.filter((name) => name !== "help")) {
    assert.ok(listed.includes(command), `info.commands must include ${command}`);
  }
});

test("the docs/cli.md simulation plan example runs through the CLI", async () => {
  const text = await readFile(root("docs/cli.md"), "utf8");
  const block = /```json\n([\s\S]*?)\n```/u.exec(text);
  assert.ok(block, "docs/cli.md must contain a json example block");
  const plan = JSON.parse(block[1]);
  assert.equal(plan.kind, "ecolab.simulation-plan");
  assert.equal(plan.id, "demo");
  const run = await runNode(["bin/ecolab.js", "simulate", "--plan", "-"], { input: block[1] });
  assert.equal(run.code, 0, run.stderr);
  const document = JSON.parse(run.stdout);
  assert.equal(document.kind, "ecolab.cli.simulation");
  assert.equal(document.mode, "plan");
  assert.equal(document.plans[0].label, "demo");
});

test("every CLI course preset named in docs/cli.md runs", async () => {
  const text = await readFile(root("docs/cli.md"), "utf8");
  const line = text.split("\n").find((entry) => entry.includes("`--preset`"));
  assert.ok(line, "docs/cli.md must document --preset");
  const presets = [...line.matchAll(/`([a-z][a-z-]+)`/gu)].map((match) => match[1])
    .filter((name) => name !== "--preset");
  assert.deepEqual(presets, ["run-control", "run-zmic", "run-high", "run-washout", "compare-drugs"]);
  for (const preset of presets) {
    const run = await runNode(["bin/ecolab.js", "simulate", "--preset", preset], { timeout: 30_000 });
    assert.equal(run.code, 0, `${preset}: ${run.stderr}`);
    const document = JSON.parse(run.stdout);
    assert.equal(document.kind, "ecolab.cli.simulation");
    assert.equal(document.preset, preset);
  }
});

test("local Markdown links resolve in the README variants, SOURCE-README, and validation/README", async () => {
  const files = ["README.en.md", "README.ja.md", "SOURCE-README.md", "validation/README.md"];
  const broken = [];
  for (const file of files) {
    const text = await readFile(root(file), "utf8");
    for (const match of text.matchAll(/!?\[[^\]]*\]\(([^)]+)\)/gu)) {
      let target = match[1].trim();
      if (target.startsWith("<") && target.endsWith(">")) target = target.slice(1, -1);
      target = target.split(/\s+["']/u, 1)[0];
      if (/^(?:https?:|mailto:|tel:|data:)/iu.test(target) || target.startsWith("#")) continue;
      const pathPart = target.split("#", 1)[0].split("?", 1)[0];
      if (!pathPart) continue;
      const resolved = resolve(dirname(root(file)), decodeURIComponent(pathPart));
      try {
        await access(resolved);
      } catch (error) {
        if (error?.code !== "ENOENT") throw error;
        broken.push(`${file} -> ${target}`);
      }
    }
  }
  assert.deepEqual(broken, [], `broken local Markdown links:\n${broken.join("\n")}`);
});

test("key repository paths quoted by the READMEs exist", async () => {
  const paths = [
    "data/registry/model-definitions.json",
    "data/registry/parameter-sets.json",
    "data/registry/sources.json",
    "schemas/simulation-plan.schema.json",
    "paper/main.pdf",
    "paper/main.typ",
    "paper/README.md",
    "docs/screenshot.png",
    "docs/cli.md",
    "docs/data-candidate-review.md",
    "docs/release-checklist.md",
    "docs/prediction-band-coverage.md",
    "validation/README.md",
    "validation/requirements.txt",
    "validation/requirements-lock.txt",
    "validation/run_validation.py",
    "validation/paper_number_check.py",
    "validation/research_replication/README.md",
    "validation/research_replication/run_r07.sh",
  ];
  const missing = [];
  for (const path of paths) {
    if (!(await exists(path))) missing.push(path);
  }
  assert.deepEqual(missing, [], `documented paths missing:\n${missing.join("\n")}`);
});
