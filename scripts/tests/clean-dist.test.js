/**
 * Tests for scripts/clean-dist.js, the first step of every build.
 *
 * The script is four lines long, which is exactly why it is worth pinning: it
 * is the step that decides what a "full build" means. If it ever stopped
 * emptying dist/, a stale artifact from a previous version would survive into
 * the release tree and no other test would notice, because every other test
 * reads dist/ only after the build it just ran.
 *
 * The script resolves dist/ relative to its own file, so each test copies it
 * into a throwaway tree and runs the copy. Nothing under the real repository
 * is touched.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { cp, mkdir, mkdtemp, readdir, rm, stat, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/clean-dist.js");

/** Build a throwaway project root containing a copy of the script. */
async function sandbox() {
  const fixture = await mkdtemp(resolve(tmpdir(), "ecolab-clean-dist-"));
  await mkdir(resolve(fixture, "scripts"), { recursive: true });
  // The copy must be read as an ES module; a bare directory would make Node
  // parse it as CommonJS and fail before the script ran.
  await writeFile(resolve(fixture, "package.json"), '{"type":"module"}\n', "utf8");
  await cp(scriptPath, resolve(fixture, "scripts/clean-dist.js"));
  return fixture;
}

function run(fixture) {
  return execFileSync(process.execPath, [resolve(fixture, "scripts/clean-dist.js")], {
    cwd: fixture,
    stdio: "pipe",
    encoding: "utf8",
  });
}

test("a populated dist/ is emptied and recreated, and its neighbours survive", async () => {
  const fixture = await sandbox();
  try {
    await mkdir(resolve(fixture, "dist/core/nested"), { recursive: true });
    await writeFile(resolve(fixture, "dist/stale-artifact.js"), "old build\n", "utf8");
    await writeFile(resolve(fixture, "dist/core/nested/leftover.json"), "{}\n", "utf8");
    await writeFile(resolve(fixture, "keep.txt"), "must survive\n", "utf8");

    const stdout = run(fixture);

    assert.match(stdout, /Cleaned dist\//);
    assert.deepEqual(await readdir(resolve(fixture, "dist")), [], "dist/ must exist and be empty");
    assert.ok((await stat(resolve(fixture, "dist"))).isDirectory());
    // `rm` is aimed at dist/ alone: a wider target would take the sources with it.
    assert.equal((await stat(resolve(fixture, "keep.txt"))).isFile(), true);
    assert.equal((await stat(resolve(fixture, "scripts/clean-dist.js"))).isFile(), true);
  } finally {
    await rm(fixture, { recursive: true, force: true });
  }
});

test("a missing dist/ is created rather than reported as an error", async () => {
  const fixture = await sandbox();
  try {
    const stdout = run(fixture);
    assert.match(stdout, /Cleaned dist\//);
    assert.deepEqual(await readdir(resolve(fixture, "dist")), []);
  } finally {
    await rm(fixture, { recursive: true, force: true });
  }
});

test("a file sitting where dist/ should be is replaced by a directory", async () => {
  // The failure this guards: a build that crashed while writing dist/ left a
  // regular file behind, and every later build failed on mkdir with EEXIST.
  const fixture = await sandbox();
  try {
    await writeFile(resolve(fixture, "dist"), "not a directory\n", "utf8");
    run(fixture);
    assert.ok((await stat(resolve(fixture, "dist"))).isDirectory(), "dist/ must be a directory after the clean");
    assert.deepEqual(await readdir(resolve(fixture, "dist")), []);
  } finally {
    await rm(fixture, { recursive: true, force: true });
  }
});
