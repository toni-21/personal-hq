/** @param {null|"offline"|{setup:boolean,profile:object|null}} state */
export function screen(state) {
  if (!state) return "loading";
  if (state === "offline") return state;
  if (state.profile) return "dashboard";
  return state.setup ? "setup" : "login";
}

/** @param {string} timeZone */
export function supportsZone(timeZone) {
  try {
    new Intl.DateTimeFormat("en-GB", { timeZone }).resolvedOptions();
    return true;
  } catch (error) {
    if (error instanceof RangeError) return false;
    throw error;
  }
}

// Represent a calendar day at UTC midnight so device offsets and DST never
// change the date while navigating or formatting it.
/** @param {Date} instant @param {string} timeZone */
export function clock(instant, timeZone) {
  const fallback = !supportsZone(timeZone);
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: fallback ? "UTC" : timeZone,
    year: "numeric",
    month: "numeric",
    day: "numeric",
    hour: "numeric",
    hourCycle: "h23",
  }).formatToParts(instant);
  const fields = Object.fromEntries(
    parts.map(({ type, value }) => [type, Number(value)]),
  );
  return {
    fallback,
    day: new Date(Date.UTC(fields.year, fields.month - 1, fields.day)),
    hour: fields.hour,
  };
}
/** @param {Date} day @param {number} offset */
export function shift(day, offset) {
  const result = new Date(day);
  result.setUTCDate(result.getUTCDate() + offset);
  return result;
}
/** @param {Date} day */
export function week(day) {
  return Array.from({ length: 7 }, (_, i) =>
    shift(day, i - ((day.getUTCDay() + 6) % 7)),
  );
}
/** @param {Date} day @param {string} locale */
export function dateLabel(day, locale) {
  return day.toLocaleDateString(locale, {
    timeZone: "UTC",
    weekday: "long",
    month: "long",
    day: "numeric",
  });
}
// Store only edits so untouched fields follow profile refreshes from other tabs.
/**
 * @param {Record<string,string>} draft
 * @param {Record<string,string>} profile
 * @param {string} name
 * @param {string} value
 */
export function editDraft(draft, profile, name, value) {
  const next = { ...draft };
  if (value === profile[name]) delete next[name];
  else next[name] = value;
  return next;
}
