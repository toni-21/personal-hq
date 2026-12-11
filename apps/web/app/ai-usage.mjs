/**
 * @typedef {Object} Usage
 * @property {boolean} configured
 * @property {number} [budget_gbp]
 * @property {number} [spent_gbp]
 * @property {number} [remaining_gbp]
 * @property {number} [percent]
 * @property {number|null} [limit_usd]
 * @property {string} [limit_reset]
 * @property {string|null} [resets_at]
 * @property {boolean} [stale]
 */

/**
 * Turn the usage payload into badge copy and a warning state.
 * @param {Usage | null | undefined} usage
 * @returns {{label:string,state:"ok"|"warn"|"high"|"critical"|"over",detail:string,remaining:string,provider:string,meta:string,stale:boolean} | null}
 */
export function usageView(usage) {
  if (!usage?.configured) return null;
  const budget = Number(usage.budget_gbp ?? 0);
  const spent = Number(usage.spent_gbp ?? 0);
  const remaining = Number(usage.remaining_gbp ?? budget - spent);
  const percent = Number(usage.percent ?? 0);
  const limit = usage.limit_usd;
  const state =
    percent >= 100
      ? "over"
      : percent >= 90
        ? "critical"
        : percent >= 75
          ? "high"
          : percent >= 50
            ? "warn"
            : "ok";
  const reset = usage.resets_at
    ? `resets ${String(usage.resets_at).slice(0, 10)}`
    : usage.limit_reset
      ? `resets ${usage.limit_reset}`
      : "no reset date";
  const provider = Number.isFinite(limit)
    ? `provider limit $${Number(limit).toFixed(2)}`
    : "no provider limit";
  const remainingText =
    remaining < 0
      ? `£${Math.abs(remaining).toFixed(2)} over budget`
      : `£${remaining.toFixed(2)} remaining`;
  const stale = Boolean(usage.stale);
  return {
    label: `£${spent.toFixed(2)} / £${budget.toFixed(2)}`,
    state,
    detail: `£${spent.toFixed(2)} of £${budget.toFixed(2)} used · ${remainingText} · ${reset} · ${provider}${stale ? " · stale" : ""}`,
    remaining: remainingText,
    provider,
    meta: `${reset} · ${provider}`,
    stale,
  };
}
