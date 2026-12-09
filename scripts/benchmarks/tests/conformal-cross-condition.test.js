import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/benchmarks/conformal-cross-condition.js");

function runStudy(outputPath, extraArgs = []) {
  execFileSync(process.execPath, [scriptPath, "--replicates", "40", "--json-out", outputPath, ...extraArgs], {
    cwd: rootPath,
    stdio: "pipe",
  });
  return readFile(outputPath, "utf8");
}

test("cross-condition study writes a deterministic, well-formed report", async () => {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-cross-condition-"));
  try {
    const first = await runStudy(join(directory, "first.json"));
    const second = await runStudy(join(directory, "second.json"));
    assert.equal(first, second);

    const report = JSON.parse(first);
    assert.equal(report.kind, "ecolab.conformal-cross-condition");
    assert.equal(report.schemaVersion, "1.0.0");
    assert.equal(report.settings.fitUnits, 4);
    assert.equal(report.dataset.timePointCount, 44);
    assert.equal(report.dataset.roundId, "Round02");
    // The panel is the whole point: many conditions in a single round.
    assert.ok(report.dataset.conditionCount >= 20);
    assert.equal(report.dataset.conditionIds.length, report.dataset.conditionCount);
    assert.equal(report.dataset.curveCount, report.dataset.conditionCount * report.settings.targetCurveCount);

    // A single condition cannot express 90% or 95%, and the report must say so rather
    // than silently dropping those levels.
    assert.deepEqual(report.levelSupport.perConditionLevels, [0.8]);
    assert.deepEqual(report.levelSupport.pooledLevels, [0.8, 0.9, 0.95]);
    assert.equal(report.levelSupport.maximumCalibrationUnitsPerCondition, 8);

    assert.equal(report.withinCondition.length, 1);
    assert.equal(report.crossCondition.length, 1);
    assert.equal(report.mixedPool.length, 3);

    const within = report.withinCondition[0];
    const cross = report.crossCondition[0];
    for (const block of [within, cross]) {
      assert.equal(block.level, 0.8);
      assert.equal(block.calibrationUnits, 4);
      assert.ok(block.coverage >= 0 && block.coverage <= 1);
      assert.ok(block.radius.mean > 0);
      assert.ok(block.standardError >= 0);
      assert.ok(block.interval95.lower <= block.interval95.upper);
    }

    // Same-medium calibration must reach nominal; that is the comparator and it would be
    // a defect if it did not.
    assert.ok(within.coverage >= 0.7, `within-condition coverage ${within.coverage} should be near nominal`);
    // Different-medium calibration must fall far short, otherwise this study measures nothing.
    assert.ok(cross.coverage < within.coverage, "cross-condition coverage should be below within-condition coverage");
    // The widening factor is the actionable number, and it must be a real widening.
    assert.ok(cross.requiredRadiusMultiplier > 1);
    assert.equal(cross.perTargetCondition.length, report.dataset.conditionCount);
    for (const entry of cross.perTargetCondition) {
      // At a small replicate count some conditions are never drawn as a target, so an
      // empty bucket is legitimate; it must be reported as null rather than as zero.
      if (entry.pairs === 0) {
        assert.equal(entry.coverage, null);
      } else {
        assert.ok(entry.coverage >= 0 && entry.coverage <= 1);
      }
    }
    // Across all buckets the draws must add up to the tested pairs.
    const bucketPairs = cross.perTargetCondition.reduce((sum, entry) => sum + entry.pairs, 0);
    assert.equal(bucketPairs, cross.replicates * report.settings.targetCurveCount);

    // Pooling across conditions must help, and must not be claimed to fully close the gap.
    for (const block of report.mixedPool) {
      assert.ok(block.coverage >= 0 && block.coverage <= 1);
      assert.ok(block.radius.mean > 0);
      assert.equal(block.sourceConditionCount, report.settings.sourceConditionCount);
    }
    assert.ok(report.mixedPool[0].coverage > cross.coverage, "pooling should improve on naive transfer");

    // The sweep varies only the calibration count, so those entries must stay comparable.
    assert.deepEqual(report.calibrationCountSweep.map((entry) => entry.calibrationUnits), [4, 9, 19]);
    for (const entry of report.calibrationCountSweep) {
      assert.equal(entry.level, 0.8);
      assert.ok(entry.coverage >= 0 && entry.coverage <= 1);
      assert.ok(entry.radius.mean > 0);
    }
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});
