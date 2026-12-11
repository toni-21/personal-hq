/**
 * Pure selectors for the Atlas overview. All day arithmetic happens in the
 * owner's profile time zone; callers pass the same zone to every function.
 */

/** @param {Date} date @param {string} timezone */
function parts(date, timezone) {
  const values = new Intl.DateTimeFormat("en-GB", {
    timeZone: timezone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(date);
  /** @param {string} type */
  const get = (type) => values.find((part) => part.type === type)?.value ?? "";
  return `${get("year")}-${get("month")}-${get("day")}`;
}

/** @param {string} value @param {string} timezone */
export function dayOf(value, timezone) {
  return parts(new Date(value), timezone);
}

/** @param {string} timezone @param {Date} now */
export function localToday(timezone, now = new Date()) {
  return parts(now, timezone);
}

/** @param {string} day @param {number} days */
export function addDays(day, days) {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/** @param {string} day */
export function startOfWeek(day) {
  const date = new Date(`${day}T00:00:00Z`);
  const offset = (date.getUTCDay() + 6) % 7;
  date.setUTCDate(date.getUTCDate() - offset);
  return date.toISOString().slice(0, 10);
}

/** @param {string} a @param {string} b */
export function daysBetween(a, b) {
  const first = new Date(`${a}T00:00:00Z`).getTime();
  const second = new Date(`${b}T00:00:00Z`).getTime();
  return Math.round((second - first) / 86400000);
}

/** @param {string} day */
export function weekday(day) {
  return new Intl.DateTimeFormat("en-GB", {
    weekday: "short",
    timeZone: "UTC",
  }).format(new Date(`${day}T00:00:00Z`));
}

/** @param {string} day */
export function isoWeek(day) {
  const date = new Date(`${day}T00:00:00Z`);
  const target = new Date(date.getTime());
  const offset = (target.getUTCDay() + 6) % 7;
  target.setUTCDate(target.getUTCDate() - offset + 3);
  const first = new Date(Date.UTC(target.getUTCFullYear(), 0, 4));
  const firstOffset = (first.getUTCDay() + 6) % 7;
  first.setUTCDate(first.getUTCDate() - firstOffset + 3);
  return 1 + Math.round((target.getTime() - first.getTime()) / 604800000);
}

/**
 * Items carry `parent_item_id`; the fallback keeps older fixtures readable.
 * @param {{parent_item_id?:string|null,parent_id?:string|null}} item
 * @returns {string|null}
 */
function parentOf(item) {
  return item.parent_item_id ?? item.parent_id ?? null;
}

/**
 * @typedef {{
 *   id:string, parent_item_id?:string|null, parent_id?:string|null,
 *   name:string, kind:string, status:string, archived:boolean,
 *   due_at?:string|null, completed_at?:string|null, updated_at:string,
 *   times_per_week?:number|null, checkin_dates?:string[],
 *   streak_weeks?:number
 * }} Node
 */

/**
 * Open tasks due on or before today, overdue first.
 * @template {Node} T
 * @param {T[]} items @param {string} timezone @param {string} today
 * @returns {Array<{item:T, day:string, overdue:boolean}>}
 */
export function dueTasks(items, timezone, today) {
  return items
    .filter(
      (item) =>
        !item.archived &&
        item.kind === "task" &&
        item.status !== "done" &&
        item.due_at,
    )
    .map((item) => {
      const day = dayOf(/** @type {string} */ (item.due_at), timezone);
      return { item, day, overdue: day < today };
    })
    .filter((entry) => entry.day <= today)
    .sort(
      (a, b) =>
        Number(b.overdue) - Number(a.overdue) ||
        a.day.localeCompare(b.day) ||
        a.item.name.localeCompare(b.item.name),
    );
}

/**
 * @template {Node} T
 * @param {T[]} items
 * @returns {Array<{item:T, count:number, target:number, met:boolean, progress:number}>}
 */
export function commitments(items) {
  return items
    .filter(
      (item) =>
        !item.archived &&
        item.kind === "commitment" &&
        item.status === "active",
    )
    .map((item) => {
      const count = (item.checkin_dates ?? []).length;
      const target = item.times_per_week ?? 0;
      return {
        item,
        count,
        target,
        met: target > 0 && count >= target,
        progress: target > 0 ? Math.min(count / target, 1) : 0,
      };
    });
}

/**
 * Recently touched items, newest first.
 * @template {Node} T
 * @param {T[]} items @param {number} limit
 * @returns {T[]}
 */
export function recent(items, limit = 3) {
  return items
    .filter((item) => !item.archived)
    .slice()
    .sort(
      (a, b) =>
        new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime(),
    )
    .slice(0, limit);
}

/**
 * Tasks completed per day for the last seven local days.
 * @param {Node[]} items @param {string} timezone @param {string} today
 */
export function momentum(items, timezone, today) {
  const days = [];
  for (let offset = 6; offset >= 0; offset -= 1) {
    const day = addDays(today, -offset);
    const count = items.filter(
      (item) =>
        !item.archived &&
        item.kind === "task" &&
        item.completed_at &&
        dayOf(item.completed_at, timezone) === day,
    ).length;
    days.push({ day, label: weekday(day), count, today: offset === 0 });
  }
  return days;
}

/**
 * The earliest open task in an item's branch, if any.
 * @template {Node} T
 * @param {T[]} items @param {string} id @param {string} timezone
 * @returns {T | null}
 */
export function nextTask(items, id, timezone) {
  const byId = new Map(items.map((item) => [item.id, item]));
  /** @type {Map<string|null, T[]>} */
  const children = new Map();
  for (const item of items) {
    const parent = parentOf(item);
    const list = children.get(parent);
    if (list) list.push(item);
    else children.set(parent, [item]);
  }
  const start = byId.get(id);
  if (!start) return null;
  /** @type {T[]} */
  const found = [];
  const stack = [start];
  const visited = new Set();
  while (stack.length) {
    const item = stack.pop();
    if (!item || visited.has(item.id) || item.archived) continue;
    visited.add(item.id);
    if (item.kind === "task" && item.status !== "done") found.push(item);
    stack.push(...(children.get(item.id) ?? []));
  }
  return (
    found.sort(
      (a, b) =>
        (a.due_at ? dayOf(a.due_at, timezone) : "9999-99-99").localeCompare(
          b.due_at ? dayOf(b.due_at, timezone) : "9999-99-99",
        ) || a.name.localeCompare(b.name),
    )[0] ?? null
  );
}

/**
 * A short relative label for a timestamp.
 * @param {string} value @param {string} timezone @param {string} today
 */
export function relativeDay(value, timezone, today) {
  const delta = daysBetween(dayOf(value, timezone), today);
  if (delta <= 0) return "today";
  if (delta === 1) return "yesterday";
  if (delta < 7) return `${delta} days ago`;
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    timeZone: timezone,
  }).format(new Date(value));
}

/**
 * A six-week month grid in the owner's local day, with open due tasks and
 * completed tasks counted for each date.
 * @param {Node[]} items
 * @param {string} timezone
 * @param {string} today
 */
export function monthCalendar(items, timezone, today) {
  const current = new Date(`${today}T00:00:00Z`);
  const year = current.getUTCFullYear();
  const month = current.getUTCMonth();
  const first = new Date(Date.UTC(year, month, 1));
  const offset = (first.getUTCDay() + 6) % 7;
  const start = new Date(first);
  start.setUTCDate(1 - offset);
  const weeks = [];
  for (let week = 0; week < 6; week += 1) {
    const days = [];
    for (let day = 0; day < 7; day += 1) {
      const value = new Date(start);
      value.setUTCDate(start.getUTCDate() + week * 7 + day);
      const key = value.toISOString().slice(0, 10);
      const inMonth = value.getUTCMonth() === month;
      const due = items.filter(
        (item) =>
          !item.archived &&
          item.kind === "task" &&
          item.status !== "done" &&
          item.due_at &&
          inMonth &&
          dayOf(item.due_at, timezone) === key,
      ).length;
      const completed = items.filter(
        (item) =>
          !item.archived &&
          item.kind === "task" &&
          item.completed_at &&
          inMonth &&
          dayOf(item.completed_at, timezone) === key,
      ).length;
      days.push({
        day: key,
        label: value.getUTCDate(),
        inMonth,
        today: key === today,
        due,
        completed,
      });
    }
    weeks.push(days);
  }
  return {
    month: `${year}-${String(month + 1).padStart(2, "0")}`,
    label: new Intl.DateTimeFormat("en-GB", {
      month: "long",
      year: "numeric",
      timeZone: "UTC",
    }).format(first),
    weeks,
  };
}
