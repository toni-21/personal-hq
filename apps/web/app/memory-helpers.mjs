/**
 * @typedef {Object} Memory
 * @property {string} id
 * @property {string} content
 * @property {"user"|"context"} type
 * @property {string|null} path
 * @property {Record<string, unknown>} meta
 * @property {number|string|null} [created_at]
 * @property {number|string|null} [updated_at]
 */

/**
 * @param {"user"|"context"|string} type
 * @returns {string}
 */
export function memoryTypeLabel(type) {
  if (type === "user") return "Profile";
  if (type === "context") return "Context";
  return "Memory";
}

/**
 * @param {Memory} memory
 * @returns {string}
 */
export function memoryPath(memory) {
  return memory.path?.trim() || "No path";
}

/**
 * @param {Memory[]} memories
 * @param {string} query
 * @returns {Memory[]}
 */
export function filterMemories(memories, query) {
  const term = query.trim().toLowerCase();
  if (!term) return memories;
  return memories.filter((memory) =>
    [
      memory.content,
      memory.path ?? "",
      memory.type,
      memoryTypeLabel(memory.type),
    ]
      .join(" ")
      .toLowerCase()
      .includes(term),
  );
}
