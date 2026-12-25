import { writeFileSync } from "node:fs";

const reportPath = process.env.ECOLAB_TEST_REPORT;
const ARTIFICIAL_SKIP = "test name does not match pattern";

function errorDetails(error) {
  if (!error) return null;
  if (typeof error === "string") return { message: error };
  return {
    name: error.name ?? null,
    message: error.message ?? String(error),
    stack: error.stack ?? null,
    code: error.code ?? null,
    failureType: error.failureType ?? null,
    cause: error.cause ? errorDetails(error.cause) : null,
  };
}

export default async function* reporter(source) {
  const results = [];
  const counts = { pass: 0, fail: 0, skipped: 0, todo: 0, cancelled: 0 };
  for await (const event of source) {
    if (event.type !== "test:pass" && event.type !== "test:fail") continue;
    const data = event.data ?? {};
    const skip = data.skip ?? null;
    const todo = data.todo ?? null;
    const artificial = skip === ARTIFICIAL_SKIP;
    const record = {
      name: data.name ?? "",
      file: data.file ?? "",
      nesting: data.nesting ?? 0,
      type: event.type,
      duration_ms: Number(data.details?.duration_ms ?? 0),
      skip,
      todo,
      artificial,
    };
    if (event.type === "test:fail") record.error = errorDetails(data.details?.error);
    results.push(record);
    if (artificial) continue;
    if (event.type === "test:fail") {
      if (record.error?.failureType === "cancelledByParent") counts.cancelled += 1;
      else counts.fail += 1;
    } else if (todo) counts.todo += 1;
    else if (skip) counts.skipped += 1;
    else counts.pass += 1;
  }
  const tests = counts.pass + counts.fail + counts.skipped + counts.todo + counts.cancelled;
  if (reportPath) {
    writeFileSync(reportPath, JSON.stringify({ counts: { ...counts, tests }, results }, null, 2));
  }
  yield `job report: pass=${counts.pass} fail=${counts.fail} skipped=${counts.skipped} todo=${counts.todo} cancelled=${counts.cancelled}\n`;
}
