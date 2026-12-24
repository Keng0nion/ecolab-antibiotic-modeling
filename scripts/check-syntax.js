import { execFile } from "node:child_process";
import { readdir } from "node:fs/promises";
import { extname, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";

const execute = promisify(execFile);
const rootPath = fileURLToPath(new URL("../", import.meta.url));
const roots = ["bin", "src", "scripts"];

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
const failures = [];
let next = 0;

async function worker() {
  while (next < files.length) {
    const file = files[next];
    next += 1;
    try {
      await execute(process.execPath, ["--check", file], { cwd: rootPath, timeout: 60_000 });
    } catch (error) {
      failures.push({ file: relative(rootPath, file), message: error.stderr || error.message });
    }
  }
}

await Promise.all(Array.from({ length: 4 }, () => worker()));
if (failures.length > 0) {
  for (const failure of failures) console.error(`${failure.file}: ${failure.message}`);
  process.exitCode = 1;
} else {
  console.log(`Syntax check passed for ${files.length} JavaScript files.`);
}
