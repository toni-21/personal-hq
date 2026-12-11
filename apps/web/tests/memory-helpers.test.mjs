import assert from "node:assert/strict";
import test from "node:test";
import {
  filterMemories,
  memoryPath,
  memoryTypeLabel,
} from "../app/memory-helpers.mjs";

/** @type {Array<{id:string,content:string,type:"user"|"context",path:string|null,meta:Record<string,unknown>}>} */
const memories = [
  {
    id: "1",
    content: "Likes tea",
    type: "user",
    path: "profile/preferences",
    meta: {},
  },
  {
    id: "2",
    content: "Project uses Postgres",
    type: "context",
    path: null,
    meta: {},
  },
];

test("a blank query returns every memory", () => {
  assert.deepEqual(filterMemories(memories, "  "), memories);
});

test("search matches content, path, type and label", () => {
  assert.deepEqual(
    filterMemories(memories, "tea").map((memory) => memory.id),
    ["1"],
  );
  assert.deepEqual(
    filterMemories(memories, "preferences").map((memory) => memory.id),
    ["1"],
  );
  assert.deepEqual(
    filterMemories(memories, "context").map((memory) => memory.id),
    ["2"],
  );
  assert.deepEqual(
    filterMemories(memories, "profile").map((memory) => memory.id),
    ["1"],
  );
});

test("no match returns an empty list", () => {
  assert.deepEqual(filterMemories(memories, "nothing"), []);
});

test("labels and paths are presentable", () => {
  assert.equal(memoryTypeLabel("user"), "Profile");
  assert.equal(memoryTypeLabel("context"), "Context");
  assert.equal(memoryPath(memories[0]), "profile/preferences");
  assert.equal(memoryPath(memories[1]), "No path");
});
