import test from "node:test";
import assert from "node:assert/strict";
import {
  IndexedDbProjectRepository,
  MemoryProjectRepository,
  ProjectRepositoryError,
  createProjectRepository,
} from "../persistence.js";

function requestSuccess(result) {
  const request = new EventTarget();
  request.result = result;
  request.error = null;
  queueMicrotask(() => request.dispatchEvent(new Event("success")));
  return request;
}

function requestFailure(error) {
  const request = new EventTarget();
  request.result = undefined;
  request.error = error;
  queueMicrotask(() => request.dispatchEvent(new Event("error")));
  return request;
}

function fakeTransaction({ get, getAll, put, remove, complete = true, error = null } = {}) {
  const transaction = new EventTarget();
  transaction.error = error;
  transaction.aborted = false;
  transaction.abort = () => {
    transaction.aborted = true;
  };
  transaction.objectStore = () => ({
    get: get ?? (() => requestSuccess(null)),
    getAll: getAll ?? (() => requestSuccess([])),
    put: put ?? (() => {}),
    delete: remove ?? (() => {}),
  });
  if (complete) setImmediate(() => transaction.dispatchEvent(new Event("complete")));
  return transaction;
}

function repositoryWith(database) {
  const repository = new IndexedDbProjectRepository({});
  repository.database = async () => database;
  return repository;
}

test("repository error details tolerate nullish and malformed thrown values", async () => {
  const fromNull = await createProjectRepository({ open() { throw null; } });
  assert.deepEqual(fromNull.getStorageStatus().lastError, {
    name: "Error",
    code: "PERSISTENCE_UNAVAILABLE",
    message: "null",
  });

  const fromUndefined = await createProjectRepository({ open() { throw undefined; } });
  assert.deepEqual(fromUndefined.getStorageStatus().lastError, {
    name: "Error",
    code: "PERSISTENCE_UNAVAILABLE",
    message: "undefined",
  });

  const fromObject = await createProjectRepository({ open() { throw {}; } });
  assert.deepEqual(fromObject.getStorageStatus().lastError, {
    name: "Error",
    code: "PERSISTENCE_UNAVAILABLE",
    message: "[object Object]",
  });

  const repository = repositoryWith({
    transaction() {
      throw null;
    },
  });
  let rejected = false;
  try {
    await repository.saveProject({ id: "p", revision: 0 });
  } catch {
    rejected = true;
  }
  assert.equal(rejected, true);
  assert.deepEqual(repository.getStorageStatus().lastError, {
    name: "Error",
    code: "PERSISTENCE_ERROR",
    message: "null",
  });
});

test("memory records default a missing revision to zero before incrementing", async () => {
  const repository = new MemoryProjectRepository();
  assert.equal((await repository.saveProject({ id: "p" })).revision, 1);
  assert.equal((await repository.saveDataset({ id: "d" })).revision, 1);
  assert.equal((await repository.saveAnalysis({ id: "a" })).revision, 1);
});

test("transaction error events reject with the transaction error and update status", async () => {
  const transactionError = new Error("transaction failed");
  const repository = repositoryWith({
    transaction() {
      const transaction = fakeTransaction({
        complete: false,
        error: transactionError,
        put() {
          setImmediate(() => transaction.dispatchEvent(new Event("error")));
        },
      });
      return transaction;
    },
  });
  await assert.rejects(repository.saveProject({ id: "p", revision: 0 }), (error) => error === transactionError);
  assert.equal(repository.getStorageStatus().state, "error");
  assert.equal(repository.getStorageStatus().lastError.message, "transaction failed");
});

test("request error events reject load operations", async () => {
  const requestError = new Error("request failed");
  const repository = repositoryWith({
    transaction() {
      return fakeTransaction({
        complete: false,
        get() {
          return requestFailure(requestError);
        },
      });
    },
  });
  await assert.rejects(repository.loadProject("p"), (error) => error === requestError);
  assert.equal(repository.getStorageStatus().state, "error");
  assert.equal(repository.getStorageStatus().lastError.message, "request failed");
});

test("database opening ignores late errors after success and closes late successes after failure", async () => {
  const closed = [];
  const database = Object.assign(new EventTarget(), {
    close() {
      closed.push(true);
    },
  });
  const successThenError = new IndexedDbProjectRepository({
    open() {
      const request = new EventTarget();
      request.result = database;
      request.error = null;
      queueMicrotask(() => {
        request.dispatchEvent(new Event("success"));
        request.dispatchEvent(new Event("error"));
        request.dispatchEvent(new Event("blocked"));
      });
      return request;
    },
  });
  assert.equal(await successThenError.database(), database);
  assert.equal(closed.length, 0);

  const openError = new Error("open failed");
  const errorThenSuccess = new IndexedDbProjectRepository({
    open() {
      const request = new EventTarget();
      request.result = database;
      request.error = openError;
      queueMicrotask(() => {
        request.dispatchEvent(new Event("error"));
        request.dispatchEvent(new Event("success"));
      });
      return request;
    },
  });
  await assert.rejects(errorThenSuccess.database(), (error) => error === openError);
  assert.equal(closed.length, 1);
  assert.equal(errorThenSuccess.databasePromise, null);

  const errorThenBlocked = new IndexedDbProjectRepository({
    open() {
      const request = new EventTarget();
      request.result = database;
      request.error = openError;
      queueMicrotask(() => {
        request.dispatchEvent(new Event("error"));
        request.dispatchEvent(new Event("blocked"));
      });
      return request;
    },
  });
  await assert.rejects(errorThenBlocked.database(), (error) => error === openError);
});

test("upgrade events with a non-integer oldVersion migrate from version zero", async () => {
  const createdStores = [];
  const storeNames = new Set();
  const database = new EventTarget();
  database.objectStoreNames = { contains: (name) => storeNames.has(name) };
  database.createObjectStore = (name, options) => {
    storeNames.add(name);
    createdStores.push({ name, options });
  };
  const repository = new IndexedDbProjectRepository({
    open() {
      const request = new EventTarget();
      request.result = database;
      request.error = null;
      queueMicrotask(() => {
        const upgrade = new Event("upgradeneeded");
        Object.defineProperty(upgrade, "oldVersion", { value: undefined });
        request.dispatchEvent(upgrade);
        request.dispatchEvent(new Event("success"));
      });
      return request;
    },
  });
  assert.equal(await repository.database(), database);
  assert.deepEqual(createdStores.map(({ name }) => name), ["projects", "datasets", "analyses"]);
});

test("saveRecord aborts on revision conflicts and defaults a missing revision", async () => {
  const aborted = [];
  const conflictRepository = repositoryWith({
    transaction() {
      const transaction = fakeTransaction({
        complete: false,
        get() {
          return requestSuccess({ id: "p", revision: 2 });
        },
      });
      const originalAbort = transaction.abort;
      transaction.abort = () => {
        aborted.push(true);
        originalAbort();
      };
      return transaction;
    },
  });
  await assert.rejects(
    conflictRepository.saveProject({ id: "p", revision: 1 }),
    (error) => error instanceof ProjectRepositoryError && error.code === "PROJECT_REVISION_CONFLICT",
  );
  assert.deepEqual(aborted, [true]);
  assert.equal(conflictRepository.getStorageStatus().lastError.code, "PROJECT_REVISION_CONFLICT");

  const puts = [];
  const saveRepository = repositoryWith({
    transaction() {
      return fakeTransaction({
        get() {
          return requestSuccess(null);
        },
        put(record) {
          puts.push(record);
        },
      });
    },
  });
  const saved = await saveRepository.saveProject({ id: "new" });
  assert.equal(saved.revision, 1);
  assert.deepEqual(puts, [{ id: "new", revision: 1 }]);
  assert.equal(saveRepository.getStorageStatus().state, "ready");

  const sameRevisionRepository = repositoryWith({
    transaction() {
      return fakeTransaction({
        get() {
          return requestSuccess({ id: "p", revision: 0 });
        },
      });
    },
  });
  assert.equal((await sameRevisionRepository.saveProject({ id: "p", revision: 0 })).revision, 1);
});

test("loadRecord returns clones and normalizes running analyses", async () => {
  const stored = {
    id: "a",
    revision: 1,
    updatedAt: "2026-01-01T00:00:00Z",
    status: "running",
    nested: { value: 1 },
  };
  const repository = repositoryWith({
    transaction() {
      return fakeTransaction({
        get() {
          return requestSuccess(stored);
        },
      });
    },
  });
  const loaded = await repository.loadAnalysis("a");
  assert.equal(loaded.status, "interrupted");
  assert.equal(loaded.interruptionReason, "Interrupted after application reload.");
  loaded.nested.value = 9;
  assert.equal(stored.nested.value, 1);
  assert.equal((await repository.loadProject("a")).status, "running");
});

test("listRecords and deleteRecord cover every store method", async () => {
  const records = [
    { id: "old", revision: 1, updatedAt: "2026-01-01T00:00:00Z", status: "complete" },
    { id: "new", revision: 1, updatedAt: "2026-01-02T00:00:00Z", status: "running" },
  ];
  const deleted = [];
  const repository = repositoryWith({
    transaction(storeName, mode) {
      assert.equal(mode, "readonly");
      return fakeTransaction({
        getAll() {
          return requestSuccess(records);
        },
      });
    },
  });
  const projects = await repository.listProjects();
  assert.deepEqual(projects.map(({ id }) => id), ["new", "old"]);
  const datasets = await repository.listDatasets();
  assert.deepEqual(datasets.map(({ id }) => id), ["new", "old"]);
  const analyses = await repository.listAnalyses();
  assert.deepEqual(analyses.map(({ id }) => id), ["new", "old"]);
  assert.equal(analyses[0].status, "interrupted");
  assert.equal(analyses[1].status, "complete");

  const deleteRepository = repositoryWith({
    transaction(storeName, mode) {
      assert.equal(mode, "readwrite");
      return fakeTransaction({
        remove(id) {
          deleted.push(`${storeName}:${id}`);
        },
      });
    },
  });
  await deleteRepository.deleteProject("p");
  await deleteRepository.deleteDataset("d");
  await deleteRepository.deleteAnalysis("a");
  assert.deepEqual(deleted, ["projects:p", "datasets:d", "analyses:a"]);
});

test("createProjectRepository rejects non-integer and negative probe timeouts", async () => {
  for (const probeTimeoutMs of [1.5, "10", -1]) {
    await assert.rejects(
      createProjectRepository({}, { probeTimeoutMs }),
      /positive integer/,
    );
  }
});

test("open request error events fall back to memory with the request error", async () => {
  const openError = new Error("open request failed");
  const repository = await createProjectRepository({
    open() {
      const request = new EventTarget();
      request.result = undefined;
      request.error = openError;
      queueMicrotask(() => request.dispatchEvent(new Event("error")));
      return request;
    },
  });
  assert.equal(repository.persistent, false);
  assert.equal(repository.getStorageStatus().fallbackReason, "PERSISTENCE_UNAVAILABLE");
  assert.equal(repository.getStorageStatus().lastError.message, "open request failed");

  const quotaError = Object.assign(new Error("storage full"), { name: "QuotaExceededError" });
  const quotaRepository = await createProjectRepository({
    open() {
      const request = new EventTarget();
      request.result = undefined;
      request.error = quotaError;
      queueMicrotask(() => request.dispatchEvent(new Event("error")));
      return request;
    },
  });
  assert.equal(quotaRepository.getStorageStatus().fallbackReason, "PERSISTENCE_QUOTA_EXCEEDED");
});

test("probe timeout cleanup closes a late database and ignores a late error", async () => {
  const originalSetTimeout = globalThis.setTimeout;
  const originalClearTimeout = globalThis.clearTimeout;
  const runWithCapturedTimeout = async (indexedDb) => {
    const captured = [];
    globalThis.setTimeout = (callback, delay) => {
      captured.push({ callback, delay });
      return 77;
    };
    globalThis.clearTimeout = () => {};
    let pending;
    try {
      pending = createProjectRepository(indexedDb, { probeTimeoutMs: 10 });
    } finally {
      globalThis.setTimeout = originalSetTimeout;
      globalThis.clearTimeout = originalClearTimeout;
    }
    assert.equal(captured.length, 1);
    assert.equal(captured[0].delay, 10);
    captured[0].callback();
    return pending;
  };

  let lateRequest;
  const closed = [];
  const database = Object.assign(new EventTarget(), {
    close() {
      closed.push(true);
    },
  });
  const repository = await runWithCapturedTimeout({
    open() {
      lateRequest = new EventTarget();
      lateRequest.result = database;
      lateRequest.error = null;
      return lateRequest;
    },
  });
  assert.equal(repository.getStorageStatus().fallbackReason, "PERSISTENCE_TIMEOUT");
  lateRequest.dispatchEvent(new Event("success"));
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(closed.length, 1);

  let errorRequest;
  const errorRepository = await runWithCapturedTimeout({
    open() {
      errorRequest = new EventTarget();
      errorRequest.result = undefined;
      errorRequest.error = new Error("late open error");
      return errorRequest;
    },
  });
  assert.equal(errorRepository.getStorageStatus().fallbackReason, "PERSISTENCE_TIMEOUT");
  errorRequest.dispatchEvent(new Event("error"));
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(errorRepository.getStorageStatus().fallbackReason, "PERSISTENCE_TIMEOUT");
});
