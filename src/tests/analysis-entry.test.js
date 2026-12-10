/**
 * The public research API is one line: src/analysis.js re-exports
 * src/analysis/index.js. Nothing in the Node test suite imports that barrel —
 * the CLI and the app reach into src/analysis/ directly, and the browser build
 * imports the *built copy* under dist/web — so a change that narrowed the
 * barrel to a hand-written name list, or that let two modules collide on a
 * name, would stay invisible until a browser build broke.
 *
 * These tests pin the barrel to the module it re-exports, name for name and
 * binding for binding. They deliberately assert nothing about analysis logic:
 * that belongs to the modules themselves.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const barrel = await import("../../src/analysis.js");
const index = await import("../../src/analysis/index.js");

test("the barrel exports exactly the names the analysis index exports", () => {
  assert.deepEqual(Object.keys(barrel).sort(), Object.keys(index).sort());
  assert.ok(Object.keys(index).length > 0, "the index must export something, or this test proves nothing");
});

test("every barrel export is the index binding itself, not a copy or a wrapper", () => {
  for (const name of Object.keys(index)) {
    assert.equal(barrel[name], index[name], `${name} must be the index binding`);
  }
});

test("the barrel adds no default export", () => {
  // `export *` never invents a default. A hand-written barrel could, and a
  // default export here would silently change how the browser build resolves
  // the entry module.
  assert.equal(Object.hasOwn(barrel, "default"), false);
});

test("the barrel file holds the re-export and nothing else", async () => {
  // docs/coverage-report.md justifies leaving src/analysis.js out of the
  // per-file branch table on the grounds that it has no executable statements.
  // That justification expires the moment someone adds one, so it is checked.
  const source = (await readFile(new URL("../../src/analysis.js", import.meta.url), "utf8")).trim();
  assert.equal(source, 'export * from "./analysis/index.js";');
});
