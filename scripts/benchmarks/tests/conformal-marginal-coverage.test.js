import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/benchmarks/conformal-marginal-coverage.js");

function runStudy(outputPath, extraArgs = []) {
  execFileSync(process.execPath, [scriptPath, "--replicates", "20", "--test-curves", "10", "--json-out", outputPath, ...extraArgs], {
    cwd: rootPath,
    stdio: "pipe",
  });
  return readFile(outputPath, "utf8");
}

test("marginal-coverage study writes a deterministic, well-formed report", async () => {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-marginal-"));
  try {
    const first = await runStudy(join(directory, "first.json"));
    const second = await runStudy(join(directory, "second.json"));
    // Same seed, same data, same arguments: the report must be byte-identical.
    assert.equal(first, second);

    const report = JSON.parse(first);
    assert.equal(report.kind, "ecolab.conformal-marginal-coverage");
    assert.equal(report.schemaVersion, "1.0.0");
    assert.equal(report.exchangeability.label, "same_round_same_condition_diagnostic");
    assert.ok(report.dataset.curveCount > 100);
    assert.equal(report.dataset.timePointCount, 44);
    assert.equal(report.configurations.length, 3);
    assert.deepEqual(report.configurations.map(({ level }) => level), [0.8, 0.9, 0.95]);
    for (const configuration of report.configurations) {
      assert.equal(configuration.calibrationUnits, [4, 9, 19][[0.8, 0.9, 0.95].indexOf(configuration.level)]);
      assert.ok(configuration.marginal.coverage >= 0 && configuration.marginal.coverage <= 1);
      assert.ok(configuration.marginal.interval95.lower <= configuration.marginal.coverage);
      assert.ok(configuration.marginal.interval95.upper >= configuration.marginal.coverage);
      assert.ok(configuration.conditional.standardDeviation > 0);
      assert.ok(configuration.radius.mean > 0);
      // Both interval scopes are reported and both bracket the point estimate. Their
      // relative width is asserted in the library test at a replicate count where the
      // cluster-robust standard error is stable; at 20 replicates it is not.
      assert.ok(configuration.marginal.futureOnlyInterval95.lower <= configuration.marginal.coverage);
      assert.ok(configuration.marginal.futureOnlyInterval95.upper >= configuration.marginal.coverage);
    }
    // Shape spreads are reported so the simulation study can cite measured values.
    assert.ok(report.empiricalShape.offsetSd > 0);
    assert.ok(report.empiricalShape.timeShiftSdHours > 0);
    assert.ok(report.empiricalShape.slopeRelativeSd > 0);
    // The bundled twelve are compared against the same block and against the wider condition.
    assert.equal(report.representativeness.bundledCurveCount, 12);
    assert.equal(report.representativeness.fitUnits, 4);
    assert.equal(report.representativeness.calibrationUnits, 4);
    assert.ok(report.representativeness.insideBundledBlock.coverage >= 0);
    assert.ok(report.representativeness.outsideBundledBlock.coverage >= 0);
    // Label adjacency is a proxy diagnostic: the buckets must be present and ordered by distance.
    assert.equal(report.labelAdjacency.buckets.length, 6);
    assert.equal(report.labelAdjacency.buckets[0].labelDistance, "1");
    // The selection comparison uses the same number of curves in both arms.
    assert.equal(report.selection.contiguous.selectedCount, report.selection.stratified.selectedCount);
    assert.equal(report.selection.contiguous.selectedCount, 12);
    // Band shape: the pointwise radius must be below the simultaneous one, and the time-weighted
    // band must be narrower than the constant one while keeping the same claim.
    assert.ok(report.bandShape.pointwise.meanRadius < report.bandShape.simultaneous.radius);
    assert.ok(report.bandShape.widthRatioPointwiseToSimultaneous > 0
      && report.bandShape.widthRatioPointwiseToSimultaneous < 1);
    assert.ok(report.bandShape.timeWeighted.widthRatioToConstant > 0
      && report.bandShape.timeWeighted.widthRatioToConstant < 1);
    assert.equal(report.bandShape.timeWeighted.pointwiseCoverage.profile.length, 44);
    // Gap-curve sensitivity: the 192 short series are excluded from the main study but must be
    // reported, with their shape coefficients and an in-pool coverage measured on available points.
    const gap = report.gapCurveSensitivity;
    assert.equal(gap.gapCurveCount, 192);
    assert.equal(gap.excludedCurveCount, 192);
    assert.ok(Object.keys(gap.observationCountByCurve).every((key) => Number(key) >= 40 && Number(key) <= 43));
    assert.equal(gap.shapeComparison.complete.offset.count + gap.shapeComparison.gap.offset.count, 504);
    assert.ok(gap.coverage.completeCurves.pairs > 0);
    assert.equal(gap.coverage.gapCurvesScoredOnAvailablePoints.pairs, gap.gapCurveCount * gap.replicates);
    for (const value of [gap.coverage.completeCurves.coverage, gap.coverage.gapCurvesScoredOnAvailablePoints.coverage]) {
      assert.ok(value >= 0 && value <= 1);
    }
    assert.match(gap.note, /DEVELOPMENT_ALREADY_VIEWED/);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});
