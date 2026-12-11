import assert from "node:assert/strict";
import test from "node:test";
import { clock, dateLabel, screen, week } from "../app/owner.mjs";

test("only a resolved profile opens the dashboard", () => {
  assert.equal(screen(null), "loading");
  assert.equal(screen("offline"), "offline");
  assert.equal(screen({ setup: true, profile: null }), "setup");
  assert.equal(screen({ setup: false, profile: null }), "login");
  assert.equal(screen({ setup: false, profile: {} }), "dashboard");
});
test("owner time determines greeting and date across midnight", () => {
  const instant = new Date("2027-01-01T00:15:00Z");
  const west = clock(instant, "America/Los_Angeles");
  assert.equal(west.hour, 16);
  assert.equal(dateLabel(west.day, "en-US"), "Thursday, December 31");
  const london = clock(instant, "Europe/London");
  assert.equal(london.hour, 0);
  // en-GB punctuation varies with the bundled CLDR data, so ignore the comma.
  assert.equal(
    dateLabel(london.day, "en-GB").replace(",", ""),
    "Friday 1 January",
  );
});
test("Sunday ends a Monday-first week even across daylight saving", () => {
  const { day, hour } = clock(new Date("2026-03-29T01:30Z"), "Europe/London");
  assert.equal(hour, 2);
  assert.deepEqual(
    week(day).map((d) => d.getUTCDate()),
    [23, 24, 25, 26, 27, 28, 29],
  );
});
test("an unsupported stored zone uses UTC and flags the fallback", () => {
  const instant = new Date("2027-01-01T00:15Z");
  const result = clock(instant, "Unknown/City");
  assert.equal(result.fallback, true);
  assert.equal(result.hour, 0);
  assert.equal(result.day.toISOString(), "2027-01-01T00:00:00.000Z");
  assert.equal(clock(instant, "UTC").fallback, false);
});
test("profile refresh keeps drafts and updates untouched or reverted fields", async () => {
  const { editDraft } = await import("../app/owner.mjs");
  const profile = { locale: "en-GB", theme: "dark", display_name: "First" };
  let draft = editDraft({}, profile, "display_name", "Draft");
  draft = editDraft(draft, profile, "theme", "light");
  draft = editDraft(draft, profile, "theme", "dark");
  assert.deepEqual(
    { ...profile, locale: "en-US", theme: "light", ...draft },
    { locale: "en-US", theme: "light", display_name: "Draft" },
  );
});
