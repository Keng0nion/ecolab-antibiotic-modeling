import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileInventory, sha256 } from "../lib/release-utils.js";

test("r31 release-utils: fileInventory without a prefix keeps relative paths", async (t) => {
  const directory = await mkdtemp(resolve(tmpdir(), "ecolab-r31-inventory-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  await mkdir(resolve(directory, "nested"), { recursive: true });
  await mkdir(resolve(directory, "empty-dir"), { recursive: true });
  await writeFile(resolve(directory, "a.txt"), "alpha\n");
  await writeFile(resolve(directory, "empty.txt"), "");
  await writeFile(resolve(directory, "nested/b.bin"), Buffer.from([0, 1, 2, 255]));

  const inventory = await fileInventory(directory);
  assert.deepEqual(inventory.map(({ path }) => path), ["a.txt", "empty.txt", "nested/b.bin"]);
  assert.deepEqual(inventory.map(({ relativePath }) => relativePath), ["a.txt", "empty.txt", "nested/b.bin"]);
  for (const entry of inventory) {
    assert.equal(entry.path, entry.relativePath);
    assert.ok(entry.absolutePath.startsWith(directory));
    const content = await readFile(entry.absolutePath);
    assert.equal(entry.bytes, content.length);
    assert.equal(entry.sha256, sha256(content));
    assert.equal(entry.sha256, createHash("sha256").update(content).digest("hex"));
  }
  assert.equal(inventory[1].bytes, 0);
  assert.equal(inventory[1].sha256, sha256(""));

  const emptyPrefix = await fileInventory(directory, "");
  assert.deepEqual(emptyPrefix.map(({ path }) => path), ["a.txt", "empty.txt", "nested/b.bin"]);

  const prefixed = await fileInventory(directory, "release");
  assert.deepEqual(prefixed.map(({ path }) => path), ["release/a.txt", "release/empty.txt", "release/nested/b.bin"]);
  assert.deepEqual(prefixed.map(({ relativePath }) => relativePath), ["a.txt", "empty.txt", "nested/b.bin"]);
  assert.equal(prefixed[0].sha256, sha256("alpha\n"));
});

test("r31 release-utils: fileInventory returns an empty list for an empty directory", async (t) => {
  const directory = await mkdtemp(resolve(tmpdir(), "ecolab-r31-empty-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  assert.deepEqual(await fileInventory(directory), []);
  assert.deepEqual(await fileInventory(directory, "prefix"), []);
});
