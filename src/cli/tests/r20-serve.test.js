/**
 * `serve` is the only CLI command that hands the process to a long-lived
 * static server. The tests below never leave a server running: invalid ports
 * and missing directories fail before the server module is imported, and the
 * subprocess cases either collide with a port held by the test (EADDRINUSE
 * exits immediately) or stop a loopback server with SIGTERM.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { chmod, mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { DEFAULT_SERVE_PORT, runServeCommand } from "../serve.js";

const rootPath = fileURLToPath(new URL("../../../", import.meta.url));
const cliPath = resolve(rootPath, "bin/ecolab.js");

async function withTempDir(t, prefix) {
  const dir = await mkdtemp(resolve(tmpdir(), prefix));
  t.after(() => rm(dir, { recursive: true, force: true }));
  return dir;
}

function runServeChild(args, { env = {}, timeoutMs = 30_000 } = {}) {
  return new Promise((resolveRun, rejectRun) => {
    const child = spawn(process.execPath, [cliPath, ...args], {
      cwd: rootPath,
      env: { ...process.env, NODE_OPTIONS: "", ...env },
    });
    let stdout = "";
    let stderr = "";
    let settled = false;
    const timer = setTimeout(() => {
      if (settled) return;
      settled = true;
      child.kill("SIGKILL");
      rejectRun(new Error(`serve child timed out: ${args.join(" ")} stderr=${stderr}`));
    }, timeoutMs);
    child.stdout.on("data", (chunk) => { stdout += chunk; });
    child.stderr.on("data", (chunk) => { stderr += chunk; });
    child.once("error", (error) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      rejectRun(error);
    });
    child.once("close", (code, signal) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolveRun({ code, signal, stdout, stderr });
    });
  });
}

test("runServeCommand rejects non-integer and out-of-range ports before touching the filesystem", async () => {
  assert.equal(DEFAULT_SERVE_PORT, 4173);
  for (const port of [0, 65536, -1, 1.5, NaN, "4173", null]) {
    await assert.rejects(
      () => runServeCommand({ dir: "/tmp/r20-serve-never-exists", port }),
      (error) => error.code === "CLI_INVALID_PORT"
        && Object.is(error.actual, port)
        && /Port must be an integer from 1 to 65535/u.test(error.message),
    );
  }
});

test("runServeCommand reports a missing serve directory without starting a server", async (t) => {
  const dir = await withTempDir(t, "r20-serve-missing-");
  const missing = resolve(dir, "absent");
  await assert.rejects(
    () => runServeCommand({ dir: missing, port: 12345 }),
    (error) => error.code === "CLI_SERVE_DIRECTORY_MISSING"
      && error.path === missing
      && error.message.includes(missing),
  );
  const relative = "r20-serve-relative-missing-xyz";
  await assert.rejects(
    () => runServeCommand({ dir: relative, port: 12345 }),
    (error) => error.code === "CLI_SERVE_DIRECTORY_MISSING"
      && error.path === resolve(process.cwd(), relative),
  );
});

test("runServeCommand propagates non-ENOENT filesystem errors", async (t) => {
  if (typeof process.getuid === "function" && process.getuid() === 0) {
    t.skip("root bypasses directory permissions");
    return;
  }
  const dir = await withTempDir(t, "r20-serve-eacces-");
  const locked = resolve(dir, "locked");
  await mkdir(locked);
  await chmod(locked, 0o000);
  try {
    await assert.rejects(
      () => runServeCommand({ dir: resolve(locked, "child"), port: 12345 }),
      (error) => error.code === "EACCES" && error.name !== "EcolabCliError",
    );
  } finally {
    await chmod(locked, 0o700);
  }
  if (process.platform !== "win32") {
    await assert.rejects(
      () => runServeCommand({ dir: "/dev/null/child", port: 12345 }),
      (error) => error.code === "ENOTDIR" && error.name !== "EcolabCliError",
    );
  }
});

test("serve exits with code 1 when the port is already in use, without opening a browser", async (t) => {
  const dir = await withTempDir(t, "r20-serve-busy-");
  await writeFile(resolve(dir, "index.html"), "<!doctype html><title>r20</title>\n", "utf8");
  const emptyBin = resolve(dir, "empty-bin");
  await mkdir(emptyBin);
  const blocker = createServer();
  await new Promise((resolveListen, rejectListen) => {
    blocker.once("error", rejectListen);
    blocker.listen(0, "127.0.0.1", resolveListen);
  });
  const port = blocker.address().port;
  try {
    for (const extra of [[], ["--open"]]) {
      const result = await runServeChild(
        ["serve", "--dir", dir, "--port", String(port), ...extra],
        extra.includes("--open") ? { env: { PATH: emptyBin } } : {},
      );
      assert.equal(result.code, 1, `${extra.join(" ")} stderr=${result.stderr}`);
      assert.equal(result.signal, null);
      assert.equal(result.stdout, "");
      assert.match(result.stderr, new RegExp(`Port ${port} is already in use`, "u"));
    }
    const dev = await runServeChild(["serve", "--port", String(port)]);
    assert.equal(dev.code, 1, `development stderr=${dev.stderr}`);
    assert.equal(dev.signal, null);
    assert.equal(dev.stdout, "");
    assert.match(dev.stderr, new RegExp(`Port ${port} is already in use`, "u"));
    if (!existsSync(resolve(rootPath, "dist/web/index.html"))) {
      assert.match(dev.stderr, /dist\/web is missing; serving the source tree in development mode/u);
    }
  } finally {
    await new Promise((resolveClose) => blocker.close(resolveClose));
  }
});

test("serve starts on a free loopback port and exits cleanly on SIGTERM", async (t) => {
  const dir = await withTempDir(t, "r20-serve-live-");
  await writeFile(resolve(dir, "index.html"), "<!doctype html><title>r20</title>\n", "utf8");
  const probe = createServer();
  await new Promise((resolveListen, rejectListen) => {
    probe.once("error", rejectListen);
    probe.listen(0, "127.0.0.1", resolveListen);
  });
  const port = probe.address().port;
  await new Promise((resolveClose) => probe.close(resolveClose));

  const child = spawn(process.execPath, [cliPath, "serve", "--dir", dir, "--port", String(port)], {
    cwd: rootPath,
    env: { ...process.env, NODE_OPTIONS: "" },
  });
  let stdout = "";
  let stderr = "";
  child.stdout.on("data", (chunk) => { stdout += chunk; });
  child.stderr.on("data", (chunk) => { stderr += chunk; });
  const closed = new Promise((resolveClose) => {
    child.once("error", (error) => resolveClose({ code: null, signal: null, error }));
    child.once("close", (code, signal) => resolveClose({ code, signal }));
  });
  let exitTimer;
  try {
    const deadline = Date.now() + 30_000;
    while (
      !stdout.includes("Press Ctrl+C to stop Ecolab.")
      && child.exitCode === null
      && child.signalCode === null
      && Date.now() < deadline
    ) {
      await new Promise((resolveWait) => setTimeout(resolveWait, 20));
    }
    assert.ok(
      stdout.includes(`Serving ${dir} at http://127.0.0.1:${port}`),
      `stdout=${stdout} stderr=${stderr}`,
    );
    assert.match(stdout, /Press Ctrl\+C to stop Ecolab\./u);
    child.kill("SIGTERM");
    const result = await Promise.race([
      closed,
      new Promise((_, reject) => {
        exitTimer = setTimeout(() => reject(new Error(`serve did not exit; stderr=${stderr}`)), 30_000);
      }),
    ]);
    assert.equal(result.error, undefined);
    assert.equal(result.code, 0);
    assert.equal(result.signal, null);
  } finally {
    clearTimeout(exitTimer);
    if (child.exitCode === null && child.signalCode === null) child.kill("SIGKILL");
    await closed;
  }
});
