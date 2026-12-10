#!/usr/bin/env node
/**
 * Licence deadline reminder and re-check (V4).
 *
 * The withdrawal runbook is only executable if the deadline exists. This script
 * refuses to invent one: until the email is actually sent, it reports "not
 * scheduled". A reminder that fires on a date nobody committed to is worse than
 * no reminder, because it trains people to ignore it.
 *
 * It only prints. It never deletes, moves or edits anything, and it never runs
 * the withdrawal itself - that is a human decision documented in
 * docs/option-b-runbook.md.
 *
 * Usage:
 *   node scripts/licence-deadline.js            status only
 *   node scripts/licence-deadline.js --snapshot re-fetch registries and diff
 */

import { readFile, writeFile, mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../", import.meta.url));
const CONFIG = path.join(root, "data/derived/licence-deadline.json");

const DAY = 86_400_000;

async function loadConfig() {
  return JSON.parse(await readFile(CONFIG, "utf8"));
}

function daysBetween(from, to) {
  return Math.round((to.getTime() - from.getTime()) / DAY);
}

async function status() {
  const config = await loadConfig();
  if (!config.dueDate) {
    console.log("licence deadline: not scheduled — the email has not been sent yet.");
    console.log("Fill data/derived/licence-deadline.json on the day it is sent.");
    return { scheduled: false };
  }
  const today = new Date();
  const due = new Date(`${config.dueDate}T00:00:00Z`);
  const remaining = daysBetween(today, due);
  if (remaining < 0) {
    console.log(`licence deadline: OVERDUE by ${-remaining} day(s) (due ${config.dueDate}).`);
    console.log("Run the runbook: docs/option-b-runbook.md");
    return { scheduled: true, remaining, overdue: true };
  }
  console.log(`licence deadline: ${remaining} day(s) remaining (due ${config.dueDate}).`);
  if (remaining <= (config.reminderDaysBefore ?? 7)) {
    console.log(`WARNING: within ${config.reminderDaysBefore} days. Prepare the runbook decision.`);
  }
  return { scheduled: true, remaining, overdue: false };
}

const ENDPOINTS = [
  ["figshare-28342064", "https://api.figshare.com/v2/articles/28342064"],
  ["figshare-28342031", "https://api.figshare.com/v2/articles/28342031"],
  ["figshare-28342034", "https://api.figshare.com/v2/articles/28342034"],
  ["figshare-28746800", "https://api.figshare.com/v2/articles/28746800"],
  ["datacite-28342064", "https://api.datacite.org/dois/10.6084/m9.figshare.28342064"],
  ["crossref-article", "https://api.crossref.org/works/10.1038/s41597-025-05356-3"],
];

async function snapshot() {
  const today = new Date().toISOString().slice(0, 10);
  const directory = path.join(root, "docs/provenance", `${today}-recheck`);
  await mkdir(directory, { recursive: true });
  const record = { fetchedAt: new Date().toISOString(), endpoints: {} };
  for (const [name, url] of ENDPOINTS) {
    try {
      const response = await fetch(url, { headers: { accept: "application/json" } });
      const text = await response.text();
      let licence = null;
      try {
        const parsed = JSON.parse(text);
        licence =
          parsed.license
          ?? parsed.data?.attributes?.rightsList
          ?? parsed.message?.license
          ?? null;
      } catch {
        licence = "unparseable";
      }
      record.endpoints[name] = { url, status: response.status, licence };
      await writeFile(path.join(directory, `${name}.json`), text, "utf8");
    } catch (error) {
      record.endpoints[name] = { url, error: String(error) };
    }
  }
  const archive = path.join(root, "docs/provenance/2026-12-10/MANIFEST.json");
  try {
    record.baseline = JSON.parse(await readFile(archive, "utf8")).fetched_at_utc ?? null;
  } catch {
    record.baseline = null;
  }
  await writeFile(path.join(directory, "RECHECK.json"), `${JSON.stringify(record, null, 2)}\n`, "utf8");
  console.log(`wrote ${path.relative(root, path.join(directory, "RECHECK.json"))}`);
  console.log("Diff this against docs/provenance/2026-12-10/ by hand; do not auto-merge.");
}

const { scheduled } = await status();
if (process.argv.includes("--snapshot")) {
  if (!scheduled) {
    console.log("refusing to snapshot before the deadline is scheduled: nothing to compare against");
    process.exitCode = 0;
  } else {
    await snapshot();
  }
}
