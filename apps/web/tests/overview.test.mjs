import assert from "node:assert/strict";
import test from "node:test";
import {
  addDays,
  commitments,
  dayOf,
  daysBetween,
  dueTasks,
  isoWeek,
  localToday,
  momentum,
  monthCalendar,
  nextTask,
  recent,
  relativeDay,
  startOfWeek,
  weekday,
} from "../app/overview-helpers.mjs";

const london = "Europe/London";
const today = "2026-12-07";

/** @type {any[]} */
const items = [
  {
    id: "root",
    parent_id: null,
    name: "Barcelona",
    kind: "endeavour",
    status: "active",
    archived: false,
    updated_at: "2026-12-06T10:00:00Z",
  },
  {
    id: "flights",
    parent_id: "root",
    name: "Book flights",
    kind: "task",
    status: "active",
    archived: false,
    due_at: "2026-12-07T18:00:00Z",
    updated_at: "2026-12-07T09:00:00Z",
  },
  {
    id: "visa",
    parent_id: "root",
    name: "Visa",
    kind: "task",
    status: "active",
    archived: false,
    due_at: "2026-12-06T09:00:00Z",
    updated_at: "2026-12-05T09:00:00Z",
  },
  {
    id: "later",
    parent_id: "root",
    name: "Later",
    kind: "task",
    status: "active",
    archived: false,
    due_at: "2026-12-09T09:00:00Z",
    updated_at: "2026-12-07T11:00:00Z",
  },
  {
    id: "done",
    parent_id: "root",
    name: "Done task",
    kind: "task",
    status: "done",
    archived: false,
    due_at: "2026-12-06T09:00:00Z",
    completed_at: "2026-12-06T12:00:00Z",
    updated_at: "2026-12-06T12:00:00Z",
  },
  {
    id: "gym",
    parent_id: null,
    name: "Gym",
    kind: "commitment",
    status: "active",
    archived: false,
    times_per_week: 3,
    checkin_dates: ["2026-12-02", "2026-12-04"],
    streak_weeks: 2,
    updated_at: "2026-12-04T20:00:00Z",
  },
  {
    id: "paused",
    parent_id: null,
    name: "Paused",
    kind: "commitment",
    status: "paused",
    archived: false,
    times_per_week: 2,
    checkin_dates: [],
    updated_at: "2026-12-01T20:00:00Z",
  },
  {
    id: "archived",
    parent_id: null,
    name: "Archived",
    kind: "task",
    status: "active",
    archived: true,
    due_at: "2026-12-06T09:00:00Z",
    updated_at: "2026-12-06T09:00:00Z",
  },
];

test("local dates follow the profile zone across midnight", () => {
  const late = "2026-12-07T23:30:00Z";
  assert.equal(dayOf(late, "Europe/London"), "2026-12-07");
  assert.equal(dayOf(late, "Pacific/Auckland"), "2026-12-08");
  assert.equal(localToday(london, new Date("2026-12-07T12:00:00Z")), today);
});

test("week maths starts on Monday and counts days", () => {
  assert.equal(startOfWeek("2026-12-07"), "2026-12-07");
  assert.equal(startOfWeek("2026-12-13"), "2026-12-07");
  assert.equal(addDays("2026-12-07", -1), "2026-12-06");
  assert.equal(daysBetween("2026-12-05", "2026-12-07"), 2);
  assert.equal(weekday("2026-12-07"), "Mon");
  assert.equal(isoWeek("2026-12-07"), 50);
  assert.equal(isoWeek("2026-01-01"), 1);
});

test("due tasks include overdue and today, never future or archived", () => {
  const result = dueTasks(items, london, today);
  assert.deepEqual(
    result.map((entry) => entry.item.id),
    ["visa", "flights"],
  );
  assert.equal(result[0].overdue, true);
  assert.equal(result[1].overdue, false);
});

test("commitments expose this week's count and progress", () => {
  const result = commitments(items);
  assert.equal(result.length, 1);
  assert.equal(result[0].item.id, "gym");
  assert.equal(result[0].count, 2);
  assert.equal(result[0].target, 3);
  assert.equal(result[0].met, false);
  assert.equal(result[0].progress, 2 / 3);
});

test("recent nodes are newest first and exclude archived", () => {
  assert.deepEqual(
    recent(items, 3).map((item) => item.id),
    ["later", "flights", "done"],
  );
});

test("momentum counts completed tasks on each of the last seven days", () => {
  const days = momentum(items, london, today);
  assert.equal(days.length, 7);
  assert.equal(days.at(-1)?.day, today);
  assert.equal(days.at(-1)?.today, true);
  assert.equal(days.find((day) => day.day === "2026-12-06")?.count, 1);
  assert.equal(days.filter((day) => day.count === 0).length, 6);
});

test("next task finds the earliest open task in the branch", () => {
  assert.equal(nextTask(items, "root", london)?.id, "visa");
  assert.equal(nextTask(items, "gym", london), null);
});

test("relative labels stay in the owner's day", () => {
  assert.equal(relativeDay("2026-12-07T09:00:00Z", london, today), "today");
  assert.equal(relativeDay("2026-12-06T09:00:00Z", london, today), "yesterday");
  assert.equal(
    relativeDay("2026-12-04T09:00:00Z", london, today),
    "3 days ago",
  );
});

test("month calendar counts due and completed tasks in the local month", () => {
  const calendar = monthCalendar(items, london, today);
  assert.equal(calendar.label, "December 2026");
  assert.equal(calendar.weeks.length, 6);
  const days = calendar.weeks.flat();
  assert.equal(days.find((day) => day.day === "2026-12-06")?.due, 1);
  assert.equal(days.find((day) => day.day === "2026-12-06")?.completed, 1);
  assert.equal(days.find((day) => day.day === "2026-12-07")?.today, true);
});
