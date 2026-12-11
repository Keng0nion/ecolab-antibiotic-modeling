import test from "node:test";
import assert from "node:assert/strict";

import { evaluateDeadline } from "../licence-deadline.js";

const TODAY = new Date("2026-12-11T00:00:00Z");

test("an unsent email has no deadline, and the script says so instead of guessing", () => {
  const result = evaluateDeadline({ dueDate: null }, TODAY);
  assert.equal(result.scheduled, false);
  assert.match(result.lines.join(" "), /not scheduled/);
});

test("a due date in the future counts calendar days, not working days", () => {
  const result = evaluateDeadline({ dueDate: "2026-12-21", reminderDaysBefore: 7 }, TODAY);
  assert.equal(result.scheduled, true);
  assert.equal(result.remaining, 10);
  assert.equal(result.warned, false);
});

test("the reminder fires inside the window and not one day before it", () => {
  const inside = evaluateDeadline({ dueDate: "2026-12-18", reminderDaysBefore: 7 }, TODAY);
  assert.equal(inside.remaining, 7);
  assert.equal(inside.warned, true);
  assert.match(inside.lines.join(" "), /WARNING/);

  const outside = evaluateDeadline({ dueDate: "2026-12-19", reminderDaysBefore: 7 }, TODAY);
  assert.equal(outside.remaining, 8);
  assert.equal(outside.warned, false);
});

test("an overdue deadline reports how far past it is and points at the runbook", () => {
  const result = evaluateDeadline({ dueDate: "2026-12-01" }, TODAY);
  assert.equal(result.overdue, true);
  assert.equal(result.remaining, -10);
  assert.match(result.lines.join(" "), /OVERDUE by 10 day/);
  assert.match(result.lines.join(" "), /option-b-runbook/);
});

test("the default reminder window is seven days when the config omits it", () => {
  const result = evaluateDeadline({ dueDate: "2026-12-15" }, TODAY);
  assert.equal(result.remaining, 4);
  assert.equal(result.warned, true);
});
