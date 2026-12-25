import { execFile, spawnSync } from "node:child_process";
import { readdir, readFile } from "node:fs/promises";
import { extname, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import vm from "node:vm";

const execute = promisify(execFile);
const rootPath = fileURLToPath(new URL("../", import.meta.url));
const roots = ["bin", "src", "scripts"];
const concurrency = 32;

if (typeof vm.SourceTextModule !== "function") {
  if (process.env.ECOLAB_CHECK_SYNTAX_REEXEC === "1") {
    throw new Error("vm.SourceTextModule is unavailable even with --experimental-vm-modules.");
  }
  const result = spawnSync(
    process.execPath,
    [
      "--experimental-vm-modules",
      "--disable-warning=ExperimentalWarning",
      fileURLToPath(import.meta.url),
      ...process.argv.slice(2),
    ],
    { stdio: "inherit", env: { ...process.env, ECOLAB_CHECK_SYNTAX_REEXEC: "1" } },
  );
  process.exit(result.status ?? 1);
}

async function listJavaScript(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const fullPath = resolve(directory, entry.name);
    if (entry.isDirectory()) files.push(...await listJavaScript(fullPath));
    else if (entry.isFile() && extname(entry.name) === ".js") files.push(fullPath);
  }
  return files;
}

const files = (await Promise.all(roots.map((root) => listJavaScript(resolve(rootPath, root)))))
  .flat()
  .sort();
const failures = new Array(files.length).fill(null);
let next = 0;

async function checkFile(file) {
  try {
    const source = await readFile(file, "utf8");
    new vm.SourceTextModule(source, { identifier: file });
    return null;
  } catch {
    try {
      await execute(process.execPath, ["--check", file], { cwd: rootPath, timeout: 60_000 });
      return null;
    } catch (error) {
      return { file: relative(rootPath, file), message: error.stderr || error.message };
    }
  }
}

async function worker() {
  while (next < files.length) {
    const index = next;
    next += 1;
    failures[index] = await checkFile(files[index]);
  }
}

await Promise.all(Array.from({ length: Math.min(concurrency, files.length) }, () => worker()));
const reported = failures.filter(Boolean);
if (reported.length > 0) {
  for (const failure of reported) console.error(`${failure.file}: ${failure.message}`);
  process.exitCode = 1;
} else {
  console.log(`Syntax check passed for ${files.length} JavaScript files.`);
}
