import { spawn } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { readdir, readFile, rm } from "node:fs/promises";
import { availableParallelism, tmpdir } from "node:os";
import { basename, extname, join, relative, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const rootPath = fileURLToPath(new URL("../", import.meta.url));
const reporterPath = fileURLToPath(new URL("./node-test-reporter.js", import.meta.url));
const timingsPath = resolve(rootPath, "scripts/test-timings.json");
const reporterUrl = pathToFileURL(reporterPath).href;

const DEPENDENCIES = {
  "scripts/tests/claims-ledger.test.js": "scripts/benchmarks/external-model-test.js",
};

// The fast suite is the full discovery minus the heavy integration, replay,
// benchmark and release-audit files. Keep this list in sync with
// docs/test-suites.md; the full suite always runs every discovered file.
const FAST_EXCLUDED_FILES = new Set([
  "scripts/benchmarks/external-model-test.js",
  "scripts/benchmarks/tests/parameter-precision.test.js",
  "scripts/benchmarks/tests/prediction-band-coverage.test.js",
  "scripts/benchmarks/tests/prediction-coverage.test.js",
  "scripts/tests/generate-example-research.test.js",
  "scripts/tests/release.test.js",
  "src/analysis/tests/growth-comparison.test.js",
  "src/analysis/tests/kill-workflow.test.js",
  "src/analysis/tests/od-observation-model-workflow.test.js",
  "src/analysis/tests/research-replay.test.js",
  "src/analysis/tests/research-upgrade.test.js",
  "src/app/tests/research-api-integration.test.js",
  "src/cli/tests/cli.test.js",
  "src/cli/tests/qc-input-contract.test.js",
  "src/cli/tests/replay-inspect.test.js",
  "src/cli/tests/research-rejections.test.js",
]);

const TEST_PATTERNS = [
  /\.test\.(?:c|m)?js$/u,
  /-test\.(?:c|m)?js$/u,
  /_test\.(?:c|m)?js$/u,
  /^test-.*\.(?:c|m)?js$/u,
  /^test\.(?:c|m)?js$/u,
];

function parseArgs(argv) {
  const options = { concurrency: null, shards: null, dryRun: false, verbose: false, noShard: false, suite: "full" };
  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index];
    if (arg === "--dry-run") options.dryRun = true;
    else if (arg === "--verbose") options.verbose = true;
    else if (arg === "--no-shard") options.noShard = true;
    else if (arg === "--fast") options.suite = "fast";
    else if (arg === "--full") options.suite = "full";
    else if (arg === "--help" || arg === "-h") options.help = true;
    else if (arg.startsWith("--suite=")) options.suite = arg.slice("--suite=".length);
    else if (arg === "--suite") options.suite = argv[++index];
    else if (arg.startsWith("--concurrency=")) options.concurrency = Number(arg.slice("--concurrency=".length));
    else if (arg === "--concurrency") options.concurrency = Number(argv[++index]);
    else if (arg.startsWith("--shards=")) options.shards = Number(arg.slice("--shards=".length));
    else if (arg === "--shards") options.shards = Number(argv[++index]);
    else throw new Error(`Unknown argument: ${arg}`);
  }
  return options;
}

function isTestFile(relativePath) {
  const name = basename(relativePath);
  if (TEST_PATTERNS.some((pattern) => pattern.test(name))) return true;
  const segments = relativePath.split("/");
  return segments.slice(0, -1).includes("test") && /\.(?:c|m)?js$/u.test(name);
}

async function discoverTests(directory, prefix = "") {
  const entries = await readdir(directory, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    if (entry.name === "node_modules" || entry.name === ".git") continue;
    const relativePath = prefix ? `${prefix}/${entry.name}` : entry.name;
    const absolutePath = join(directory, entry.name);
    if (entry.isDirectory()) files.push(...await discoverTests(absolutePath, relativePath));
    else if (entry.isFile() && isTestFile(relativePath)) files.push(relativePath);
  }
  return files;
}

function loadTimings() {
  if (!existsSync(timingsPath)) return { files: {}, shards: {}, tests: {} };
  const parsed = JSON.parse(readFileSync(timingsPath, "utf8"));
  return { files: parsed.files ?? {}, shards: parsed.shards ?? {}, tests: parsed.tests ?? {} };
}

function escapeRegex(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/gu, "\\$&");
}

function parseTopLevelTestNames(source) {
  const names = [];
  const pattern = /^test\(\s*(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)')/gmu;
  for (const match of source.matchAll(pattern)) {
    if (match[1] !== undefined) {
      try {
        names.push(JSON.parse(`"${match[1]}"`));
      } catch {
        names.push(match[1]);
      }
    } else {
      names.push(match[2].replace(/\\(['"\\])/gu, "$1"));
    }
  }
  return names;
}

function partition(items, bins) {
  const groups = Array.from({ length: bins }, () => ({ items: [], weight: 0 }));
  for (const item of [...items].sort((left, right) => right.weight - left.weight || left.name.localeCompare(right.name))) {
    const target = groups.reduce((best, group) => (group.weight < best.weight ? group : best), groups[0]);
    target.items.push(item);
    target.weight += item.weight;
  }
  return groups.filter((group) => group.items.length > 0);
}

async function buildJobs(files, timings, options) {
  const jobs = [];
  for (const file of files) {
    const timing = timings.files[file] ?? {};
    const fileWeight = Number(timing.weight_ms ?? 0) || 1;
    const shardCount = options.noShard ? 0 : Number(options.shards ?? timings.shards[file] ?? 0);
    if (shardCount > 1) {
      const source = await readFile(resolve(rootPath, file), "utf8");
      const names = parseTopLevelTestNames(source);
      if (names.length >= shardCount) {
        const testWeights = timings.tests[file] ?? {};
        const items = names.map((name) => ({ name, weight: Number(testWeights[name] ?? 0) || 1 }));
        const groups = partition(items, shardCount);
        for (const [index, group] of groups.entries()) {
          const pattern = `^(?:${group.items.map((item) => escapeRegex(item.name)).join("|")})$`;
          jobs.push({
            file,
            label: `${file} [shard ${index + 1}/${groups.length}]`,
            args: [`--test-name-pattern=${pattern}`, file],
            weight: group.weight,
            shard: `${index + 1}/${groups.length}`,
          });
        }
        continue;
      }
    }
    const weight = file === "scripts/benchmarks/external-model-test.js" ? 1e12 : fileWeight;
    jobs.push({ file, label: file, args: [file], weight, shard: null });
  }
  return jobs.sort((left, right) => right.weight - left.weight || left.label.localeCompare(right.label));
}

function runJob(job, index) {
  const reportPath = join(tmpdir(), `ecolab-test-report-${process.pid}-${index}.json`);
  return new Promise((resolveJob) => {
    const started = Date.now();
    const child = spawn(process.execPath, ["--test", `--test-reporter=${reporterUrl}`, ...job.args], {
      cwd: rootPath,
      env: { ...process.env, ECOLAB_TEST_REPORT: reportPath },
      stdio: ["ignore", "pipe", "pipe"],
    });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (chunk) => { stdout += chunk; });
    child.stderr.on("data", (chunk) => { stderr += chunk; });
    child.on("close", async (code, signal) => {
      let report = null;
      try {
        report = JSON.parse(await readFile(reportPath, "utf8"));
      } catch {
        report = null;
      }
      await rm(reportPath, { force: true });
      resolveJob({
        job,
        code,
        signal,
        durationMs: Date.now() - started,
        report,
        stdout,
        stderr,
      });
    });
  });
}

function printFailure(result) {
  const { job, report, stdout, stderr, code, signal } = result;
  console.error(`\nFAILED: ${job.label} (exit ${code ?? signal})`);
  if (report) {
    for (const record of report.results.filter((item) => item.type === "test:fail")) {
      console.error(`  ✖ ${record.name}`);
      if (record.error?.message) console.error(`    ${record.error.message.split("\n")[0]}`);
      if (record.error?.stack) console.error(record.error.stack.split("\n").slice(1, 6).map((line) => `    ${line.trim()}`).join("\n"));
    }
  }
  if (stdout.trim()) console.error(stdout.trim().split("\n").slice(-40).join("\n"));
  if (stderr.trim()) console.error(stderr.trim().split("\n").slice(-40).join("\n"));
}

async function main() {
  let options;
  try {
    options = parseArgs(process.argv.slice(2));
  } catch (error) {
    console.error(error.message);
    return 2;
  }
  if (options.help) {
    console.log("Usage: node scripts/run-node-tests.js [--suite=fast|full] [--concurrency=N] [--shards=N] [--no-shard] [--dry-run] [--verbose]");
    return 0;
  }
  if (options.suite !== "fast" && options.suite !== "full") {
    console.error("--suite must be fast or full.");
    return 2;
  }
  if (options.concurrency !== null && (!Number.isInteger(options.concurrency) || options.concurrency < 1)) {
    console.error("--concurrency must be a positive integer.");
    return 2;
  }
  if (options.shards !== null && (!Number.isInteger(options.shards) || options.shards < 0)) {
    console.error("--shards must be a non-negative integer.");
    return 2;
  }
  const envConcurrency = process.env.ECOLAB_TEST_CONCURRENCY ? Number(process.env.ECOLAB_TEST_CONCURRENCY) : null;
  if (envConcurrency !== null && (!Number.isInteger(envConcurrency) || envConcurrency < 1)) {
    console.error("ECOLAB_TEST_CONCURRENCY must be a positive integer.");
    return 2;
  }
  const discovered = (await discoverTests(rootPath)).sort();
  const files = options.suite === "fast" ? discovered.filter((file) => !FAST_EXCLUDED_FILES.has(file)) : discovered;
  if (files.length === 0) {
    console.error("No test files discovered.");
    return 1;
  }
  const timings = loadTimings();
  const jobs = await buildJobs(files, timings, options);
  const concurrency = Math.max(1, Math.floor(options.concurrency ?? envConcurrency ?? Math.min(4, Math.max(1, availableParallelism() - 1))));
  if (options.dryRun) {
    console.log(`files=${files.length} jobs=${jobs.length} concurrency=${concurrency} suite=${options.suite}`);
    for (const job of jobs) console.log(`${Math.round(job.weight)}ms\t${job.label}`);
    return 0;
  }

  const started = Date.now();
  const totals = { pass: 0, fail: 0, skipped: 0, todo: 0, cancelled: 0, tests: 0 };
  let next = 0;
  let completed = 0;
  let failedJobs = 0;
  const remainingByFile = new Map();
  for (const job of jobs) remainingByFile.set(job.file, (remainingByFile.get(job.file) ?? 0) + 1);
  const fileDone = new Map();
  const fileWaiters = new Map();
  function markFileDone(file) {
    if (fileDone.has(file)) return;
    fileDone.set(file, true);
    for (const resolveWaiter of fileWaiters.get(file) ?? []) resolveWaiter();
    fileWaiters.delete(file);
  }
  function waitForFile(file) {
    if (fileDone.has(file)) return Promise.resolve();
    return new Promise((resolveWaiter) => {
      const waiters = fileWaiters.get(file) ?? [];
      waiters.push(resolveWaiter);
      fileWaiters.set(file, waiters);
    });
  }

  async function worker() {
    while (next < jobs.length) {
      const index = next;
      next += 1;
      const job = jobs[index];
      const dependency = DEPENDENCIES[job.file];
      if (dependency && remainingByFile.has(dependency)) await waitForFile(dependency);
      const result = await runJob(job, index);
      completed += 1;
      const remaining = (remainingByFile.get(job.file) ?? 1) - 1;
      remainingByFile.set(job.file, remaining);
      if (remaining === 0) markFileDone(job.file);
      const counts = result.report?.counts ?? { pass: 0, fail: 0, skipped: 0, todo: 0, cancelled: 0, tests: 0 };
      for (const key of Object.keys(totals)) totals[key] += Number(counts[key] ?? 0);
      const ok = result.code === 0 && result.report !== null && counts.fail === 0 && counts.cancelled === 0;
      if (!ok) {
        failedJobs += 1;
        printFailure(result);
      }
      if (options.verbose && result.stdout.trim()) console.log(result.stdout.trim());
      if (options.verbose && result.stderr.trim()) console.error(result.stderr.trim());
      const seconds = (result.durationMs / 1000).toFixed(1);
      const suffix = result.job.shard ? ` (${result.job.shard})` : "";
      console.log(`[${String(completed).padStart(3)}/${jobs.length}] ${ok ? "ok" : "FAIL"} ${seconds.padStart(6)}s pass=${counts.pass} fail=${counts.fail} skip=${counts.skipped} ${result.job.file}${suffix}`);
    }
  }

  await Promise.all(Array.from({ length: Math.min(concurrency, jobs.length) }, () => worker()));
  const elapsed = (Date.now() - started) / 1000;
  const sharded = jobs.filter((job) => job.shard).length;
  console.log(`# tests ${totals.tests}`);
  console.log(`# pass ${totals.pass}`);
  console.log(`# fail ${totals.fail}`);
  console.log(`# cancelled ${totals.cancelled}`);
  console.log(`# skipped ${totals.skipped}`);
  console.log(`# todo ${totals.todo}`);
  console.log(`Node tests: ${totals.pass} passed, ${totals.fail} failed, ${totals.cancelled} cancelled, ${totals.skipped} skipped, ${totals.todo} todo in ${elapsed.toFixed(2)}s (suite ${options.suite}, concurrency ${concurrency}, ${files.length} files, ${sharded} shard jobs)`);
  return failedJobs === 0 && totals.fail === 0 && totals.cancelled === 0 ? 0 : 1;
}

process.exitCode = await main();
