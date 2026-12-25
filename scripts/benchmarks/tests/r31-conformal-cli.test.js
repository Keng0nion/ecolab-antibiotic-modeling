import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const benchmark = (name) => resolve(rootPath, "scripts/benchmarks", name);

function runCli(scriptPath, args) {
  const result = spawnSync(process.execPath, [scriptPath, ...args], {
    cwd: rootPath,
    encoding: "utf8",
    maxBuffer: 8 * 1024 * 1024,
    timeout: 60_000,
  });
  return { status: result.status, stdout: result.stdout ?? "", stderr: result.stderr ?? "" };
}

test("r31 conformal-cross-condition: dataset consistency and numeric option errors", async () => {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-r31-ccc-"));
  try {
    const output = join(directory, "out.json");
    const cases = [
      [["--replicates", "2", "--target-curves", "11", "--json-out", output], /Condition .* has 12 curves; the panel promises 11\./],
      [["--replicates", "2", "--source-conditions", "24", "--json-out", output], /The panel has 24 conditions; the study needs more than 24\./],
      [["--replicates", "2", "--source-conditions", "abc", "--json-out", output], /--source-conditions must be an integer of at least two\./],
      [["--replicates", "2", "--target-curves", "2.5", "--json-out", output], /--target-curves must be a positive integer\./],
    ];
    for (const [args, pattern] of cases) {
      const result = runCli(benchmark("conformal-cross-condition.js"), args);
      assert.equal(result.status, 1, args.join(" "));
      assert.equal(result.stdout, "", args.join(" "));
      assert.match(result.stderr, pattern, args.join(" "));
      assert.equal(existsSync(output), false, args.join(" "));
    }
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test("r31 conformal-marginal-coverage: non-integer test curves and upper-bound truncation", async () => {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-r31-cmc-"));
  try {
    const output = join(directory, "out.json");
    const invalid = runCli(benchmark("conformal-marginal-coverage.js"), [
      "--replicates", "2", "--test-curves", "abc", "--json-out", output,
    ]);
    assert.equal(invalid.status, 1);
    assert.equal(invalid.stdout, "");
    assert.match(invalid.stderr, /--test-curves must be a positive integer\./);
    assert.equal(existsSync(output), false);

    const large = runCli(benchmark("conformal-marginal-coverage.js"), [
      "--replicates", "2", "--test-curves", "400", "--json-out", output,
    ]);
    assert.equal(large.status, 0, large.stderr);
    const report = JSON.parse(await readFile(output, "utf8"));
    assert.deepEqual(report.configurations.map(({ testUnits }) => testUnits), [304, 299, 289]);
    assert.equal(report.bandShape.testCurveCount, 304);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

test("r31 prediction-band-coverage: non-integer secondary replicate options", async () => {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-r31-pbc-"));
  try {
    const output = join(directory, "out.json");
    const cases = [
      [["--replicates", "2", "--calibration-replicates", "abc", "--json-out", output], /--calibration-replicates must be an integer of at least two\./],
      [["--replicates", "2", "--future-replicates", "2.5", "--json-out", output], /--future-replicates must be a positive integer\./],
    ];
    for (const [args, pattern] of cases) {
      const result = runCli(benchmark("prediction-band-coverage.js"), args);
      assert.equal(result.status, 1, args.join(" "));
      assert.equal(result.stdout, "", args.join(" "));
      assert.match(result.stderr, pattern, args.join(" "));
      assert.equal(existsSync(output), false, args.join(" "));
    }
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});
