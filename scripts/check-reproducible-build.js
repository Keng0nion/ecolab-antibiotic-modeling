import { execFile } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, isAbsolute, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import { fileInventory } from "./lib/release-utils.js";

const execute = promisify(execFile);
const rootPath = fileURLToPath(new URL("../", import.meta.url));
const temporaryRoot = await mkdtemp(resolve(tmpdir(), "ecolab-reproducible-build-"));

function parseArguments(argv) {
  let outPath = null;
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    if (argument === "--out") {
      outPath = argv[index + 1];
      if (!outPath || outPath.startsWith("--")) throw new Error("--out needs a path.");
      index += 1;
    } else if (argument.startsWith("--out=")) {
      outPath = argument.slice("--out=".length);
      if (!outPath) throw new Error("--out needs a path.");
    } else {
      throw new Error(`Unknown argument: ${argument}`);
    }
  }
  return { outPath };
}

function manifestText(inventory) {
  return inventory.map(({ sha256, path }) => `${sha256}  ${path}\n`).join("");
}

function aggregateSha256(inventory) {
  return createHash("sha256").update(manifestText(inventory)).digest("hex");
}

function summarize(inventory, prefix) {
  const subset = inventory.filter(({ path }) => path.startsWith(`${prefix}/`));
  return {
    files: subset.length,
    bytes: subset.reduce((sum, file) => sum + file.bytes, 0),
    aggregateSha256: aggregateSha256(subset),
  };
}

function assertOutsideReleaseTrees(label, target) {
  for (const [name, root] of [["core", resolve(rootPath, "dist/core")], ["web", resolve(rootPath, "dist/web")]]) {
    const relation = relative(root, target);
    if (relation === "" || (!relation.startsWith(`..${sep}`) && relation !== ".." && !isAbsolute(relation))) {
      throw new Error(`${label} must not be written inside the ${name} release tree: ${target}`);
    }
  }
}

async function build(name) {
  const parent = resolve(temporaryRoot, name);
  const core = resolve(parent, "core");
  const web = resolve(parent, "web");
  const [coreResult, webResult] = await Promise.allSettled([
    execute(process.execPath, ["scripts/build-core.js", "--out-dir", core], {
      cwd: rootPath,
      timeout: 60_000,
      maxBuffer: 1024 * 1024,
    }),
    execute(process.execPath, ["scripts/build-web.js", "--out-dir", web], {
      cwd: rootPath,
      timeout: 60_000,
      maxBuffer: 1024 * 1024,
    }),
  ]);
  if (coreResult.status === "rejected") throw coreResult.reason;
  if (webResult.status === "rejected") throw webResult.reason;
  const inventory = [
    ...await fileInventory(core, "core"),
    ...await fileInventory(web, "web"),
  ].sort((left, right) => left.path.localeCompare(right.path, "en"));
  return inventory.map(({ path, bytes, sha256 }) => ({ path, bytes, sha256 }));
}

try {
  const { outPath } = parseArguments(process.argv.slice(2));
  const [firstResult, secondResult] = await Promise.allSettled([build("first"), build("second")]);
  if (firstResult.status === "rejected") throw firstResult.reason;
  if (secondResult.status === "rejected") throw secondResult.reason;
  const first = firstResult.value;
  const second = secondResult.value;
  if (first.length === 0) {
    throw new Error("Clean builds produced no files; refusing to call them reproducible.");
  }
  const paths = new Set(first.map(({ path }) => path));
  for (const required of ["core/package.json", "web/index.html"]) {
    if (!paths.has(required)) throw new Error(`Clean build is missing ${required}.`);
  }
  const firstText = JSON.stringify(first);
  const secondText = JSON.stringify(second);
  if (firstText !== secondText) {
    const firstByPath = new Map(first.map((file) => [file.path, file]));
    const secondByPath = new Map(second.map((file) => [file.path, file]));
    const differingPaths = [...new Set([...firstByPath.keys(), ...secondByPath.keys()])].sort();
    const differences = differingPaths.filter((path) => JSON.stringify(firstByPath.get(path)) !== JSON.stringify(secondByPath.get(path)));
    throw new Error(`Clean builds are not reproducible. Differing paths:\n${differences.join("\n")}`);
  }
  const provenance = {
    kind: "ecolab.reproducible-build",
    schemaVersion: "1.0.0",
    reproducible: true,
    files: first.length,
    bytes: first.reduce((sum, file) => sum + file.bytes, 0),
    nodeVersion: process.version,
    platform: process.platform,
    arch: process.arch,
    aggregateSha256: aggregateSha256(first),
    core: summarize(first, "core"),
    web: summarize(first, "web"),
  };
  console.log(`Two clean temporary builds are byte-for-byte reproducible across ${first.length} files.`);
  console.log(`Provenance: node=${provenance.nodeVersion} platform=${provenance.platform}/${provenance.arch} files=${provenance.files} bytes=${provenance.bytes} aggregate SHA-256=${provenance.aggregateSha256}`);
  if (outPath !== null) {
    const target = resolve(rootPath, outPath);
    assertOutsideReleaseTrees("--out", target);
    await mkdir(dirname(target), { recursive: true });
    await writeFile(target, `${JSON.stringify(provenance, null, 2)}\n`, "utf8");
    console.log(`Provenance written to ${target}`);
  }
} finally {
  await rm(temporaryRoot, { recursive: true, force: true });
}
