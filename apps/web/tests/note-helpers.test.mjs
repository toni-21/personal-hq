import assert from "node:assert/strict";
import test from "node:test";
import {
  attachKey,
  attachOptions,
  attachSelection,
  itemPath,
  matchesNote,
  noteEditPayload,
  noteParentLabel,
  notesForEndeavour,
  notesForItem,
} from "../app/note-helpers.mjs";

/**
 * @typedef {Object} TestLink
 * @property {"endeavour"|"item"} kind
 * @property {string} id
 * @property {string} name
 * @property {boolean} missing
 */

/**
 * @param {"endeavour"|"item"} kind
 * @param {string} id
 * @param {string} [name]
 * @param {boolean} [missing]
 * @returns {TestLink}
 */
function link(kind, id, name, missing) {
  return { kind, id, name: name ?? id, missing: missing ?? false };
}

/**
 * @param {Partial<{id:string,path:string,title:string,excerpt:string,modified:string,tags:string[],endeavour:TestLink|null,item:TestLink|null}>} [changes]
 */
function note(changes) {
  return {
    id: "note",
    path: "Areas/work.md",
    title: "Weekly review",
    excerpt: "",
    modified: "2026-12-01T09:00:00Z",
    tags: [],
    endeavour: null,
    item: null,
    ...changes,
  };
}

/**
 * @param {Partial<{id:string,name:string,endeavour_id:string,parent_item_id:string|null,archived:boolean,sort_order:number}>} changes
 */
function item(changes) {
  return {
    id: "",
    name: "",
    endeavour_id: "e1",
    parent_item_id: null,
    archived: false,
    sort_order: 0,
    ...changes,
  };
}

/**
 * @param {Partial<{id:string,name:string}>} changes
 */
function container(changes) {
  return { id: "", name: "", ...changes };
}

test("item and endeavour notes group once each", () => {
  const notes = [
    note({ id: "d", endeavour: link("endeavour", "e1", "Career"), item: null }),
    note({
      id: "i",
      endeavour: link("endeavour", "e1", "Career"),
      item: link("item", "i1", "Growth"),
    }),
    note({
      id: "n",
      endeavour: link("endeavour", "e1", "Career"),
      item: link("item", "i2", "Certification"),
    }),
  ];
  const items = [
    item({ id: "i1", name: "Growth" }),
    // A nested child proves grouping walks past top-level items and that
    // notesForItem matches the exact link rather than the branch.
    item({ id: "i2", name: "Certification", parent_item_id: "i1" }),
  ];
  assert.deepEqual(
    notesForItem(notes, "i1").map((entry) => entry.id),
    ["i"],
  );
  assert.deepEqual(
    notesForItem(notes, "i2").map((entry) => entry.id),
    ["n"],
  );
  assert.deepEqual(notesForItem(notes, "missing"), []);
  const result = notesForEndeavour(notes, "e1", items, false);
  assert.deepEqual(
    result.direct.map((entry) => entry.id),
    ["d"],
  );
  assert.deepEqual(
    result.groups.map((group) => [
      group.item.id,
      group.notes.map((entry) => entry.id),
    ]),
    [
      ["i1", ["i"]],
      ["i2", ["n"]],
    ],
  );
});

test("archived items follow the toggle and nesting still groups", () => {
  // i2 is a child of an archived parent; false hides it, true shows it.
  const items = [
    item({ id: "p1", name: "Archive box", archived: true }),
    item({ id: "i2", name: "Nested", parent_item_id: "p1" }),
  ];
  const notes = [
    note({
      id: "x",
      endeavour: link("endeavour", "e1", "Career"),
      item: link("item", "i2", "Nested"),
    }),
  ];
  const hidden = notesForEndeavour(notes, "e1", items, false);
  // The note follows its item: the archived subtree and the note on it
  // drop out together, and reappear with the toggle.
  assert.deepEqual(hidden.groups, []);
  assert.deepEqual(hidden.direct, []);
  const shown = notesForEndeavour(notes, "e1", items, true);
  assert.deepEqual(shown.direct, []);
  assert.deepEqual(
    shown.groups.map((group) => [
      group.item.id,
      group.notes.map((entry) => entry.id),
    ]),
    [["i2", ["x"]]],
  );
});

test("attach options include no parent, endeavour-only and nested item paths", () => {
  const options = attachOptions(
    [container({ id: "e1", name: "Career" })],
    [
      item({ id: "i1", name: "Growth" }),
      item({ id: "i2", name: "Certification", parent_item_id: "i1" }),
    ],
  );
  assert.deepEqual(
    options.map((option) => option.label),
    [
      "No parent",
      "Career — Endeavour only",
      "Career › Growth",
      "Career › Growth › Certification",
    ],
  );
  assert.deepEqual(options, [
    { label: "No parent", endeavourId: null, itemId: null },
    { label: "Career — Endeavour only", endeavourId: "e1", itemId: null },
    { label: "Career › Growth", endeavourId: "e1", itemId: "i1" },
    {
      label: "Career › Growth › Certification",
      endeavourId: "e1",
      itemId: "i2",
    },
  ]);
});

test("attach options keep container order and skip stray items", () => {
  const options = attachOptions(
    [
      container({ id: "e1", name: "Career" }),
      container({ id: "e2", name: "Home" }),
    ],
    [
      item({ id: "i1", name: "Review", endeavour_id: "e2" }),
      item({ id: "i2", name: "Plan", endeavour_id: "e1" }),
      // No matching container, so it has no option.
      item({ id: "i3", name: "Stray", endeavour_id: "e9" }),
    ],
  );
  assert.deepEqual(
    options.map((option) => option.label),
    [
      "No parent",
      "Career — Endeavour only",
      "Career › Plan",
      "Home — Endeavour only",
      "Home › Review",
    ],
  );
});

test("matchesNote searches title, excerpt, path and tags", () => {
  const base = note();
  assert.equal(matchesNote(note({ title: "Groceries" }), "grocer"), true);
  assert.equal(matchesNote(note({ excerpt: "Buy milk" }), "MILK"), true);
  assert.equal(
    matchesNote(note({ path: "Areas/Work.md" }), "areas/work"),
    true,
  );
  assert.equal(matchesNote(note({ tags: ["planning"] }), "PLANNING"), true);
  assert.equal(matchesNote(base, "weekly review"), true);
  assert.equal(matchesNote(base, "nothing"), false);
  assert.equal(matchesNote(base, ""), true);
  assert.equal(matchesNote(base, "   "), true);
});

test("noteParentLabel covers linked, direct and unlinked notes", () => {
  assert.equal(
    noteParentLabel(
      note({
        endeavour: link("endeavour", "e1", "Career"),
        item: link("item", "i1", "Growth"),
      }),
    ),
    "Career › Growth",
  );
  assert.equal(
    noteParentLabel(note({ item: link("item", "i1", "Growth") })),
    "Growth",
  );
  assert.equal(
    noteParentLabel(note({ endeavour: link("endeavour", "e1", "Career") })),
    "Career — Endeavour only",
  );
  assert.equal(noteParentLabel(note()), "No parent");
  // Broken links degrade to the best label the note still carries.
  assert.equal(
    noteParentLabel(
      note({
        endeavour: link("endeavour", "e1", "Career"),
        item: link("item", "gone", "", true),
      }),
    ),
    "Career — Endeavour only",
  );
  assert.equal(
    noteParentLabel(note({ item: link("item", "gone", "", true) })),
    "No parent",
  );
});

test("a missing item link is grouped as a direct Endeavour note", () => {
  const notes = [
    note({
      id: "ghost",
      endeavour: link("endeavour", "e1", "Career"),
      item: link("item", "gone", "", true),
    }),
    note({ id: "plain", endeavour: link("endeavour", "e1", "Career") }),
    note({ id: "elsewhere", endeavour: link("endeavour", "e2", "Home") }),
  ];
  const result = notesForEndeavour(notes, "e1", [], false);
  assert.deepEqual(
    result.direct.map((entry) => entry.id),
    ["ghost", "plain"],
  );
  assert.deepEqual(result.groups, []);
});

test("groups sort by item path regardless of note order", () => {
  const items = [
    item({ id: "z", name: "Zeta" }),
    item({ id: "a", name: "Alpha" }),
    item({ id: "n", name: "Nimbus", parent_item_id: "z" }),
  ];
  const notes = [
    note({ id: "nz", item: link("item", "z", "Zeta") }),
    note({ id: "nn", item: link("item", "n", "Nimbus") }),
    note({ id: "na", item: link("item", "a", "Alpha") }),
  ];
  const result = notesForEndeavour(notes, "e1", items, false);
  assert.deepEqual(
    result.groups.map((group) => group.item.id),
    ["a", "z", "n"],
  );
  assert.deepEqual(result.direct, []);
});

test("itemPath builds breadcrumbs and tolerates orphans, cycles and misses", () => {
  const items = [
    item({ id: "root", name: "Root" }),
    item({ id: "mid", name: "Mid", parent_item_id: "root" }),
    item({ id: "leaf", name: "Leaf", parent_item_id: "mid" }),
    item({ id: "orphan", name: "Orphan", parent_item_id: "missing-parent" }),
    item({ id: "c1", name: "Cycle one", parent_item_id: "c2" }),
    item({ id: "c2", name: "Cycle two", parent_item_id: "c1" }),
  ];
  assert.equal(itemPath(items, "leaf"), "Root › Mid › Leaf");
  assert.equal(itemPath(items, "root"), "Root");
  assert.equal(itemPath(items, "orphan"), "Orphan");
  assert.equal(itemPath(items, "nope"), "");
  // Cycles are corrupt data; the walk must terminate and stay graceful.
  const cyclic = itemPath(items, "c1");
  assert.ok(cyclic.includes("Cycle one"));
  assert.ok(cyclic.includes("Cycle two"));
});

test("note edits only send links when the owner touched the attach control", () => {
  const detail = { ...note(), body: "Old body", etag: "v1" };
  const draft = { title: detail.title, body: "New body", tags: detail.tags };
  assert.deepEqual(
    noteEditPayload(detail, draft, { endeavourId: "e1", itemId: "i1" }, false),
    { expected_etag: "v1", body: "New body" },
  );
  assert.deepEqual(
    noteEditPayload(
      detail,
      { ...draft, body: detail.body },
      { endeavourId: "e2", itemId: "i2" },
      true,
    ),
    { expected_etag: "v1", endeavour_id: "e2", item_id: "i2" },
  );
  assert.deepEqual(
    noteEditPayload(
      detail,
      { ...draft, body: detail.body },
      { endeavourId: null, itemId: null },
      true,
    ),
    { expected_etag: "v1", endeavour_id: null, item_id: null },
  );
});

test("attach selection follows the preset until it is touched", () => {
  const options = attachOptions(
    [container({ id: "e1", name: "Career" })],
    [item({ id: "i1", name: "Growth" })],
  );
  const preset = attachKey({ endeavourId: "e1", itemId: "i1" });
  const none = attachKey({ endeavourId: null, itemId: null });
  // Options arriving after the composer opens must not strand the preset.
  assert.equal(
    attachKey(attachSelection(options, none, preset, false)),
    preset,
  );
  assert.equal(attachKey(attachSelection(options, none, preset, true)), none);
});
