/**
 * Tests for scripts/serve-static.js, the server behind `npm run preview` and
 * behind both browser smoke scripts.
 *
 * Nothing in the suite started this server before, so its two security-relevant
 * decisions — which files a request may name, and which methods it may use —
 * were untested. The path guard is the interesting one: it is the only thing
 * between a request and any file on the developer's disk.
 *
 * The server binds 127.0.0.1 only, so a free port on the loopback interface is
 * enough. Each test owns its own document root under the OS temp directory.
 */

import test, { after } from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createServer } from "node:net";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const rootPath = fileURLToPath(new URL("../../", import.meta.url));
const scriptPath = resolve(rootPath, "scripts/serve-static.js");
const fixtures = [];
const children = [];

after(async () => {
  // SIGTERM, not SIGKILL: the server closes its listener and exits, which is
  // also what lets the child flush its V8 coverage into the report.
  await Promise.all(children.map((child) => new Promise((resolveExit) => {
    if (child.exitCode !== null || child.signalCode !== null) {
      resolveExit();
      return;
    }
    child.once("exit", resolveExit);
    child.kill("SIGTERM");
  })));
  await Promise.all(fixtures.map((fixture) => rm(fixture, { recursive: true, force: true })));
});

/** A document root with one file per MIME branch plus a directory index. */
async function documentRoot() {
  const fixture = await mkdtemp(resolve(tmpdir(), "ecolab-serve-static-"));
  fixtures.push(fixture);
  const site = resolve(fixture, "site");
  await mkdir(resolve(site, "assets"), { recursive: true });
  await mkdir(resolve(site, "sub"), { recursive: true });
  await writeFile(resolve(site, "index.html"), "<!doctype html><title>root</title>\n", "utf8");
  await writeFile(resolve(site, "assets/app.css"), "body { margin: 0 }\n", "utf8");
  await writeFile(resolve(site, "data.json"), '{"ok":true}\n', "utf8");
  await writeFile(resolve(site, "notes.txt"), "unmapped extension\n", "utf8");
  await writeFile(resolve(site, "sub/index.html"), "<!doctype html><title>sub</title>\n", "utf8");
  // Deliberately outside the document root: no request may reach it.
  await writeFile(resolve(fixture, "secret.txt"), "must never be served\n", "utf8");
  return site;
}

/** Ask the OS for a port that is free right now, then release it. */
function freePort() {
  return new Promise((resolvePort, reject) => {
    const probe = createServer();
    probe.on("error", reject);
    probe.listen(0, "127.0.0.1", () => {
      const { port } = probe.address();
      probe.close(() => resolvePort(port));
    });
  });
}

async function startServer(site) {
  const port = await freePort();
  const child = spawn(process.execPath, [scriptPath, site, `--port=${port}`], {
    cwd: rootPath,
    stdio: ["ignore", "pipe", "pipe"],
  });
  children.push(child);
  let stderr = "";
  child.stderr.on("data", (chunk) => { stderr += chunk; });
  const base = `http://127.0.0.1:${port}`;
  const deadline = Date.now() + 15_000;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw new Error(`server exited early (${child.exitCode}): ${stderr}`);
    try {
      const response = await fetch(`${base}/index.html`);
      if (response.ok) {
        await response.arrayBuffer();
        return { base, child };
      }
    } catch {
      // not listening yet
    }
    await new Promise((resolveDelay) => setTimeout(resolveDelay, 50));
  }
  throw new Error(`server did not answer within 15 s: ${stderr}`);
}

test("a request for the root serves index.html with the documented headers", async () => {
  const { base } = await startServer(await documentRoot());
  const response = await fetch(`${base}/`);
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("content-type"), "text/html; charset=utf-8");
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.equal(response.headers.get("x-content-type-options"), "nosniff");
  assert.match(await response.text(), /<title>root<\/title>/);
});

test("content-type follows the extension map, and an unmapped extension falls back to octet-stream", async () => {
  const { base } = await startServer(await documentRoot());
  const expectations = [
    ["/assets/app.css", "text/css; charset=utf-8"],
    ["/data.json", "application/json; charset=utf-8"],
    ["/notes.txt", "application/octet-stream"],
  ];
  for (const [path, type] of expectations) {
    const response = await fetch(`${base}${path}`);
    assert.equal(response.status, 200, path);
    assert.equal(response.headers.get("content-type"), type, path);
    await response.arrayBuffer();
  }
});

test("a directory serves its own index.html, with or without a trailing slash", async () => {
  const { base } = await startServer(await documentRoot());
  for (const path of ["/sub/", "/sub"]) {
    const response = await fetch(`${base}${path}`);
    assert.equal(response.status, 200, path);
    assert.match(await response.text(), /<title>sub<\/title>/, path);
  }
});

test("a missing file is 404 and never falls back to a listing or to index.html", async () => {
  const { base } = await startServer(await documentRoot());
  const response = await fetch(`${base}/absent.html`);
  assert.equal(response.status, 404);
  assert.equal(await response.text(), "Not found");
});

test("methods other than GET and HEAD are refused with 405", async () => {
  const { base } = await startServer(await documentRoot());
  for (const method of ["POST", "PUT", "DELETE", "PATCH"]) {
    const response = await fetch(`${base}/index.html`, { method });
    assert.equal(response.status, 405, method);
    assert.equal(await response.text(), "Method not allowed");
  }
});

test("HEAD returns the headers of the GET but no body", async () => {
  const { base } = await startServer(await documentRoot());
  const response = await fetch(`${base}/index.html`, { method: "HEAD" });
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("content-type"), "text/html; charset=utf-8");
  assert.equal(Number(response.headers.get("content-length")), Buffer.byteLength("<!doctype html><title>root</title>\n"));
  assert.equal(await response.text(), "");
});

test("a path that escapes the document root is refused, and the file outside it is not served", async () => {
  const { base } = await startServer(await documentRoot());
  // %2e%2e%2f is "../" once the server decodes it. A literal "../" never
  // arrives: fetch resolves it away first, and so does it for the encoded
  // double-dot *segment* — which is why the second group below comes back 404
  // from inside the root rather than 400 from the guard. Both are refusals;
  // what must never happen is a 200 carrying the file from outside.
  const refusedByGuard = ["/%2e%2e%2fsecret.txt", "/%2e%2e%2f%2e%2e%2fetc%2fhostname", "/sub/%2e%2e%2f%2e%2e%2fsecret.txt"];
  for (const path of refusedByGuard) {
    const response = await fetch(`${base}${path}`);
    assert.equal(response.status, 400, path);
    assert.equal(await response.text(), "Invalid path", path);
  }
  const normalisedAway = ["/%2e%2e/%2e%2e/etc/hostname", "/sub/%2e%2e/%2e%2e/secret.txt"];
  for (const path of normalisedAway) {
    const response = await fetch(`${base}${path}`);
    assert.notEqual(response.status, 200, path);
    const body = await response.text();
    assert.doesNotMatch(body, /must never be served/, path);
    assert.doesNotMatch(body, /localhost|root:/u, path);
  }
});

test("a percent-encoding the server cannot decode is refused rather than crashing it", async () => {
  const { base, child } = await startServer(await documentRoot());
  const response = await fetch(`${base}/%E0%A4%A`);
  assert.equal(response.status, 400);
  assert.equal(await response.text(), "Invalid path");
  assert.equal(child.exitCode, null, "a malformed request must not take the server down");
  // Still serving afterwards.
  assert.equal((await fetch(`${base}/index.html`)).status, 200);
});

test("an unusable port is rejected before the server listens", async () => {
  const site = await documentRoot();
  for (const argument of ["--port=0", "--port=70000", "--port=abc"]) {
    const result = spawn(process.execPath, [scriptPath, site, argument], { cwd: rootPath, stdio: "ignore" });
    const code = await new Promise((resolveCode) => result.on("exit", resolveCode));
    assert.equal(code, 1, argument);
  }
});

test("a missing document root is an error, not an empty server", async () => {
  const fixture = await mkdtemp(resolve(tmpdir(), "ecolab-serve-static-missing-"));
  fixtures.push(fixture);
  const result = spawn(process.execPath, [scriptPath, resolve(fixture, "no-such-directory")], { cwd: rootPath, stdio: "ignore" });
  const code = await new Promise((resolveCode) => result.on("exit", resolveCode));
  assert.equal(code, 1);
});

test("SIGTERM closes the listener and exits cleanly", async () => {
  const { base, child } = await startServer(await documentRoot());
  assert.equal((await fetch(`${base}/index.html`)).status, 200);
  const code = await new Promise((resolveExit) => {
    child.once("exit", (exitCode) => resolveExit(exitCode));
    child.kill("SIGTERM");
  });
  assert.equal(code, 0, "the server must exit 0 on SIGTERM, not be torn down");
  await assert.rejects(fetch(`${base}/index.html`), "the port must be released");
});

test("a port that is already taken is reported by name and exits 1", async () => {
  const { base } = await startServer(await documentRoot());
  const port = Number(new URL(base).port);
  const second = spawn(process.execPath, [scriptPath, await documentRoot(), `--port=${port}`], {
    cwd: rootPath,
    stdio: ["ignore", "ignore", "pipe"],
  });
  let stderr = "";
  second.stderr.on("data", (chunk) => { stderr += chunk; });
  const code = await new Promise((resolveCode) => second.on("exit", resolveCode));
  assert.equal(code, 1);
  assert.match(stderr, new RegExp(`Port ${port} is already in use`, "u"));
  assert.match(stderr, /choose another port/u);
});
