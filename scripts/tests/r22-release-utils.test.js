import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileInventory, sha256 } from "../lib/release-utils.js";

test("fileInventory derives byte length and SHA-256 from one read per file", async (t) => {
  const directory = await mkdtemp(resolve(tmpdir(), "ecolab-r22-inventory-"));
  t.after(() => rm(directory, { recursive: true, force: true }));
  await mkdir(resolve(directory, "nested"), { recursive: true });
  const text = "héllo\n";
  const binary = Buffer.from([0, 1, 2, 255]);
  await writeFile(resolve(directory, "a.txt"), text);
  await writeFile(resolve(directory, "nested/b.bin"), binary);
  const inventory = await fileInventory(directory, "prefix");
  assert.deepEqual(inventory.map(({ path }) => path), ["prefix/a.txt", "prefix/nested/b.bin"]);
  assert.equal(inventory[0].relativePath, "a.txt");
  assert.equal(inventory[1].relativePath, "nested/b.bin");
  assert.equal(inventory[0].bytes, Buffer.byteLength(text));
  assert.equal(inventory[0].bytes, 7);
  assert.equal(inventory[0].sha256, createHash("sha256").update(text).digest("hex"));
  assert.equal(inventory[1].bytes, binary.length);
  assert.equal(inventory[1].sha256, sha256(binary));
});
