/**
 * @typedef {Object} Report
 * @property {string} id
 * @property {"daily"|"weekly"} kind
 * @property {string} title
 * @property {string} [summary]
 * @property {number} [cost_usd]
 * @property {{url:string,title:string}[]} [sources]
 * @property {string|null} [created_at]
 */

/**
 * @param {"daily"|"weekly"|string} kind
 * @returns {string}
 */
export function reportKindLabel(kind) {
  if (kind === "daily") return "Daily";
  if (kind === "weekly") return "Weekly";
  return "Report";
}

/**
 * @param {Report} report
 * @returns {string}
 */
export function reportDate(report) {
  return report.created_at ? String(report.created_at).slice(0, 10) : "No date";
}

/**
 * @param {Report[]} reports
 * @param {string} query
 * @returns {Report[]}
 */
export function filterReports(reports, query) {
  const term = query.trim().toLowerCase();
  if (!term) return reports;
  return reports.filter((report) =>
    [report.title, report.summary ?? "", reportKindLabel(report.kind)]
      .join(" ")
      .toLowerCase()
      .includes(term),
  );
}
