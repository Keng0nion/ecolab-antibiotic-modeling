import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/benchmarks/conformal-round-aware.js");

function runStudy(outputPath) {
  execFileSync(process.execPath, [scriptPath, "--replicates", "30", "--json-out", outputPath], {
    cwd: rootPath,
    stdio: "pipe",
  });
  return readFile(outputPath, "utf8");
}

test("round-aware conformal reports three explicitly scoped variants", async () => {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-round-aware-"));
  try {
    const first = await runStudy(join(directory, "first.json"));
    const second = await runStudy(join(directory, "second.json"));
    assert.equal(first, second);
    const report = JSON.parse(first);
    assert.equal(report.kind, "ecolab.conformal-round-aware");
    assert.equal(report.settings.level, 0.8);
    assert.ok(report.dataset.roundIds.length >= 3);
    for (const roundId of report.dataset.roundIds) {
      const entry = report.results[roundId];
      assert.ok(entry.curveCount >= 9);
      for (const mode of ["leaveOneRoundOut", "mondrian", "weighted"]) {
        const block = entry[mode];
        assert.ok(block.coverage >= 0 && block.coverage <= 1);
        assert.ok(block.radius.mean > 0);
        assert.ok(block.standardError >= 0);
        assert.match(block.scope, /DEVELOPMENT_ALREADY_VIEWED/);
        assert.equal(block.pairs % entry.curveCount, 0);
      }
      assert.equal(entry.leaveOneRoundOut.scope, "out_of_pool_cross_round_unweighted_DEVELOPMENT_ALREADY_VIEWED");
      assert.equal(entry.mondrian.scope, "in_pool_category_conditional_same_round_DEVELOPMENT_ALREADY_VIEWED");
      assert.match(entry.weighted.scope, /no_exact_guarantee/);
    }
    // The report must refuse to claim a round random effect from two or three rounds.
    assert.ok(report.limitations.some((line) => /between-round variance/i.test(line)));
    assert.ok(report.limitations.some((line) => /No round random effect/i.test(line)));
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});
