import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/benchmarks/conformal-round-transfer.js");

function runStudy(outputPath, extraArgs = []) {
  execFileSync(process.execPath, [scriptPath, "--replicates", "20", "--json-out", outputPath, ...extraArgs], {
    cwd: rootPath,
    stdio: "pipe",
  });
  return readFile(outputPath, "utf8");
}

test("round-transfer study writes a deterministic, well-formed report", async () => {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-round-transfer-"));
  try {
    const first = await runStudy(join(directory, "first.json"));
    const second = await runStudy(join(directory, "second.json"));
    assert.equal(first, second);

    const report = JSON.parse(first);
    assert.equal(report.kind, "ecolab.conformal-round-transfer");
    assert.equal(report.schemaVersion, "1.0.0");
    assert.equal(report.settings.level, 0.8);
    assert.equal(report.settings.fitUnits, 4);
    assert.equal(report.settings.calibrationUnits, 4);
    assert.equal(report.dataset.conditionId, "Cond00007");
    assert.equal(report.dataset.timePointCount, 44);
    // Cond00007 is the only admitted condition that appears in more than one round.
    assert.ok(report.dataset.rounds.length >= 2);
    assert.equal(report.results.length, report.dataset.rounds.length);
    for (const entry of report.results) {
      assert.ok(entry.curveCount >= report.settings.fitUnits + report.settings.calibrationUnits);
      assert.ok(entry.withinRound.coverage >= 0 && entry.withinRound.coverage <= 1);
      assert.ok(entry.withinRound.radius.mean > 0);
      // Every source round is transferred to every other round.
      assert.equal(entry.crossRound.length, report.dataset.rounds.length - 1);
      for (const transfer of entry.crossRound) {
        assert.notEqual(transfer.targetRound, entry.sourceRound);
        assert.ok(transfer.coverage >= 0 && transfer.coverage <= 1);
        assert.ok(transfer.pairs > 0);
      }
    }
    // Mixed-pool entries cover every unordered round pair.
    const roundCount = report.dataset.rounds.length;
    assert.equal(report.mixedPool.length, (roundCount * (roundCount - 1)) / 2);
    for (const entry of report.mixedPool) {
      assert.equal(entry.rounds.length, 2);
      assert.ok(entry.mixedPool.radius.mean > 0);
    }
    // The summary aggregates the same entries, so its pair counts must add up.
    const withinPairs = report.results.reduce((sum, entry) => sum + entry.withinRound.pairs, 0);
    const crossPairs = report.results.reduce((sum, entry) => sum + entry.crossRound.reduce((inner, transfer) => inner + transfer.pairs, 0), 0);
    assert.equal(report.summary.withinRoundCoverage.pairs, withinPairs);
    assert.equal(report.summary.crossRoundCoverage.pairs, crossPairs);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});
