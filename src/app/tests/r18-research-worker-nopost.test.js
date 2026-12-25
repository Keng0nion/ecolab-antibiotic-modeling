import test from "node:test";
import assert from "node:assert/strict";

test("research worker bootstrap skips installation when self has no postMessage", async () => {
  const descriptor = Object.getOwnPropertyDescriptor(globalThis, "self");
  Object.defineProperty(globalThis, "self", { value: {}, configurable: true, writable: true });
  try {
    await import("../research/research-worker.js");
    assert.equal(globalThis.self.onmessage, undefined);
  } finally {
    if (descriptor) Object.defineProperty(globalThis, "self", descriptor);
    else delete globalThis.self;
  }
});
