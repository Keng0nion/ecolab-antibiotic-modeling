/**
 * Inspection-shape tests for `ecolab replay`.
 *
 * Two contracts live here:
 *
 * 1. The command accepts both package shapes — a bare research package and one
 *    wrapped in `{ researchPackage: ... }` — and reports exactly the same
 *    inspection for each. The wrapper is a transport convenience, not a
 *    semantic difference, and the flag only records which shape was read.
 * 2. A malformed package is refused with a stable code instead of being
 *    inspected halfway.
 *
 * Recorded finding: the `?? null` fallbacks on packageId, createdAt, runId,
 * dataset, versions, selfContained and dependencies in replay.js are
 * unreachable through this API. `schemas/research-package.schema.json` makes
 * packageId, createdAt and replay required, and inspection throws before those
 * lines run. They are defensive only; the branch coverage of the file cannot
 * reach 100% without a lenient inspection mode that does not exist.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, readFile, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { runReplayCommand } from "../replay.js";

const exampleUrl = new URL("../../../data/examples/ecolab-stage6-research-6.2.1.json", import.meta.url);

async function withPackage(t, value) {
  const directory = await mkdtemp(join(tmpdir(), "ecolab-replay-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  const path = join(directory, "package.json");
  await writeFile(path, typeof value === "string" ? value : JSON.stringify(value), "utf8");
  return path;
}

test("replay without --package is rejected with a stable code", async () => {
  await assert.rejects(
    runReplayCommand({ packagePath: null }),
    (error) => {
      assert.equal(error.code, "CLI_REPLAY_INPUT");
      assert.match(error.message, /replay requires --package/u);
      return true;
    },
  );
});

test("a package that fails the schema is refused rather than inspected halfway", async (t) => {
  const packagePath = await withPackage(t, { schemaVersion: "1.0.0" });
  await assert.rejects(
    runReplayCommand({ packagePath }),
    (error) => {
      assert.equal(error.code, "RESEARCH_PACKAGE_SCHEMA");
      return true;
    },
  );
});

test("a bare package and the same package wrapped in researchPackage inspect identically", async (t) => {
  const text = await readFile(exampleUrl, "utf8");
  const wrapper = JSON.parse(text);
  const wrappedPath = await withPackage(t, wrapper);
  const barePath = await withPackage(t, wrapper.researchPackage);

  const wrapped = await runReplayCommand({ packagePath: wrappedPath });
  const bare = await runReplayCommand({ packagePath: barePath });

  // The wrapper is recorded, and only the wrapper flag differs.
  assert.equal(wrapped.input.unwrapped, true);
  assert.equal(wrapped.input.unwrappedFrom, "researchPackage");
  assert.equal(bare.input.unwrapped, false);
  assert.equal(bare.input.unwrappedFrom, null);

  // Everything the command reports about the package itself must agree.
  assert.deepEqual(bare.inspection, wrapped.inspection);
  assert.equal(bare.replay, null);
  assert.equal(bare.mode, "inspect");

  // The inspection is populated, not a set of nulls: this is the shape the
  // `?? null` fallbacks would only ever mask.
  assert.equal(typeof wrapped.inspection.packageId, "string");
  assert.equal(typeof wrapped.inspection.createdAt, "string");
  assert.equal(wrapped.inspection.replayable, true);
  assert.ok(wrapped.inspection.versions !== null);
  assert.ok(wrapped.inspection.dataset !== null);
});
