import test from "node:test";
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

const execute = promisify(execFile);
const rootPath = fileURLToPath(new URL("../../", import.meta.url));

test("check-version keeps its exact release identity output", async () => {
  const packageJson = JSON.parse(await readFile(new URL("../../package.json", import.meta.url), "utf8"));
  const { stdout, stderr } = await execute(process.execPath, ["scripts/check-version.js"], { cwd: rootPath, timeout: 60_000 });
  assert.equal(stderr, "");
  assert.equal(
    stdout,
    `Application version ${packageJson.version} is consistent; package.json is authoritative. Analysis 2.2.0 (ecolab-research-analysis-v2); core 2.0.0; model 1.0.0.\n`,
  );
});
