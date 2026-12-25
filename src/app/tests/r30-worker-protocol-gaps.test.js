import test from "node:test";
import assert from "node:assert/strict";
import {
  TaskProtocolError,
  assertCancelledEnvelope,
  assertErrorEnvelope,
  assertJsonSafe,
  assertProgressEnvelope,
  assertResultEnvelope,
  assertRunEnvelope,
  assertSerializedError,
  assertTask,
  assertWorkerEnvelope,
  createErrorMessage,
  createProgressMessage,
  createResultMessage,
  createRunMessage,
  serializeError,
} from "../workers/task-protocol.js";

function progress(overrides = {}) {
  return {
    type: "progress",
    taskId: "task-1",
    phase: "evaluate",
    completed: 1,
    total: 2,
    fraction: 0.5,
    ...overrides,
  };
}

test("envelope type checks reject mismatched types with INVALID_MESSAGE_TYPE", () => {
  assert.throws(
    () => assertRunEnvelope({ type: "result", taskId: "task-1", task: { kind: "analysis.evaluate", payload: {} } }),
    { code: "INVALID_MESSAGE_TYPE", path: "type" },
  );
  assert.throws(
    () => assertProgressEnvelope(progress({ type: "result" })),
    { code: "INVALID_MESSAGE_TYPE", path: "type" },
  );
  assert.throws(
    () => assertResultEnvelope({ type: "progress", taskId: "task-1", result: {} }),
    { code: "INVALID_MESSAGE_TYPE", path: "type" },
  );
  assert.throws(
    () => assertErrorEnvelope({ type: "cancelled", taskId: "task-1", error: { name: "Error", message: "x" } }),
    { code: "INVALID_MESSAGE_TYPE", path: "type" },
  );
  assert.throws(
    () => assertCancelledEnvelope({ type: "error", taskId: "task-1" }),
    { code: "INVALID_MESSAGE_TYPE", path: "type" },
  );
});

test("JSON safety rejects non-plain objects while accepting null-prototype records", () => {
  assert.throws(() => assertJsonSafe(new Date()), { code: "NON_JSON_OBJECT" });
  assert.throws(() => assertJsonSafe(new Map()), { code: "NON_JSON_OBJECT" });
  assert.throws(() => assertJsonSafe(Object.create({ inherited: 1 })), { code: "NON_JSON_OBJECT" });
  assert.throws(() => createResultMessage("task-1", new Date()), { code: "NON_JSON_OBJECT" });

  const nullPrototype = Object.create(null);
  nullPrototype.value = 3;
  assert.equal(assertJsonSafe(nullPrototype), nullPrototype);
  assert.deepEqual(createResultMessage("task-1", nullPrototype).result, { value: 3 });
});

test("progress envelopes validate phase, counts, range, fraction, and detail", () => {
  for (const phase of [5, "", " evaluate "]) {
    assert.throws(() => assertProgressEnvelope(progress({ phase })), {
      code: "INVALID_PROGRESS_PHASE",
      path: "phase",
    });
  }
  for (const completed of [-1, 1.5, "1"]) {
    assert.throws(() => assertProgressEnvelope(progress({ completed })), {
      code: "INVALID_PROGRESS_COUNT",
      path: "completed",
    });
  }
  for (const total of [0, -1, 1.5, "2"]) {
    assert.throws(() => assertProgressEnvelope(progress({ total })), {
      code: "INVALID_PROGRESS_COUNT",
      path: "total",
    });
  }
  assert.throws(
    () => assertProgressEnvelope(progress({ completed: 2, total: 1, fraction: 2 })),
    { code: "INVALID_PROGRESS_RANGE", path: "completed" },
  );
  for (const fraction of ["0.5", Number.NaN, -0.1, 1.1]) {
    assert.throws(() => assertProgressEnvelope(progress({ fraction })), {
      code: "INVALID_PROGRESS_FRACTION",
      path: "fraction",
    });
  }
  assert.throws(
    () => assertProgressEnvelope(progress({ detail: { callback: () => 1 } })),
    { code: "NON_JSON_VALUE" },
  );
  const cyclic = {};
  cyclic.self = cyclic;
  assert.throws(
    () => assertProgressEnvelope(progress({ detail: cyclic })),
    { code: "CYCLIC_VALUE" },
  );

  assert.deepEqual(assertProgressEnvelope(progress({ completed: 0, total: 1, fraction: 0, detail: null })), progress({
    completed: 0,
    total: 1,
    fraction: 0,
    detail: null,
  }));
  assert.equal(assertProgressEnvelope(progress({ completed: 2, total: 2, fraction: 1 })).fraction, 1);
});

test("serialized error validation rejects malformed optional and required fields", () => {
  assert.throws(() => assertSerializedError({ name: "", message: "m" }), {
    code: "INVALID_SERIALIZED_ERROR",
    path: "error.name",
  });
  assert.throws(() => assertSerializedError({ name: 5, message: "m" }), {
    code: "INVALID_SERIALIZED_ERROR",
    path: "error.name",
  });
  assert.throws(() => assertSerializedError({ name: "E", message: 5 }), {
    code: "INVALID_SERIALIZED_ERROR",
    path: "error.message",
  });
  assert.throws(() => assertSerializedError({ name: "E", message: "m", code: 5 }), {
    code: "INVALID_SERIALIZED_ERROR",
    path: "error.code",
  });
  assert.throws(() => assertSerializedError({ name: "E", message: "m", path: 5 }), {
    code: "INVALID_SERIALIZED_ERROR",
    path: "error.path",
  });
  assert.throws(() => assertSerializedError({ name: "E", message: "m", offset: 1.5 }), {
    code: "INVALID_SERIALIZED_ERROR",
    path: "error.offset",
  });
  assert.throws(() => assertSerializedError({ name: "E", message: "m", offset: "1" }), {
    code: "INVALID_SERIALIZED_ERROR",
    path: "error.offset",
  });
  assert.throws(() => assertSerializedError({ name: "E", message: "m", expected: () => 1 }), {
    code: "NON_JSON_VALUE",
  });
  assert.throws(() => assertSerializedError({ name: "E", message: "m", stack: "x" }), {
    code: "INVALID_ENVELOPE_KEYS",
  });
  assert.throws(() => assertSerializedError(null), { code: "INVALID_ENVELOPE_OBJECT" });

  const valid = {
    name: "E",
    message: "m",
    code: "C",
    path: null,
    offset: null,
    expected: 1,
    actual: 2,
    details: { ok: true },
  };
  assert.equal(assertSerializedError(valid), valid);
  assert.equal(assertSerializedError({ name: "E", message: "m", path: "x", offset: 0 }).offset, 0);
});

test("worker envelope rejects non-plain messages and unknown types", () => {
  for (const message of [null, [], "message", 5, new Date()]) {
    assert.throws(() => assertWorkerEnvelope(message), { code: "INVALID_ENVELOPE_OBJECT" });
  }
  assert.throws(() => assertWorkerEnvelope({ type: "unknown", taskId: "task-1" }), {
    code: "INVALID_MESSAGE_TYPE",
    path: "type",
  });
  assert.throws(() => assertWorkerEnvelope({ type: "run", taskId: "task-1" }), {
    code: "INVALID_MESSAGE_TYPE",
    path: "type",
  });
  assert.equal(assertWorkerEnvelope(progress()).type, "progress");
  assert.equal(assertWorkerEnvelope({ type: "result", taskId: "task-1", result: { ok: true } }).type, "result");
  assert.equal(
    assertWorkerEnvelope({ type: "error", taskId: "task-1", error: { name: "Error", message: "x" } }).type,
    "error",
  );
  assert.equal(assertWorkerEnvelope({ type: "cancelled", taskId: "task-1" }).type, "cancelled");
});

test("result envelopes reject every incomplete marker and accept arrays and null", () => {
  for (const result of [
    { partial: true },
    { cancelled: true },
    { complete: false },
    { status: "partial" },
    { status: "CANCELLED" },
    { status: "incomplete" },
  ]) {
    assert.throws(() => assertResultEnvelope({ type: "result", taskId: "task-1", result }), {
      code: "INCOMPLETE_TASK_RESULT",
      path: "result",
    });
  }
  assert.deepEqual(assertResultEnvelope({ type: "result", taskId: "task-1", result: [1, 2] }).result, [1, 2]);
  assert.equal(assertResultEnvelope({ type: "result", taskId: "task-1", result: null }).result, null);
  assert.equal(assertResultEnvelope({ type: "result", taskId: "task-1", result: { status: "complete" } }).result.status, "complete");
});

test("cloneJson clones arrays and nested payloads without sharing references", () => {
  const result = [1, { nested: [2, 3] }, null];
  const message = createResultMessage("task-1", result);
  assert.deepEqual(message.result, result);
  assert.notEqual(message.result, result);
  assert.notEqual(message.result[1], result[1]);
  assert.notEqual(message.result[1].nested, result[1].nested);

  const payload = [1, { value: 2 }];
  const run = createRunMessage("task-1", { kind: "analysis.evaluate", payload });
  assert.deepEqual(run.task.payload, payload);
  assert.notEqual(run.task.payload, payload);
  assert.notEqual(run.task.payload[1], payload[1]);

  const detail = [1, { value: 2 }];
  const progressMessage = createProgressMessage("task-1", "phase", 1, 2, 0.5, detail);
  assert.deepEqual(progressMessage.detail, detail);
  assert.notEqual(progressMessage.detail, detail);
});

test("serializeError handles circular values, dates, nested errors, and unsafe keys", () => {
  const circularObject = {};
  circularObject.self = circularObject;
  const circularArray = [];
  circularArray.push(circularArray);
  const withCircular = serializeError(Object.assign(new Error("cycle"), {
    details: { object: circularObject, array: circularArray },
  }));
  assert.equal(withCircular.details.object.self, "[Circular]");
  assert.equal(withCircular.details.array[0], "[Circular]");

  const withDates = serializeError(Object.assign(new Error("dates"), {
    details: {
      valid: new Date("2026-01-02T03:04:05.000Z"),
      invalid: new Date(Number.NaN),
    },
  }));
  assert.equal(withDates.details.valid, "2026-01-02T03:04:05.000Z");
  assert.equal(withDates.details.invalid, "Invalid Date");

  const inner = new Error("inner");
  inner.name = "";
  const withError = serializeError(Object.assign(new Error("outer"), {
    details: { inner, custom: Object.assign(new RangeError("range"), { name: "RangeError" }) },
  }));
  assert.deepEqual(withError.details.inner, { name: "Error", message: "inner" });
  assert.deepEqual(withError.details.custom, { name: "RangeError", message: "range" });

  const unsafe = Object.create(null);
  Object.defineProperty(unsafe, "__proto__", { value: 1, enumerable: true });
  unsafe.constructor = 2;
  unsafe.prototype = 3;
  unsafe.safe = 4;
  const withUnsafe = serializeError({ name: "E", message: "m", details: unsafe });
  assert.deepEqual(withUnsafe.details, { safe: 4 });
});

test("serializeError normalizes primitive, function, and malformed error inputs", () => {
  assert.deepEqual(serializeError("boom"), { name: "Error", message: "boom" });
  assert.deepEqual(serializeError(42), { name: "Error", message: "42" });
  assert.deepEqual(serializeError(true), { name: "Error", message: "true" });
  assert.deepEqual(serializeError(null), { name: "Error", message: "null" });
  assert.deepEqual(serializeError(undefined), { name: "Error", message: "undefined" });

  function namedFunction() {}
  const fromFunction = serializeError(namedFunction);
  assert.equal(fromFunction.name, "namedFunction");
  assert.equal(typeof fromFunction.message, "string");

  assert.deepEqual(serializeError({ name: "", message: "m" }), { name: "Error", message: "m" });
  assert.deepEqual(serializeError({ name: 5, message: "m" }), { name: "Error", message: "m" });
  const nonStringMessage = serializeError({ name: "E", message: 5 });
  assert.equal(nonStringMessage.name, "E");
  assert.equal(typeof nonStringMessage.message, "string");

  const malformed = serializeError({
    name: "E",
    message: "m",
    code: 5,
    path: 5,
    offset: 1.5,
    expected: undefined,
    actual: null,
    details: null,
  });
  assert.deepEqual(malformed, { name: "E", message: "m", actual: null, details: null });
});

test("createErrorMessage serializes primitive and structured errors", () => {
  assert.deepEqual(createErrorMessage("task-1", "boom"), {
    type: "error",
    taskId: "task-1",
    error: { name: "Error", message: "boom" },
  });
  assert.deepEqual(createErrorMessage("task-1", null), {
    type: "error",
    taskId: "task-1",
    error: { name: "Error", message: "null" },
  });
  const message = createErrorMessage("task-1", Object.assign(new Error("bad"), { code: "BAD", details: { n: 1 } }));
  assert.equal(message.error.code, "BAD");
  assert.deepEqual(message.error.details, { n: 1 });
});

test("task and run envelope validation rejects malformed containers and task IDs", () => {
  assert.throws(() => assertTask(null), { code: "INVALID_ENVELOPE_OBJECT" });
  assert.throws(() => assertTask({ kind: "analysis.evaluate", payload: new Date() }), { code: "NON_JSON_OBJECT" });
  assert.throws(() => assertTask({ kind: "analysis.evaluate", payload: {}, extra: 1 }), {
    code: "INVALID_ENVELOPE_KEYS",
  });
  assert.throws(() => assertTask({ kind: "analysis.evaluate" }), { code: "INVALID_ENVELOPE_KEYS" });
  assert.throws(() => assertTask({ kind: "analysis.unknown", payload: {} }), { code: "UNSUPPORTED_TASK_KIND" });
  assert.equal(assertTask({ kind: "analysis.evaluate", payload: { a: 1 } }).kind, "analysis.evaluate");

  assert.throws(() => assertRunEnvelope(null), { code: "INVALID_ENVELOPE_OBJECT" });
  assert.throws(
    () => assertRunEnvelope({ type: "run", taskId: " task-1", task: { kind: "analysis.evaluate", payload: {} } }),
    { code: "INVALID_TASK_ID" },
  );
  assert.throws(
    () => assertRunEnvelope({ type: "run", taskId: "task-1", task: { kind: "analysis.evaluate", payload: {} }, extra: 1 }),
    { code: "INVALID_ENVELOPE_KEYS" },
  );
  assert.equal(
    assertRunEnvelope({ type: "run", taskId: "task-1", task: { kind: "analysis.evaluate", payload: {} } }).taskId,
    "task-1",
  );
});

test("TaskProtocolError exposes code, path, and actual fields", () => {
  const error = new TaskProtocolError("CODE", "message", "path", 7);
  assert.equal(error.name, "TaskProtocolError");
  assert.equal(error instanceof TypeError, true);
  assert.equal(error.code, "CODE");
  assert.equal(error.path, "path");
  assert.equal(error.actual, 7);
  const defaults = new TaskProtocolError("CODE", "message");
  assert.equal(defaults.path, null);
  assert.equal(defaults.actual, undefined);
});
