import test from "node:test";
import assert from "node:assert/strict";
import {
  BrowserTaskClient,
  DEFAULT_TASK_CONCURRENCY,
  DEFAULT_TASK_TIMEOUT_MS,
  TaskCancelledError,
  TaskClient,
  TaskClientError,
  TaskRemoteError,
  createTaskClient,
} from "../workers/task-client.js";

class FakeWorker {
  static instances = [];

  static reset() {
    this.instances.length = 0;
  }

  constructor(url, options) {
    this.url = url;
    this.options = options;
    this.messages = [];
    this.terminated = false;
    this.onmessage = null;
    this.onerror = null;
    this.onmessageerror = null;
    FakeWorker.instances.push(this);
  }

  postMessage(message) {
    this.messages.push(message);
  }

  terminate() {
    this.terminated = true;
  }

  emit(message) {
    this.onmessage?.({ data: message });
  }
}

function taskPayload(value) {
  return {
    kind: "analysis.evaluate",
    payload: {
      evaluator: { kind: "constant", value },
      parameters: {},
    },
  };
}

function resultMessage(taskId, value) {
  return { type: "result", taskId, result: { value } };
}

test("TaskRemoteError defaults name and code and copies optional fields", () => {
  const defaults = new TaskRemoteError("task-1", { name: "", message: "failed" });
  assert.equal(defaults.name, "TaskRemoteError");
  assert.equal(defaults.code, "WORKER_TASK_FAILED");
  assert.equal(defaults.message, "failed");
  assert.equal(defaults.taskId, "task-1");

  const serialized = {
    name: "RangeError",
    message: "bad range",
    code: "BAD_RANGE",
    path: "payload.x",
    offset: 3,
    expected: 1,
    actual: 2,
    details: { nested: true },
  };
  const error = new TaskRemoteError("task-2", serialized);
  assert.equal(error.name, "RangeError");
  assert.equal(error.code, "BAD_RANGE");
  assert.equal(error.path, "payload.x");
  assert.equal(error.offset, 3);
  assert.equal(error.expected, 1);
  assert.equal(error.actual, 2);
  assert.deepEqual(error.details, { nested: true });
  assert.equal(error.serialized, serialized);
});

test("constructor validates options forms and Worker availability", () => {
  FakeWorker.reset();
  for (const options of [null, [], "options", true]) {
    assert.throws(() => new TaskClient(options), TypeError);
  }
  for (const maxConcurrency of [0, -1, 1.5, "2"]) {
    assert.throws(() => new TaskClient({ Worker: FakeWorker, maxConcurrency }), TypeError);
  }
  assert.throws(() => new TaskClient({ workerFactory: "not-a-function" }), TypeError);
  assert.throws(() => new TaskClient({ workerFactory: 5 }), TypeError);

  const previousWorker = globalThis.Worker;
  try {
    delete globalThis.Worker;
    assert.throws(() => new TaskClient({}), { code: "WORKER_UNAVAILABLE" });
    assert.throws(() => new TaskClient(0), TypeError);
    globalThis.Worker = FakeWorker;
    const numeric = new TaskClient(2);
    assert.equal(numeric.maxConcurrency, 2);
    const fromGlobal = new TaskClient({});
    assert.equal(fromGlobal.WorkerClass, FakeWorker);
    const fromClass = new TaskClient({ WorkerClass: FakeWorker });
    assert.equal(fromClass.WorkerClass, FakeWorker);
    const fromFactory = new TaskClient({ workerFactory: () => new FakeWorker("u", {}) });
    assert.equal(typeof fromFactory.workerFactory, "function");
  } finally {
    if (previousWorker === undefined) delete globalThis.Worker;
    else globalThis.Worker = previousWorker;
  }
});

test("run validates options, onProgress, task IDs, and aliases", async () => {
  FakeWorker.reset();
  const client = new TaskClient({ Worker: FakeWorker, maxConcurrency: 3 });
  for (const options of ["bad", 5, [], true]) {
    assert.throws(() => client.run(taskPayload(1), options), TypeError);
  }
  assert.throws(() => client.run(taskPayload(1), { onProgress: "bad" }), TypeError);
  assert.equal(client.size, 0);

  const auto = client.run(taskPayload(1), { onProgress: undefined });
  assert.equal(FakeWorker.instances[0].messages[0].taskId, "task-1");
  FakeWorker.instances[0].emit(resultMessage("task-1", 1));
  assert.deepEqual(await auto, { value: 1 });

  const duplicate = client.run(taskPayload(2), { taskId: "dup" });
  assert.throws(() => client.run(taskPayload(3), { taskId: "dup" }), {
    code: "DUPLICATE_TASK_ID",
    taskId: "dup",
  });
  FakeWorker.instances[1].emit(resultMessage("dup", 2));
  assert.deepEqual(await duplicate, { value: 2 });

  const viaRunTask = client.runTask(taskPayload(4), { taskId: "run-task" });
  const viaEnqueue = client.enqueue(taskPayload(5), { taskId: "enqueue" });
  const viaSubmit = client.submit(taskPayload(6), { taskId: "submit" });
  FakeWorker.instances[2].emit(resultMessage("run-task", 4));
  FakeWorker.instances[3].emit(resultMessage("enqueue", 5));
  FakeWorker.instances[4].emit(resultMessage("submit", 6));
  assert.deepEqual(await Promise.all([viaRunTask, viaEnqueue, viaSubmit]), [
    { value: 4 },
    { value: 5 },
    { value: 6 },
  ]);

  const cancellable = client.run(taskPayload(7), { taskId: "cancel-alias" });
  assert.equal(client.cancelTask("cancel-alias"), true);
  await assert.rejects(cancellable, { code: "TASK_CANCELLED" });

  const nullOptionsTask = client.run(taskPayload(8), null);
  const nullOptionsWorker = FakeWorker.instances.at(-1);
  assert.equal(nullOptionsWorker.messages[0].taskId, "task-2");
  nullOptionsWorker.emit(resultMessage("task-2", 8));
  assert.deepEqual(await nullOptionsTask, { value: 8 });

  const stringNullOptions = client.run("analysis.evaluate", {
    evaluator: { kind: "constant", value: 9 },
    parameters: {},
  }, null);
  const stringNullWorker = FakeWorker.instances.at(-1);
  assert.equal(stringNullWorker.messages[0].taskId, "task-3");
  stringNullWorker.emit(resultMessage("task-3", 9));
  assert.deepEqual(await stringNullOptions, { value: 9 });

  const created = createTaskClient({ Worker: FakeWorker });
  assert.equal(created instanceof TaskClient, true);
  assert.equal(BrowserTaskClient, TaskClient);
  assert.equal(DEFAULT_TASK_CONCURRENCY, 2);
  assert.equal(DEFAULT_TASK_TIMEOUT_MS, 300_000);
  assert.equal(new TaskClient({ Worker: FakeWorker }).workerUrl instanceof URL, true);
});

test("signal validation rejects invalid signals and cancels pre-aborted signals", async () => {
  FakeWorker.reset();
  const client = new TaskClient({ Worker: FakeWorker, maxConcurrency: 1 });
  for (const signal of [null, {}, "signal", 5]) {
    assert.throws(() => client.run(taskPayload(1), { signal }), TypeError);
    assert.equal(client.size, 0);
  }
  assert.equal(FakeWorker.instances.length, 0);

  const controller = new AbortController();
  controller.abort();
  const handle = client.run(taskPayload(2), { taskId: "pre-aborted", signal: controller.signal });
  await assert.rejects(handle, (error) => error instanceof TaskCancelledError && error.taskId === "pre-aborted");
  assert.equal(FakeWorker.instances.length, 0);
  assert.equal(client.size, 0);
});

test("workerFactory creates workers, validates worker shape, and reports creation failures", async () => {
  FakeWorker.reset();
  const calls = [];
  const factoryClient = new TaskClient({
    workerFactory(url, options, taskId) {
      calls.push([url, options, taskId]);
      return new FakeWorker(url, options);
    },
  });
  const handle = factoryClient.run(taskPayload(1), { taskId: "factory" });
  assert.equal(calls.length, 1);
  assert.deepEqual(calls[0][1], { type: "module" });
  assert.equal(calls[0][2], "factory");
  FakeWorker.instances[0].emit(resultMessage("factory", 1));
  assert.deepEqual(await handle, { value: 1 });

  for (const invalidWorker of [null, {}, { postMessage() {} }, { terminate() {} }]) {
    const client = new TaskClient({ workerFactory: () => invalidWorker });
    await assert.rejects(client.run(taskPayload(1), { taskId: "invalid-worker" }), (error) =>
      error instanceof TaskClientError &&
      error.code === "WORKER_CREATION_FAILED" &&
      error.taskId === "invalid-worker" &&
      error.details.name === "TypeError");
    assert.equal(client.size, 0);
  }

  const throwingClient = new TaskClient({
    workerFactory() {
      throw new Error("factory exploded");
    },
  });
  await assert.rejects(throwingClient.run(taskPayload(1), { taskId: "factory-throw" }), (error) =>
    error instanceof TaskClientError &&
    error.code === "WORKER_CREATION_FAILED" &&
    error.message === "factory exploded" &&
    error.details.message === "factory exploded");

  const minimalWorker = {
    messages: [],
    terminated: false,
    postMessage(message) {
      this.messages.push(message);
    },
    terminate() {
      this.terminated = true;
    },
  };
  const minimalClient = new TaskClient({ workerFactory: () => minimalWorker });
  const minimalHandle = minimalClient.run(taskPayload(2), { taskId: "minimal" });
  minimalWorker.onmessage({ data: resultMessage("minimal", 2) });
  assert.deepEqual(await minimalHandle, { value: 2 });
  assert.equal(minimalWorker.terminated, true);
});

test("worker onerror and onmessageerror reject with serialized errors and ignore late events", async () => {
  FakeWorker.reset();
  const client = new TaskClient({ Worker: FakeWorker, maxConcurrency: 1 });

  let prevented = false;
  const withError = client.run(taskPayload(1), { taskId: "onerror-error" });
  FakeWorker.instances[0].onerror({
    error: new Error("worker boom"),
    preventDefault() {
      prevented = true;
    },
  });
  await assert.rejects(withError, (error) =>
    error instanceof TaskRemoteError &&
    error.name === "Error" &&
    error.message === "worker boom" &&
    error.code === "WORKER_TASK_FAILED");
  assert.equal(prevented, true);
  assert.equal(FakeWorker.instances[0].terminated, true);

  const withoutError = client.run(taskPayload(2), { taskId: "onerror-message" });
  FakeWorker.instances[1].onerror({ message: "runtime failure" });
  await assert.rejects(withoutError, (error) =>
    error instanceof TaskRemoteError &&
    error.message === "runtime failure" &&
    error.code === "WORKER_RUNTIME_ERROR");

  const emptyEvent = client.run(taskPayload(3), { taskId: "onerror-empty" });
  FakeWorker.instances[2].onerror(null);
  await assert.rejects(emptyEvent, (error) =>
    error instanceof TaskRemoteError && error.message === "The Worker failed.");

  const lateError = client.run(taskPayload(4), { taskId: "onerror-late" });
  const lateWorker = FakeWorker.instances[3];
  const lateHandler = lateWorker.onerror;
  lateWorker.emit(resultMessage("onerror-late", 4));
  assert.deepEqual(await lateError, { value: 4 });
  lateHandler({ error: new Error("late") });
  assert.equal(client.size, 0);

  const messageError = client.run(taskPayload(5), { taskId: "onmessageerror" });
  FakeWorker.instances[4].onmessageerror({ message: "unreadable" });
  await assert.rejects(messageError, (error) =>
    error instanceof TaskClientError &&
    error.code === "WORKER_MESSAGE_ERROR" &&
    error.details.message === "unreadable");
  assert.equal(FakeWorker.instances[4].terminated, true);

  const lateMessageError = client.run(taskPayload(6), { taskId: "onmessageerror-late" });
  const lateMessageWorker = FakeWorker.instances[5];
  const lateMessageHandler = lateMessageWorker.onmessageerror;
  lateMessageWorker.emit(resultMessage("onmessageerror-late", 6));
  assert.deepEqual(await lateMessageError, { value: 6 });
  lateMessageHandler({ message: "late" });
  assert.equal(client.size, 0);
});

test("postMessage, progress callback, and terminate failures are contained", async () => {
  const postWorker = {
    messages: [],
    terminated: false,
    postMessage() {
      throw new Error("post failed");
    },
    terminate() {
      this.terminated = true;
    },
  };
  const postClient = new TaskClient({ workerFactory: () => postWorker });
  await assert.rejects(postClient.run(taskPayload(1), { taskId: "post-fail" }), (error) =>
    error instanceof TaskClientError &&
    error.code === "WORKER_POST_FAILED" &&
    error.message === "post failed" &&
    error.details.message === "post failed");
  assert.equal(postWorker.terminated, true);

  FakeWorker.reset();
  const progressClient = new TaskClient({ Worker: FakeWorker, maxConcurrency: 1 });
  const progressHandle = progressClient.run(taskPayload(2), {
    taskId: "progress-throws",
    onProgress() {
      throw new Error("ui callback failed");
    },
  });
  FakeWorker.instances[0].emit({
    type: "progress",
    taskId: "progress-throws",
    phase: "evaluate",
    completed: 1,
    total: 2,
    fraction: 0.5,
  });
  FakeWorker.instances[0].emit(resultMessage("progress-throws", 2));
  assert.deepEqual(await progressHandle, { value: 2 });

  const terminateWorker = {
    messages: [],
    postMessage(message) {
      this.messages.push(message);
    },
    terminate() {
      throw new Error("terminate failed");
    },
  };
  const terminateClient = new TaskClient({ workerFactory: () => terminateWorker });
  const terminateHandle = terminateClient.run(taskPayload(3), { taskId: "terminate-fail" });
  terminateWorker.onmessage({ data: resultMessage("terminate-fail", 3) });
  assert.deepEqual(await terminateHandle, { value: 3 });
});

test("close is idempotent, dispose aliases close, and closed clients refuse runs", async () => {
  FakeWorker.reset();
  const client = new TaskClient({ Worker: FakeWorker, maxConcurrency: 1 });
  client.close();
  client.close();
  assert.throws(() => client.run(taskPayload(1)), { code: "TASK_CLIENT_CLOSED" });
  client.dispose();

  const activeClient = new TaskClient({ Worker: FakeWorker, maxConcurrency: 1 });
  const active = activeClient.run(taskPayload(1), { taskId: "active-dispose" });
  const queued = activeClient.run(taskPayload(2), { taskId: "queued-dispose" });
  activeClient.dispose();
  await Promise.all([
    assert.rejects(active, { code: "TASK_CANCELLED" }),
    assert.rejects(queued, { code: "TASK_CANCELLED" }),
  ]);
  assert.equal(activeClient.size, 0);
});

test("timeout callback ignores a task that settled before the timer fired", async () => {
  FakeWorker.reset();
  const originalSetTimeout = globalThis.setTimeout;
  const originalClearTimeout = globalThis.clearTimeout;
  const captured = [];
  const cleared = [];
  globalThis.setTimeout = (callback, delay) => {
    captured.push({ callback, delay });
    return 4242;
  };
  globalThis.clearTimeout = (id) => {
    cleared.push(id);
  };
  let handle;
  let worker;
  try {
    const client = new TaskClient({ Worker: FakeWorker, timeoutMs: 50 });
    handle = client.run(taskPayload(1), { taskId: "late-timeout" });
    worker = FakeWorker.instances[0];
    worker.emit(resultMessage("late-timeout", 1));
  } finally {
    globalThis.setTimeout = originalSetTimeout;
    globalThis.clearTimeout = originalClearTimeout;
  }
  assert.deepEqual(await handle, { value: 1 });
  assert.equal(captured.length, 1);
  assert.equal(captured[0].delay, 50);
  assert.deepEqual(cleared, [4242]);
  captured[0].callback();
  assert.equal(worker.terminated, true);
});

test("postMessage that settles then throws keeps the completed result", async () => {
  const reentrantWorker = {
    messages: [],
    terminated: false,
    postMessage(message) {
      this.messages.push(message);
      this.onmessage({ data: resultMessage(message.taskId, 9) });
      throw new Error("late post failure");
    },
    terminate() {
      this.terminated = true;
    },
  };
  const client = new TaskClient({ workerFactory: () => reentrantWorker });
  const handle = client.run(taskPayload(9), { taskId: "settle-then-throw" });
  assert.deepEqual(await handle, { value: 9 });
  assert.equal(reentrantWorker.terminated, true);
  assert.equal(client.size, 0);
});

test("TaskHandle supports catch and finally on both outcomes", async () => {
  FakeWorker.reset();
  const client = new TaskClient({ Worker: FakeWorker, maxConcurrency: 1 });

  const resolved = client.run(taskPayload(1), { taskId: "handle-resolved" });
  FakeWorker.instances[0].emit(resultMessage("handle-resolved", 1));
  assert.deepEqual(await resolved.catch(() => "unexpected"), { value: 1 });

  const rejected = client.run(taskPayload(2), { taskId: "handle-rejected" });
  FakeWorker.instances[1].emit({
    type: "error",
    taskId: "handle-rejected",
    error: { name: "Error", message: "failed", code: "REMOTE_FAILED" },
  });
  assert.equal(await rejected.catch((error) => error.code), "REMOTE_FAILED");

  let finallyCalled = false;
  const finalized = client.run(taskPayload(3), { taskId: "handle-finally" });
  const finalizedPromise = finalized.finally(() => {
    finallyCalled = true;
  });
  FakeWorker.instances[2].emit(resultMessage("handle-finally", 3));
  assert.deepEqual(await finalizedPromise, { value: 3 });
  assert.equal(finallyCalled, true);
});
