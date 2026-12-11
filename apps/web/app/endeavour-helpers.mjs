export const KINDS = ["goal", "project", "milestone", "task", "commitment"];

/** @type {Record<string,string>} */
const kindLabels = {
  goal: "Goal",
  project: "Project",
  milestone: "Milestone",
  task: "Task",
  commitment: "Commitment",
};

/** @type {Record<string,string>} */
const statusLabels = {
  active: "Active",
  paused: "Paused",
  done: "Done",
};

/** @type {Record<string,string[]>} */
const childKinds = {
  goal: ["milestone", "task", "commitment"],
  project: ["milestone", "task", "commitment"],
  milestone: ["task", "commitment"],
  task: [],
  commitment: [],
};

const standaloneKinds = ["goal", "project", "task", "commitment"];

/** @param {string} kind */
export function kindLabel(kind) {
  return kindLabels[kind] ?? kind;
}

/** @param {string} status */
export function statusLabel(status) {
  return statusLabels[status] ?? status;
}

/** @param {string} value */
export function isHexColour(value) {
  return /^#[0-9a-fA-F]{6}$/.test(value);
}

/**
 * The kinds that may sit directly inside an item kind. A container is
 * represented by a null parent kind.
 * @param {string|null|undefined} parentKind
 * @returns {string[]}
 */
export function allowedChildKinds(parentKind) {
  if (parentKind === null || parentKind === undefined)
    return [...standaloneKinds];
  return [...(childKinds[parentKind] ?? [])];
}

/**
 * Whether an item kind may be placed under another item kind.
 * @param {string} kind
 * @param {string|null|undefined} parentKind
 */
export function canParentItem(kind, parentKind) {
  return allowedChildKinds(parentKind).includes(kind);
}

/**
 * Keep the owner's chosen order, falling back to a case-insensitive name.
 * @template {{sort_order:number,name:string}} T
 * @param {T[]} endeavours
 * @returns {T[]}
 */
export function orderEndeavours(endeavours) {
  return [...endeavours].sort(
    (a, b) => a.sort_order - b.sort_order || a.name.localeCompare(b.name),
  );
}

/**
 * Trim the editable fields so the API receives clean values.
 * @param {{name:string,why?:string,description?:string,colour?:string,icon?:string,review_cadence?:string,next_review_on?:string|null}} fields
 */
export function endeavourPayload(fields) {
  return {
    name: fields.name.trim(),
    why: (fields.why ?? "").trim(),
    description: (fields.description ?? "").trim(),
    colour: fields.colour ?? "#5ab9fc",
    icon: (fields.icon ?? "Layers").trim() || "Layers",
    review_cadence: fields.review_cadence ?? "none",
    next_review_on: fields.next_review_on ?? null,
  };
}

/** @param {{sort_order:number,name:string}} a @param {{sort_order:number,name:string}} b */
function ordered(a, b) {
  return (
    a.sort_order - b.sort_order ||
    a.name.toLowerCase().localeCompare(b.name.toLowerCase())
  );
}

/**
 * Group nodes by parent so siblings can be ordered consistently.
 * @template {{id:string,name:string,sort_order:number,parent_item_id?:string|null}} T
 * @param {T[]} items
 */
function childMap(items) {
  /** @type {Map<string|null, T[]>} */
  const children = new Map();
  for (const item of items) {
    const parentId = item.parent_item_id ?? null;
    const list = children.get(parentId);
    if (list) list.push(item);
    else children.set(parentId, [item]);
  }
  for (const list of children.values()) list.sort(ordered);
  return children;
}

/**
 * Endeavour containers, General pinned first, hiding archived areas unless
 * asked. General is always visible because it is the fallback home.
 * @template {{name:string,sort_order:number,archived?:boolean,is_general?:boolean}} T
 * @param {T[]} containers
 * @param {boolean} showArchived
 * @returns {T[]}
 */
export function containerRows(containers, showArchived) {
  return containers
    .filter((item) => item.is_general || showArchived || !item.archived)
    .sort(
      (a, b) =>
        Number(Boolean(b.is_general)) - Number(Boolean(a.is_general)) ||
        ordered(a, b),
    );
}

/**
 * One Endeavour's items, flattened depth-first with sibling order.
 * Orphans become roots and a visited set terminates cycles.
 * @template {{id:string,endeavour_id:string,name:string,sort_order:number,parent_item_id?:string|null,archived?:boolean}} T
 * @param {T[]} items
 * @param {string} endeavourId
 * @param {boolean} showArchived
 * @returns {Array<{item:T,depth:number}>}
 */
export function itemRows(items, endeavourId, showArchived) {
  const scoped = items.filter((item) => item.endeavour_id === endeavourId);
  const byId = new Map(scoped.map((item) => [item.id, item]));
  const children = childMap(scoped);
  const roots = scoped
    .filter((item) => {
      const parentId = item.parent_item_id ?? null;
      return parentId === null || !byId.has(parentId);
    })
    .sort(ordered);
  /** @type {Array<{item:T,depth:number}>} */
  const rows = [];
  const visited = new Set();
  /** @param {T} item @param {number} depth */
  function walk(item, depth) {
    if (visited.has(item.id) || (item.archived && !showArchived)) return;
    visited.add(item.id);
    rows.push({ item, depth });
    for (const child of children.get(item.id) ?? []) walk(child, depth + 1);
  }
  for (const root of roots) walk(root, 0);
  return rows;
}

/**
 * Every item below the given item, excluding the item itself.
 * @template {{id:string,name:string,sort_order:number,parent_item_id?:string|null}} T
 * @param {T[]} items
 * @param {string} id
 * @returns {Set<string>}
 */
export function itemDescendants(items, id) {
  const children = childMap(items);
  const descendants = new Set();
  const stack = [...(children.get(id) ?? [])];
  while (stack.length) {
    const item = stack.pop();
    if (!item || item.id === id || descendants.has(item.id)) continue;
    descendants.add(item.id);
    stack.push(...(children.get(item.id) ?? []));
  }
  return descendants;
}

/**
 * The path from the root item to the node, root first.
 * @template {{id:string,name:string,parent_item_id?:string|null}} T
 * @param {T[]} items
 * @param {string} id
 * @returns {Array<{id:string,name:string}>}
 */
export function itemBreadcrumbs(items, id) {
  const byId = new Map(items.map((item) => [item.id, item]));
  /** @type {Array<{id:string,name:string}>} */
  const path = [];
  const visited = new Set();
  let current = byId.get(id);
  while (current && !visited.has(current.id)) {
    visited.add(current.id);
    path.unshift({ id: current.id, name: current.name });
    const parentId = current.parent_item_id ?? null;
    current = parentId === null ? undefined : byId.get(parentId);
  }
  return path;
}

/**
 * Task progress over the item's branch, skipping archived branches.
 * @template {{id:string,name:string,sort_order:number,parent_item_id?:string|null,kind:string,status:string,archived?:boolean}} T
 * @param {T[]} items
 * @param {string} id
 * @returns {{done:number,total:number}}
 */
export function itemTaskCounts(items, id) {
  const byId = new Map(items.map((item) => [item.id, item]));
  const children = childMap(items);
  const start = byId.get(id);
  if (!start || start.archived) return { done: 0, total: 0 };
  let done = 0;
  let total = 0;
  const stack = [start];
  const visited = new Set();
  while (stack.length) {
    const item = stack.pop();
    if (!item || visited.has(item.id) || item.archived) continue;
    visited.add(item.id);
    if (item.kind === "task") {
      total += 1;
      if (item.status === "done") done += 1;
    }
    stack.push(...(children.get(item.id) ?? []));
  }
  return { done, total };
}

/**
 * Match active container and item names, up to eight, ordered by name.
 * @template {{name:string,archived?:boolean}} C
 * @template {{name:string,archived?:boolean}} I
 * @param {C[]} containers
 * @param {I[]} items
 * @param {string} query
 * @returns {Array<{type:"endeavour",node:C}|{type:"item",node:I}>}
 */
export function searchNodes(containers, items, query) {
  const needle = query.trim().toLowerCase();
  if (!needle) return [];
  const matches = [
    ...containers
      .filter((item) => !item.archived)
      .map((node) => ({ type: /** @type {const} */ ("endeavour"), node })),
    ...items
      .filter((item) => !item.archived)
      .map((node) => ({ type: /** @type {const} */ ("item"), node })),
  ];
  return matches
    .filter(({ node }) => node.name.toLowerCase().includes(needle))
    .sort((a, b) =>
      a.node.name.toLowerCase().localeCompare(b.node.name.toLowerCase()),
    )
    .slice(0, 8);
}

/**
 * Whether an item may be re-parented without breaking the hierarchy or
 * creating a cycle.
 * @template {{id:string,endeavour_id:string,kind:string,name:string,sort_order:number,parent_item_id?:string|null}} T
 * @param {T[]} items
 * @param {string} id
 * @param {string|null|undefined} parentItemId
 */
export function canMoveItem(items, id, parentItemId) {
  const byId = new Map(items.map((item) => [item.id, item]));
  const item = byId.get(id);
  if (!item) return false;
  const parentId = parentItemId ?? null;
  if (parentId === null) return standaloneKinds.includes(item.kind);
  if (parentId === id) return false;
  const parent = byId.get(parentId);
  if (!parent) return false;
  if (item.endeavour_id !== parent.endeavour_id) return false;
  if (!canParentItem(item.kind, parent.kind)) return false;
  return !itemDescendants(items, id).has(parentId);
}
