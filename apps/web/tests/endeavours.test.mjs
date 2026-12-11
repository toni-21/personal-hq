import assert from "node:assert/strict";
import test from "node:test";
import {
  allowedChildKinds,
  canMoveItem,
  canParentItem,
  containerRows,
  endeavourPayload,
  isHexColour,
  itemBreadcrumbs,
  itemDescendants,
  itemRows,
  itemTaskCounts,
  KINDS,
  kindLabel,
  orderEndeavours,
  searchNodes,
  statusLabel,
} from "../app/endeavour-helpers.mjs";

test("only six-digit hex colours are accepted", () => {
  assert.equal(isHexColour("#c5b6ff"), true);
  assert.equal(isHexColour("#C5B6FF"), true);
  assert.equal(isHexColour("c5b6ff"), false);
  assert.equal(isHexColour("#fff"), false);
  assert.equal(isHexColour("red"), false);
});

test("containers keep their order and put General first", () => {
  const ordered = orderEndeavours([
    { name: "Zeta", sort_order: 2 },
    { name: "beta", sort_order: 1 },
    { name: "Alpha", sort_order: 1 },
  ]);
  assert.deepEqual(
    ordered.map((endeavour) => endeavour.name),
    ["Alpha", "beta", "Zeta"],
  );
});

test("container payload trims text and fills defaults", () => {
  assert.deepEqual(
    endeavourPayload({
      name: "  Career ",
      why: " Grow ",
      description: " Work ",
      colour: "#699edd",
      icon: "",
      review_cadence: "weekly",
      next_review_on: "2027-01-04",
    }),
    {
      name: "Career",
      why: "Grow",
      description: "Work",
      colour: "#699edd",
      icon: "Layers",
      review_cadence: "weekly",
      next_review_on: "2027-01-04",
    },
  );
  assert.deepEqual(endeavourPayload({ name: " Home " }), {
    name: "Home",
    why: "",
    description: "",
    colour: "#5ab9fc",
    icon: "Layers",
    review_cadence: "none",
    next_review_on: null,
  });
});

/**
 * @param {Partial<{id:string,name:string,why:string,description:string,colour:string,icon:string,review_cadence:string,next_review_on:string|null,status:string,sort_order:number,archived:boolean,is_general:boolean,created_at:string,updated_at:string}>} changes
 */
function container(changes) {
  return {
    id: "",
    name: "",
    why: "",
    description: "",
    colour: "#5ab9fc",
    icon: "Layers",
    review_cadence: "none",
    next_review_on: null,
    status: "active",
    sort_order: 0,
    archived: false,
    is_general: false,
    created_at: "",
    updated_at: "",
    ...changes,
  };
}

/**
 * @param {object} changes
 */
function item(changes) {
  return {
    id: "",
    endeavour_id: "career",
    parent_item_id: null,
    kind: "task",
    name: "",
    description: "",
    status: "active",
    priority: 0,
    sort_order: 0,
    due_at: null,
    target_at: null,
    times_per_week: null,
    completed_at: null,
    created_at: "",
    updated_at: "",
    archived: false,
    linked_ids: [],
    checkin_dates: [],
    streak_weeks: 0,
    recent_weeks: [],
    ...changes,
  };
}

const tree = [
  item({
    id: "cert",
    name: "Certification",
    kind: "goal",
    sort_order: 1,
  }),
  item({
    id: "apply",
    name: "Apply",
    parent_item_id: "cert",
    sort_order: 2,
  }),
  item({
    id: "study",
    name: "study",
    parent_item_id: "cert",
    status: "done",
    sort_order: 1,
  }),
  item({
    id: "stale",
    name: "Stale",
    parent_item_id: "cert",
    status: "done",
    sort_order: 0,
    archived: true,
  }),
  item({ id: "gym", name: "Gym", kind: "commitment", sort_order: 0 }),
  item({
    id: "old",
    name: "Old",
    kind: "project",
    sort_order: 0,
    archived: true,
  }),
  item({ id: "ghost", name: "Ghost", parent_item_id: "old", sort_order: 0 }),
  item({
    id: "loose",
    name: "Loose",
    parent_item_id: "missing",
    sort_order: 0,
  }),
  item({
    id: "foreign",
    name: "Foreign",
    endeavour_id: "home",
    sort_order: 0,
  }),
];

const containers = [
  container({ id: "beta", name: "Beta", sort_order: 2 }),
  container({ id: "alpha", name: "Alpha", sort_order: 1 }),
  container({
    id: "general",
    name: "General",
    sort_order: 9,
    is_general: true,
    archived: true,
  }),
  container({ id: "zeta", name: "Zeta", sort_order: 0 }),
  container({ id: "old", name: "Old area", sort_order: 3, archived: true }),
];

test("kinds and labels are presented in the owner's words", () => {
  assert.deepEqual(KINDS, [
    "goal",
    "project",
    "milestone",
    "task",
    "commitment",
  ]);
  assert.equal(kindLabel("commitment"), "Commitment");
  assert.equal(kindLabel("unknown"), "unknown");
  assert.equal(statusLabel("active"), "Active");
  assert.equal(statusLabel("paused"), "Paused");
  assert.equal(statusLabel("done"), "Done");
});

test("the allowed child matrix covers every kind", () => {
  assert.deepEqual(allowedChildKinds(null), [
    "goal",
    "project",
    "task",
    "commitment",
  ]);
  assert.deepEqual(allowedChildKinds(undefined), allowedChildKinds(null));
  assert.deepEqual(allowedChildKinds("goal"), [
    "milestone",
    "task",
    "commitment",
  ]);
  assert.deepEqual(allowedChildKinds("project"), [
    "milestone",
    "task",
    "commitment",
  ]);
  assert.deepEqual(allowedChildKinds("milestone"), ["task", "commitment"]);
  assert.deepEqual(allowedChildKinds("task"), []);
  assert.deepEqual(allowedChildKinds("commitment"), []);
  assert.deepEqual(allowedChildKinds("unknown"), []);

  /** @type {Array<[string|null, string]>} */
  const allowed = [
    [null, "goal"],
    [null, "project"],
    [null, "task"],
    [null, "commitment"],
    ["goal", "milestone"],
    ["goal", "task"],
    ["goal", "commitment"],
    ["project", "milestone"],
    ["project", "task"],
    ["project", "commitment"],
    ["milestone", "task"],
    ["milestone", "commitment"],
  ];
  for (const [parent, kind] of allowed) {
    assert.equal(canParentItem(kind, parent), true, `${parent} -> ${kind}`);
  }
  /** @type {Array<[string|null, string]>} */
  const refused = [
    [null, "milestone"],
    [null, "endeavour"],
    ["goal", "goal"],
    ["goal", "project"],
    ["project", "goal"],
    ["project", "project"],
    ["milestone", "goal"],
    ["milestone", "project"],
    ["milestone", "milestone"],
    ["task", "goal"],
    ["task", "project"],
    ["task", "milestone"],
    ["task", "task"],
    ["task", "commitment"],
    ["commitment", "goal"],
    ["commitment", "project"],
    ["commitment", "milestone"],
    ["commitment", "task"],
    ["commitment", "commitment"],
  ];
  for (const [parent, kind] of refused) {
    assert.equal(canParentItem(kind, parent), false, `${parent} -> ${kind}`);
  }
});

test("container rows keep General first, sort the rest and hide archives", () => {
  assert.deepEqual(
    containerRows(containers, false).map((row) => row.id),
    ["general", "zeta", "alpha", "beta"],
  );
  assert.deepEqual(
    containerRows(containers, true).map((row) => row.id),
    ["general", "zeta", "alpha", "beta", "old"],
  );
});

test("item rows filter by endeavour, hide archived branches and promote orphans", () => {
  assert.deepEqual(
    itemRows(tree, "career", false).map(({ item: row, depth }) => [
      row.id,
      depth,
    ]),
    [
      ["gym", 0],
      ["loose", 0],
      ["cert", 0],
      ["study", 1],
      ["apply", 1],
    ],
  );
  assert.deepEqual(
    itemRows(tree, "career", true).map(({ item: row, depth }) => [
      row.id,
      depth,
    ]),
    [
      ["gym", 0],
      ["loose", 0],
      ["old", 0],
      ["ghost", 1],
      ["cert", 0],
      ["stale", 1],
      ["study", 1],
      ["apply", 1],
    ],
  );
  assert.deepEqual(
    itemRows(tree, "home", false).map(({ item: row }) => row.id),
    ["foreign"],
  );
});

test("item rows terminate on a cycle", () => {
  const cyclic = [
    item({ id: "root", name: "Root" }),
    item({ id: "a", name: "A", parent_item_id: "b" }),
    item({ id: "b", name: "B", parent_item_id: "a" }),
  ];
  assert.deepEqual(
    itemRows(cyclic, "career", false).map(({ item: row }) => row.id),
    ["root"],
  );
  assert.deepEqual([...itemDescendants(cyclic, "a")], ["b"]);
});

test("descendants and breadcrumbs walk the item branch", () => {
  assert.deepEqual([...itemDescendants(tree, "cert")].sort(), [
    "apply",
    "stale",
    "study",
  ]);
  assert.deepEqual(itemDescendants(tree, "apply").size, 0);
  assert.deepEqual(itemBreadcrumbs(tree, "apply"), [
    { id: "cert", name: "Certification" },
    { id: "apply", name: "Apply" },
  ]);
  assert.deepEqual(itemBreadcrumbs(tree, "missing"), []);
});

test("task counts cover the branch and skip archived work", () => {
  assert.deepEqual(itemTaskCounts(tree, "cert"), { done: 1, total: 2 });
  assert.deepEqual(itemTaskCounts(tree, "old"), { done: 0, total: 0 });
  assert.deepEqual(itemTaskCounts(tree, "apply"), { done: 0, total: 1 });
  assert.deepEqual(itemTaskCounts(tree, "study"), { done: 1, total: 1 });
  assert.deepEqual(itemTaskCounts(tree, "missing"), { done: 0, total: 0 });
});

test("search matches active containers and items, at most eight", () => {
  const activeItems = [
    ...tree,
    ...Array.from({ length: 10 }, (_, index) =>
      item({ id: `n${index}`, name: `Node ${index}` }),
    ),
  ];
  assert.deepEqual(
    searchNodes(containers, activeItems, "alpha").map(
      ({ type, node }) => `${type}:${node.id}`,
    ),
    ["endeavour:alpha"],
  );
  assert.deepEqual(
    searchNodes(containers, activeItems, "STUDY").map(
      ({ type, node }) => `${type}:${node.id}`,
    ),
    ["item:study"],
  );
  assert.deepEqual(searchNodes(containers, activeItems, "old"), []);
  assert.deepEqual(searchNodes(containers, activeItems, "  "), []);
  assert.deepEqual(
    searchNodes(containers, activeItems, "career").map(
      ({ type, node }) => `${type}:${node.id}`,
    ),
    [],
  );
  assert.deepEqual(
    searchNodes(containers, activeItems, "node").map(({ node }) => node.name),
    [
      "Node 0",
      "Node 1",
      "Node 2",
      "Node 3",
      "Node 4",
      "Node 5",
      "Node 6",
      "Node 7",
    ],
  );
  const matches = searchNodes(
    [container({ id: "career", name: "Career" })],
    [item({ id: "plan", name: "Career plan" })],
    "career",
  );
  assert.deepEqual(
    matches.map(({ type, node }) => `${type}:${node.id}`),
    ["endeavour:career", "item:plan"],
  );
});

test("canMoveItem validates the parent matrix and refuses cycles", () => {
  const moveTree = [
    item({ id: "goal", name: "Goal", kind: "goal" }),
    item({ id: "project", name: "Project", kind: "project" }),
    item({
      id: "milestone",
      name: "Milestone",
      kind: "milestone",
      parent_item_id: "goal",
    }),
    item({ id: "task", name: "Task", parent_item_id: "goal" }),
    item({
      id: "commitment",
      name: "Commitment",
      kind: "commitment",
      parent_item_id: "goal",
    }),
    item({
      id: "other",
      name: "Other",
      kind: "task",
      endeavour_id: "home",
    }),
    item({ id: "x", name: "X", kind: "milestone" }),
    item({
      id: "y",
      name: "Y",
      kind: "goal",
      parent_item_id: "x",
    }),
  ];
  assert.equal(canMoveItem(moveTree, "goal", null), true);
  assert.equal(canMoveItem(moveTree, "project", null), true);
  assert.equal(canMoveItem(moveTree, "task", null), true);
  assert.equal(canMoveItem(moveTree, "commitment", null), true);
  assert.equal(canMoveItem(moveTree, "milestone", null), false);
  assert.equal(canMoveItem(moveTree, "milestone", "project"), true);
  assert.equal(canMoveItem(moveTree, "task", "milestone"), true);
  assert.equal(canMoveItem(moveTree, "commitment", "milestone"), true);
  assert.equal(canMoveItem(moveTree, "task", "project"), true);
  assert.equal(canMoveItem(moveTree, "goal", "project"), false);
  assert.equal(canMoveItem(moveTree, "project", "goal"), false);
  assert.equal(canMoveItem(moveTree, "milestone", "task"), false);
  assert.equal(canMoveItem(moveTree, "task", "commitment"), false);
  assert.equal(canMoveItem(moveTree, "task", "other"), false);
  assert.equal(canMoveItem(moveTree, "goal", "goal"), false);
  assert.equal(canMoveItem(moveTree, "task", "missing"), false);
  assert.equal(canMoveItem(moveTree, "missing", "goal"), false);
  assert.equal(canMoveItem(moveTree, "x", "y"), false);
});
