import test from "node:test";
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

const execute = promisify(execFile);
const rootPath = fileURLToPath(new URL("../../", import.meta.url));

test("check-version keeps its exact release identity output", async () => {
  const { stdout, stderr } = await execute(process.execPath, ["scripts/check-version.js"], { cwd: rootPath, timeout: 60_000 });
  assert.equal(stderr, "");
  assert.equal(
    stdout,
    "Application version 6.2.1 is consistent; package.json is authoritative. Analysis 2.2.0 (ecolab-research-analysis-v2); core 2.0.0; model 1.0.0.\n",
  );
});
