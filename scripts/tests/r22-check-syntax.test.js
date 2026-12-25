import test from "node:test";
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { cp, mkdir, mkdtemp, readdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { extname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

const execute = promisify(execFile);
const rootPath = fileURLToPath(new URL("../../", import.meta.url));

async function listJavaScript(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const fullPath = resolve(directory, entry.name);
    if (entry.isDirectory()) files.push(...await listJavaScript(fullPath));
    else if (entry.isFile() && extname(entry.name) === ".js") files.push(fullPath);
  }
  return files;
}

test("check-syntax reports every JavaScript file under bin, src and scripts", async () => {
  const expected = (await Promise.all(
    ["bin", "src", "scripts"].map((root) => listJavaScript(resolve(rootPath, root))),
  )).flat().length;
  const { stdout } = await execute(process.execPath, ["scripts/check-syntax.js"], { cwd: rootPath, timeout: 60_000 });
  assert.equal(stdout, `Syntax check passed for ${expected} JavaScript files.\n`);
});

test("check-syntax rejects a syntax error and accepts shebang modules in a fixture", async (t) => {
  const fixture = await mkdtemp(resolve(tmpdir(), "ecolab-r22-syntax-"));
  t.after(() => rm(fixture, { recursive: true, force: true }));
  await Promise.all(["scripts", "src", "bin"].map((path) => mkdir(resolve(fixture, path), { recursive: true })));
  await writeFile(resolve(fixture, "package.json"), '{"type":"module"}\n');
  await cp(resolve(rootPath, "scripts/check-syntax.js"), resolve(fixture, "scripts/check-syntax.js"));
  await writeFile(resolve(fixture, "src/good.js"), "export const good = await Promise.resolve(1);\nexport const here = import.meta.url;\n");
  await writeFile(resolve(fixture, "bin/tool.js"), "#!/usr/bin/env node\nexport const tool = 1;\n");
  await writeFile(resolve(fixture, "src/bad.js"), "export const bad = ;\n");
  await assert.rejects(execute(process.execPath, ["scripts/check-syntax.js"], { cwd: fixture, timeout: 60_000 }), (error) => {
    assert.equal(error.code, 1);
    assert.match(error.stderr, /src\/bad\.js/);
    assert.match(error.stderr, /SyntaxError/);
    assert.doesNotMatch(error.stderr, /src\/good\.js/);
    return true;
  });
  await rm(resolve(fixture, "src/bad.js"));
  const { stdout } = await execute(process.execPath, ["scripts/check-syntax.js"], { cwd: fixture, timeout: 60_000 });
  assert.equal(stdout, "Syntax check passed for 3 JavaScript files.\n");
});
