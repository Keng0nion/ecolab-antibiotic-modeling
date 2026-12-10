import { mkdir, rm } from "node:fs/promises";

const root = new URL("../", import.meta.url);
// No trailing slash: a URL ending in "/" is resolved to a path that must be a
// directory, so a build that crashed after creating a *file* named dist would
// fail here with ENOTDIR instead of being cleaned away.
const dist = new URL("dist", root);

await rm(dist, { recursive: true, force: true });
await mkdir(dist, { recursive: true });
console.log("Cleaned dist/ for a full build.");
