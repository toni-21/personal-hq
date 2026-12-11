import assert from "node:assert/strict";
import test from "node:test";
import {
  filterReports,
  reportDate,
  reportKindLabel,
} from "../app/report-helpers.mjs";

/** @type {Array<{id:string,kind:"daily"|"weekly",title:string,summary:string,created_at:string|null}>} */
const reports = [
  {
    id: "1",
    kind: "daily",
    title: "Daily briefing — 2026-12-09",
    summary: "Two tasks due.",
    created_at: "2026-12-09T08:00:00Z",
  },
  {
    id: "2",
    kind: "weekly",
    title: "Weekly review — local models",
    summary: "",
    created_at: "2026-12-08T18:00:00Z",
  },
];

test("a blank query returns every report", () => {
  assert.deepEqual(filterReports(reports, "  "), reports);
});

test("search matches title, kind label and summary", () => {
  assert.deepEqual(
    filterReports(reports, "briefing").map((report) => report.id),
    ["1"],
  );
  assert.deepEqual(
    filterReports(reports, "weekly").map((report) => report.id),
    ["2"],
  );
  assert.deepEqual(
    filterReports(reports, "tasks due").map((report) => report.id),
    ["1"],
  );
  assert.deepEqual(filterReports(reports, "nothing"), []);
});

test("labels and dates are presentable", () => {
  assert.equal(reportKindLabel("daily"), "Daily");
  assert.equal(reportKindLabel("weekly"), "Weekly");
  assert.equal(reportKindLabel("weekly"), "Weekly");
  assert.equal(reportDate(reports[0]), "2026-12-09");
  assert.equal(
    reportDate({ id: "3", kind: "daily", title: "Empty", created_at: null }),
    "No date",
  );
});
