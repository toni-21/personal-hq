/**
 * Pure helpers for grouping notes onto Endeavours and items and for
 * labelling attachments. No React, DOM or network usage: Node tests can
 * import this module directly. The shapes mirror the /api/notes responses
 * declared in note-types.ts.
 */

/** Between breadcrumb segments, e.g. "Career › Growth". */
const PATH_SEPARATOR = " › ";

/** Marks a note attached to an Endeavour rather than to one of its items. */
const ENDEAVOUR_ONLY_SUFFIX = " — Endeavour only";

/** Label for a note with no usable parent at all. */
const NO_PARENT_LABEL = "No parent";

/**
 * @typedef {Object} NoteLinkLike
 * @property {string} kind
 * @property {string} id
 * @property {string} name
 * @property {boolean} missing
 */

/**
 * @typedef {Object} NoteLike
 * @property {string} id
 * @property {string} path
 * @property {string} title
 * @property {string} excerpt
 * @property {string} modified
 * @property {string[]} tags
 * @property {NoteLinkLike|null} endeavour
 * @property {NoteLinkLike|null} item
 */

/**
 * @typedef {Object} ItemLike
 * @property {string} id
 * @property {string} name
 * @property {string} endeavour_id
 * @property {string|null} parent_item_id
 * @property {boolean} [archived]
 * @property {number} [sort_order]
 */

/**
 * @typedef {Object} ContainerLike
 * @property {string} id
 * @property {string} name
 */

/**
 * Whether a note matches a search term across title, excerpt, path and
 * tags. A blank term matches every note.
 * @param {NoteLike} note
 * @param {string} term
 * @returns {boolean}
 */
export function matchesNote(note, term) {
  const needle = term.trim().toLowerCase();
  if (!needle) return true;
  return [note.title, note.excerpt, note.path, ...note.tags]
    .join(" ")
    .toLowerCase()
    .includes(needle);
}

/**
 * @param {NoteLinkLike|null} link
 * @returns {NoteLinkLike|null}
 */
function usableLink(link) {
  return link && !link.missing && link.name ? link : null;
}

/**
 * The parent label for a note, in the same vocabulary as attachOptions:
 * "Career › Growth" when linked to an item, "Career — Endeavour only"
 * for a direct Endeavour note and "No parent" when nothing usable
 * remains. Broken links fall back to whatever the note still carries.
 * @param {NoteLike} note
 * @returns {string}
 */
export function noteParentLabel(note) {
  const item = usableLink(note.item);
  const endeavour = usableLink(note.endeavour);
  if (item && endeavour)
    return `${endeavour.name}${PATH_SEPARATOR}${item.name}`;
  if (item) return item.name;
  if (endeavour) return `${endeavour.name}${ENDEAVOUR_ONLY_SUFFIX}`;
  return NO_PARENT_LABEL;
}

/**
 * Notes attached to one item, matched on the item link id. Links marked
 * missing still match their recorded id so broken attachments remain
 * findable.
 * @param {NoteLike[]} notes
 * @param {string} itemId
 * @returns {NoteLike[]}
 */
export function notesForItem(notes, itemId) {
  return notes.filter((note) => note.item?.id === itemId);
}

/**
 * The breadcrumb for an item, root first and joined with " › ". Unknown
 * ids give an empty string; a missing parent ends the walk and a cycle
 * stops at the repeated node.
 * @param {ItemLike[]} items
 * @param {string} itemId
 * @returns {string}
 */
export function itemPath(items, itemId) {
  const byId = new Map(items.map((entry) => [entry.id, entry]));
  /** @type {string[]} */
  const segments = [];
  const visited = new Set();
  let current = byId.get(itemId);
  while (current && !visited.has(current.id)) {
    visited.add(current.id);
    segments.unshift(current.name);
    const parentId = current.parent_item_id ?? null;
    current = parentId === null ? undefined : byId.get(parentId);
  }
  return segments.join(PATH_SEPARATOR);
}

/**
 * Keep the owner's chosen order, falling back to a case-insensitive name.
 * @param {ItemLike} a
 * @param {ItemLike} b
 */
function siblingOrder(a, b) {
  return (
    (a.sort_order ?? 0) - (b.sort_order ?? 0) ||
    a.name.toLowerCase().localeCompare(b.name.toLowerCase())
  );
}

/**
 * Children grouped by parent, each list in sibling order.
 * @param {ItemLike[]} items
 * @returns {Map<string, ItemLike[]>}
 */
function childIndex(items) {
  /** @type {Map<string, ItemLike[]>} */
  const children = new Map();
  for (const entry of items) {
    const parentId = entry.parent_item_id ?? null;
    if (parentId === null) continue;
    const list = children.get(parentId);
    if (list) list.push(entry);
    else children.set(parentId, [entry]);
  }
  for (const list of children.values()) list.sort(siblingOrder);
  return children;
}

/**
 * Depth-first order for one container's items: roots first, siblings in
 * owner order, children beneath their parent. Orphans (a parent outside
 * the set) become roots and a visited set terminates cycles. shouldPrune
 * drops an item together with its whole branch.
 * @param {ItemLike[]} items
 * @param {(item: ItemLike) => boolean} shouldPrune
 * @returns {ItemLike[]}
 */
function walkTree(items, shouldPrune) {
  const known = new Set(items.map((entry) => entry.id));
  const children = childIndex(items);
  const roots = items
    .filter((entry) => {
      const parentId = entry.parent_item_id ?? null;
      return parentId === null || !known.has(parentId);
    })
    .sort(siblingOrder);
  /** @type {ItemLike[]} */
  const rows = [];
  const visited = new Set();
  /** @param {ItemLike} entry */
  function walk(entry) {
    if (visited.has(entry.id)) return;
    visited.add(entry.id);
    if (shouldPrune(entry)) return;
    rows.push(entry);
    for (const child of children.get(entry.id) ?? []) walk(child);
  }
  for (const root of roots) walk(root);
  return rows;
}

/**
 * Split an Endeavour's notes into those attached directly to the Endeavour
 * and those attached to its items. Grouping follows the effective item
 * link across the whole descendant tree, so notes on nested items group
 * correctly. A note whose item resolves inside this Endeavour belongs to
 * that item alone: it groups while the item is visible and disappears
 * with its branch when showArchived is false prunes it. Only notes with
 * no usable item link — none, missing, or pointing outside this Endeavour
 * — fall back to direct when the Endeavour matches, so visible notes are
 * never duplicated between the two buckets. Groups sort by item path.
 * @param {NoteLike[]} notes
 * @param {string} endeavourId
 * @param {ItemLike[]} items
 * @param {boolean} showArchived
 * @returns {{direct: NoteLike[], groups: Array<{item: ItemLike, notes: NoteLike[]}>}}
 */
export function notesForEndeavour(notes, endeavourId, items, showArchived) {
  const scoped = items.filter((entry) => entry.endeavour_id === endeavourId);
  /** @type {Map<string, ItemLike>} */
  const scopedById = new Map(scoped.map((entry) => [entry.id, entry]));
  const visibleIds = new Set(
    walkTree(scoped, (entry) => !showArchived && Boolean(entry.archived)).map(
      (entry) => entry.id,
    ),
  );
  /** @type {Map<string, {item: ItemLike, notes: NoteLike[]}>} */
  const groupsById = new Map();
  /** @type {NoteLike[]} */
  const direct = [];
  for (const note of notes) {
    const link = note.item;
    const linked = link && !link.missing ? scopedById.get(link.id) : undefined;
    if (linked) {
      if (visibleIds.has(linked.id)) {
        let entry = groupsById.get(linked.id);
        if (!entry) {
          entry = { item: linked, notes: [] };
          groupsById.set(linked.id, entry);
        }
        entry.notes.push(note);
      }
      // Pruned by the archive toggle: the note goes with its branch.
      continue;
    }
    if (note.endeavour?.id === endeavourId) direct.push(note);
  }
  const groups = [...groupsById.values()]
    .map((entry) => ({ entry, key: itemPath(items, entry.item.id) }))
    .sort(
      (a, b) =>
        a.key.localeCompare(b.key) ||
        a.entry.item.id.localeCompare(b.entry.item.id),
    )
    .map(({ entry }) => entry);
  return { direct, groups };
}

/**
 * Every attach target for a composer or editor select: "No parent", one
 * "<name> — Endeavour only" option per container and one option per item
 * labelled with its full path under the container. Containers keep the
 * order given and items follow the tree within each container; items
 * whose Endeavour is not among the containers get no option. Archive
 * filtering belongs to the caller, which chooses the items to pass.
 * @param {ContainerLike[]} containers
 * @param {ItemLike[]} items
 * @returns {Array<{label: string, endeavourId: string|null, itemId: string|null}>}
 */
export function attachOptions(containers, items) {
  /** @type {Array<{label: string, endeavourId: string|null, itemId: string|null}>} */
  const options = [{ label: NO_PARENT_LABEL, endeavourId: null, itemId: null }];
  for (const container of containers) {
    options.push({
      label: `${container.name}${ENDEAVOUR_ONLY_SUFFIX}`,
      endeavourId: container.id,
      itemId: null,
    });
    const scoped = items.filter((entry) => entry.endeavour_id === container.id);
    for (const entry of walkTree(scoped, () => false)) {
      options.push({
        label: `${container.name}${PATH_SEPARATOR}${itemPath(items, entry.id)}`,
        endeavourId: container.id,
        itemId: entry.id,
      });
    }
  }
  return options;
}

/**
 * Stable key for an attach option or preset, matched on ids rather than
 * on the visible label.
 * @param {{endeavourId: string|null, itemId: string|null}} option
 * @returns {string}
 */
export function attachKey(option) {
  return `${option.endeavourId ?? ""}|${option.itemId ?? ""}`;
}

/**
 * The attach option to use. Until the owner touches the control the
 * desired key wins, so options arriving after a dialog opens cannot
 * silently fall back to "No parent". Touching the control switches the
 * choice to the selected key.
 * @param {Array<{label: string, endeavourId: string|null, itemId: string|null}>} options
 * @param {string} selectedKey
 * @param {string} desiredKey
 * @param {boolean} touched
 * @returns {{label: string, endeavourId: string|null, itemId: string|null}}
 */
export function attachSelection(options, selectedKey, desiredKey, touched) {
  const wanted = touched ? selectedKey : desiredKey;
  return (
    options.find((option) => attachKey(option) === wanted) ??
    options[0] ?? {
      label: NO_PARENT_LABEL,
      endeavourId: null,
      itemId: null,
    }
  );
}

/**
 * @param {string[]} left
 * @param {string[]} right
 * @returns {boolean}
 */
function sameTags(left, right) {
  return (
    left.length === right.length &&
    left.every((tag, index) => tag === right[index])
  );
}

/**
 * The PATCH body for an edited note: only changed fields, always the
 * expected etag, and link fields only when the owner touched the attach
 * control. An untouched control keeps whatever parent the note already
 * has, even when containers or items load after the editor opens.
 * @param {{title: string, body: string, tags: string[], etag: string}} note
 * @param {{title: string, body: string, tags: string[]}} draft
 * @param {{endeavourId: string|null, itemId: string|null}} target
 * @param {boolean} attachTouched
 * @returns {Record<string, unknown>}
 */
export function noteEditPayload(note, draft, target, attachTouched) {
  /** @type {Record<string, unknown>} */
  const payload = { expected_etag: note.etag };
  const title = draft.title.trim();
  if (title !== note.title) payload.title = title;
  if (draft.body !== note.body) payload.body = draft.body;
  if (!sameTags(draft.tags, note.tags)) payload.tags = draft.tags;
  if (attachTouched) {
    payload.endeavour_id = target.endeavourId;
    payload.item_id = target.itemId;
  }
  return payload;
}
