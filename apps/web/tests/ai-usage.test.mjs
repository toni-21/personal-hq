import assert from "node:assert/strict";
import test from "node:test";
import { usageView } from "../app/ai-usage.mjs";

const base = {
  configured: true,
  budget_gbp: 5,
  spent_gbp: 1.23,
  percent: 24.6,
  limit_usd: 6.35,
  resets_at: "2027-01-01T00:00:00.000Z",
};

test("hides when unconfigured", () =>
  assert.equal(usageView({ configured: false }), null));

test("formats the badge", () => {
  const view = usageView(base);
  assert.ok(view);
  assert.equal(view.label, "£1.23 / £5.00");
  assert.equal(view.state, "ok");
});

/** @type {Array<[number, "warn"|"high"|"critical"|"over"]>} */
const states = [
  [50, "warn"],
  [75, "high"],
  [90, "critical"],
  [100, "over"],
];

for (const [percent, state] of states) {
  test(`state at ${percent}`, () => {
    assert.equal(usageView({ ...base, percent })?.state, state);
  });
}

test("detail names the reset date and provider limit", () => {
  const view = usageView(base);
  assert.ok(view);
  assert.match(view.detail, /2027-01-01/);
  assert.match(view.detail, /\$6\.35/);
});

test("shows remaining and over-budget", () => {
  const view = usageView(base);
  assert.ok(view);
  assert.match(view.remaining, /£3\.77 remaining/);
  const over = usageView({
    ...base,
    spent_gbp: 5.5,
    remaining_gbp: -0.5,
    percent: 110,
  });
  assert.ok(over);
  assert.match(over.remaining, /£0\.50 over budget/);
});

test("omits a null provider limit instead of claiming zero", () => {
  const view = usageView({ ...base, limit_usd: null });
  assert.ok(view);
  assert.match(view.provider, /no provider limit/i);
  assert.doesNotMatch(view.provider, /\$0\.00/);
});

test("falls back to the reset interval when resets_at is null", () => {
  const view = usageView({ ...base, resets_at: null, limit_reset: "monthly" });
  assert.ok(view);
  assert.match(view.meta, /monthly/);
});
