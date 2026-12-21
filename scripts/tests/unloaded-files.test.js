/**
 * Guards the never-loaded allow-list.
 *
 * data/derived/coverage-baseline.json lists the files the coverage gate is
 * allowed to see with no test behind them. The gate enforces one direction
 * only — the set may not grow — so on its own the list can rot in the other
 * direction: a file can be listed with no reason, stay listed after it is no
 * longer unloaded, or be listed after it has been renamed or deleted.
 *
 * This test closes that side. It is deliberately literal: the expected list is
 * written out here with its reason, so any change to the allow-list is a diff
 * in two places and a reviewer sees both. The reasons themselves live in
 * docs/coverage-report.md, appendix "13 个从未加载文件的处置（A3）", and each
 * one must still be there as a `| path | 允许清单 |` row.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { access, readFile } from "node:fs/promises";

const rootPath = new URL("../../", import.meta.url);
const baseline = JSON.parse(await readFile(new URL("data/derived/coverage-baseline.json", rootPath), "utf8"));
const report = await readFile(new URL("docs/coverage-report.md", rootPath), "utf8");

const ALLOWED = [
  {
    path: "scripts/audit-data.js",
    reason: "Needs the three XLSX payloads under data/raw, which .gitignore excludes; npm run check runs it once the payload is present.",
  },
  {
    path: "scripts/clean-dist.js",
    reason: "Its test must run a copy: the script deletes whatever dist/ sits beside it, so running the repository copy would wipe a developer's build. V8 attributes the coverage to the temp path.",
  },
  {
    path: "scripts/build-cross-condition-panel.js",
    reason: "Needs the Round02 workbook to rebuild the panel; the committed panel under validation/datasets is what the conformal test consumes.",
  },
  {
    path: "scripts/smoke-safari.js",
    reason: "Needs macOS safaridriver plus a built dist/web, and a test suite should not launch a real browser anyway; neither exists on the CI runner.",
  },
  {
    path: "scripts/smoke-startup-chrome.js",
    reason: "Needs a local Chrome binary plus a built dist/web, and a test suite should not launch a real browser anyway; neither exists on the CI runner.",
  },
  {
    path: "src/app/boot-watchdog.js",
    reason: "Reads document.querySelector('#app') and starts a timer at module scope; Node has no DOM, and splitting it out would change the app start path.",
  },
  {
    path: "src/app/charts.js",
    reason: "SVG/DOM drawing module built on document.createElementNS and layout queries; it only ever runs inside a real browser.",
  },
  {
    path: "src/app/main.js",
    reason: "Browser UI entry point that binds the real DOM and a Worker at module scope; the Node suite does not boot the app shell.",
  },
];

test("the allow-list is exactly the files this test knows the reason for", () => {
  const listed = [...(baseline.unloadedFiles ?? [])].sort();
  assert.deepEqual(listed, ALLOWED.map(({ path }) => path).sort());
});

test("the allow-list has no duplicates", () => {
  const listed = baseline.unloadedFiles ?? [];
  assert.equal(new Set(listed).size, listed.length);
});

test("every allow-listed file still exists, so the list cannot name a deleted or renamed path", async () => {
  for (const { path } of ALLOWED) {
    await access(new URL(path, rootPath));
  }
});

test("every allow-listed file carries a reason long enough to be a reason", () => {
  for (const { path, reason } of ALLOWED) {
    assert.ok(reason.trim().length >= 80, `${path} needs a written reason, not a label`);
    assert.doesNotMatch(reason, /\bTODO\b|\bTBD\b/iu, path);
  }
});

test("docs/coverage-report.md still records each allow-listed file as 允许清单", () => {
  for (const { path } of ALLOWED) {
    assert.ok(
      report.includes(`| \`${path}\` | 允许清单`),
      `docs/coverage-report.md must keep a "| \`${path}\` | 允许清单" row in the A3 appendix`,
    );
  }
});

test("the headline count in the report matches the size of this list", () => {
  // The section heading states "8 / 13". A list that changes without the
  // heading following it is the exact drift this file exists to catch.
  assert.ok(
    report.includes(`## 从未被任何测试加载的文件（${ALLOWED.length} / 13`),
    `docs/coverage-report.md must keep the heading "从未被任何测试加载的文件（${ALLOWED.length} / 13"`,
  );
  assert.ok(report.includes("### 一、本轮补上测试、已从白名单移除的 5 个文件"));
});
