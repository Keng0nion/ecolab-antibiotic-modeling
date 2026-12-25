import test from "node:test";
import assert from "node:assert/strict";

test("research worker bootstrap installs onmessage, handles envelopes and closes", async () => {
  const descriptor = Object.getOwnPropertyDescriptor(globalThis, "self");
  const messages = [];
  let closed = 0;
  const scope = {
    postMessage(message) { messages.push(message); },
    close() { closed += 1; },
  };
  Object.defineProperty(globalThis, "self", { value: scope, configurable: true, writable: true });
  try {
    await import("../research/research-worker.js");
    assert.equal(typeof scope.onmessage, "function");
    await scope.onmessage({ data: { type: "run", taskId: "t1", task: { kind: "dataset.parse", payload: {} } } });
    assert.equal(scope.onmessage, null);
    assert.equal(closed, 1);
    assert.equal(messages.length, 1);
    assert.equal(messages[0].type, "error");
    assert.equal(messages[0].taskId, "t1");
  } finally {
    if (descriptor) Object.defineProperty(globalThis, "self", descriptor);
    else delete globalThis.self;
  }
});
