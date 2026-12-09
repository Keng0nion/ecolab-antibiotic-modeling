import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/benchmarks/conformal-selection-transfer.js");

function runStudy(outputPath) {
  execFileSync(process.execPath, [scriptPath, "--replicates", "30", "--json-out", outputPath], {
    cwd: rootPath,
    stdio: "pipe",
  });
  return readFile(outputPath, "utf8");
}

test("selection transfer freezes the rule and keeps test pools out of the ranking", async () => {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-selection-transfer-"));
  try {
    const first = await runStudy(join(directory, "first.json"));
    const second = await runStudy(join(directory, "second.json"));
    assert.equal(first, second);
    const report = JSON.parse(first);
    assert.equal(report.kind, "ecolab.conformal-selection-transfer");
    assert.equal(report.settings.selectedCount, 12);
    assert.equal(report.selectionRule.stratifiedLabels.length, 12);
    assert.equal(report.selectionRule.contiguousLabels.length, 12);
    assert.match(report.selectionRule.frozen, /Test pools never enter the ranking/);
    // The stratified rule really does span a wider deviation range than the bundled block.
    assert.ok(report.selectionRule.stratifiedDeviationRange[1] > report.selectionRule.contiguousDeviationRange[1]);

    for (const armName of ["contiguous", "stratified"]) {
      const arm = report.arms[armName];
      assert.equal(arm.selectedCount, 12);
      assert.ok(arm.radius.mean > 0);
      for (const [poolName, pool] of Object.entries(arm.pools)) {
        assert.ok(pool.curveCount > 0);
        assert.ok(pool.coverage >= 0 && pool.coverage <= 1);
        assert.ok(pool.standardError >= 0);
        assert.match(pool.scope, /DEVELOPMENT_ALREADY_VIEWED/);
      }
      assert.equal(arm.pools.inPoolRemaining.scope, "in_pool_random_split_same_batch_DEVELOPMENT_ALREADY_VIEWED");
      assert.match(arm.pools.round04Cond00007.scope, /out_of_pool/);
      assert.match(arm.pools.round02Panel.scope, /out_of_pool/);
    }
    // The in-pool gain must be visible, otherwise this study measures nothing.
    assert.ok(report.arms.stratified.pools.inPoolRemaining.coverage
      > report.arms.contiguous.pools.inPoolRemaining.coverage);
    // And the out-of-sample pools are reported so the gain is not overclaimed.
    assert.equal(report.interpretation.length, 3);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});
