"use client";
import { ExternalLink, FileText, RefreshCw, Search } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  filterReports,
  reportDate,
  reportKindLabel,
} from "./report-helpers.mjs";
import type { Failure, Report } from "./report-types";

type Reload = () => Promise<void>;

export function useReports() {
  const [reports, setReports] = useState<Report[] | null>(null);
  const [failures, setFailures] = useState<Failure[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [reportResponse, failureResponse] = await Promise.all([
        fetch("/api/reports", { cache: "no-store" }),
        fetch("/api/reports/failures", { cache: "no-store" }),
      ]);
      if (!reportResponse.ok) throw new Error();
      const rows = (await reportResponse.json()) as Report[];
      if (!Array.isArray(rows)) throw new Error();
      const failRows = failureResponse.ok
        ? ((await failureResponse.json()) as Failure[])
        : [];
      setReports(rows);
      setFailures(Array.isArray(failRows) ? failRows : []);
    } catch {
      setReports(null);
      setError(
        "Reports are unavailable. Check the local services and try again.",
      );
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);
  return { reports, failures, error, loading, reload: load };
}

function errorMessage(result: unknown, fallback: string) {
  const detail =
    result && typeof result === "object" && "detail" in result
      ? (result as { detail?: unknown }).detail
      : undefined;
  return typeof detail === "string" ? detail : fallback;
}

function sourceUrl(url: string) {
  return url.startsWith("https://") || url.startsWith("http://") ? url : "";
}

export function ReportsPage({
  reports,
  failures,
  error,
  loading,
  reload,
  focusId,
}: {
  reports: Report[] | null;
  failures: Failure[];
  error: string;
  loading: boolean;
  reload: Reload;
  focusId?: string | null;
}) {
  const [query, setQuery] = useState("");
  const [month, setMonth] = useState("");
  const [copied, setCopied] = useState(false);
  const [n8nUrl, setN8nUrl] = useState("http://127.0.0.1:5678");
  const [selected, setSelected] = useState<string | null>(focusId ?? null);
  const [busy, setBusy] = useState("");
  const [actionError, setActionError] = useState("");
  const rows = reports ?? [];
  const months = Array.from(
    new Set(
      rows.map((report) =>
        (report.period_start ?? reportDate(report)).slice(0, 7),
      ),
    ),
  ).sort((a, b) => b.localeCompare(a));
  const dated = month
    ? rows.filter((report) =>
        (report.period_start ?? reportDate(report)).startsWith(month),
      )
    : rows;
  const matches = filterReports(dated, query);
  const detail =
    rows.find((report) => report.id === selected) ?? rows[0] ?? null;

  useEffect(() => {
    setN8nUrl(`http://${window.location.hostname}:5678`);
  }, []);

  useEffect(() => {
    if (!rows.length) return;
    if (focusId && rows.some((report) => report.id === focusId)) {
      setSelected(focusId);
    } else if (!rows.some((report) => report.id === selected)) {
      setSelected(rows[0].id);
    }
  }, [focusId, rows, selected]);

  async function generate(kind: "daily" | "weekly") {
    setBusy(kind);
    setActionError("");
    try {
      const response = await fetch(`/api/reports/${kind}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-HQ-Request": "1",
        },
      });
      if (!response.ok) {
        setActionError(
          errorMessage(
            await response.json().catch(() => null),
            "Report was not generated.",
          ),
        );
        return;
      }
      const report = (await response.json()) as Report;
      await reload();
      setSelected(report.id);
    } catch {
      setActionError("Report was not generated. Check the local services.");
    } finally {
      setBusy("");
    }
  }

  async function resolveFailure(id: string) {
    try {
      const response = await fetch(`/api/reports/failures/${id}/resolve`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-HQ-Request": "1",
        },
      });
      if (response.ok) await reload();
    } catch {}
  }

  const openFailures = failures.filter((failure) => !failure.resolved);

  return (
    <section className="reports-page">
      <div className="page-head reports-head">
        <div>
          <p className="eyebrow">Briefings · Local</p>
          <h1>Reports</h1>
          <p>Daily briefings and weekly reviews.</p>
        </div>
        <div className="reports-actions">
          <button
            type="button"
            className="primary"
            disabled={Boolean(busy)}
            onClick={() => void generate("daily")}
          >
            {busy === "daily" ? "Generating…" : "Daily briefing"}
          </button>
          <button
            type="button"
            className="secondary"
            disabled={Boolean(busy)}
            onClick={() => void generate("weekly")}
          >
            {busy === "weekly" ? "Generating…" : "Weekly review"}
          </button>
          <a
            className="reports-n8n"
            href={n8nUrl}
            target="_blank"
            rel="noreferrer"
            aria-label="Open n8n automation"
          >
            n8n <ExternalLink aria-hidden="true" />
          </a>
          <button
            type="button"
            className="icon-btn"
            aria-label="Reload reports"
            onClick={() => void reload()}
          >
            <RefreshCw aria-hidden="true" />
          </button>
        </div>
      </div>

      {openFailures.length ? (
        <section className="reports-failures">
          <h2>Automation failures</h2>
          {openFailures.map((failure) => (
            <div key={failure.id} className="reports-failure">
              <span>
                <b>{failure.workflow}</b> — {failure.message} (
                {failure.created_at.slice(0, 10)})
              </span>
              <button
                type="button"
                onClick={() => void resolveFailure(failure.id)}
              >
                Resolve
              </button>
            </div>
          ))}
        </section>
      ) : null}

      <div className="reports-toolbar">
        <div className="notes-search">
          <Search aria-hidden="true" />
          <input
            aria-label="Search reports"
            placeholder="Search reports…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </div>
        <label className="reports-month">
          <span>Month</span>
          <select
            value={month}
            aria-label="Filter reports by month"
            onChange={(event) => setMonth(event.target.value)}
          >
            <option value="">All months</option>
            {months.map((value) => (
              <option key={value} value={value}>
                {new Intl.DateTimeFormat("en-GB", {
                  month: "long",
                  year: "numeric",
                  timeZone: "UTC",
                }).format(new Date(`${value}-01T12:00:00Z`))}
              </option>
            ))}
          </select>
        </label>
        <span className="notes-count">
          {matches.length} of {rows.length}
        </span>
      </div>

      {loading ? (
        <p role="status" className="memory-state">
          Loading reports…
        </p>
      ) : error ? (
        <section className="empty memory-state">
          <h2>Reports are unavailable</h2>
          <p>{error}</p>
          <button
            type="button"
            className="primary"
            onClick={() => void reload()}
          >
            Try again
          </button>
        </section>
      ) : !matches.length ? (
        <section className="empty memory-state">
          <h2>No reports in this view</h2>
          <p>
            {month
              ? "No report was generated for that month."
              : "Try a different search."}
          </p>
          {month ? (
            <button type="button" onClick={() => setMonth("")}>
              Show all reports
            </button>
          ) : null}
        </section>
      ) : (
        <div className="reports-layout">
          <ul className="reports-list">
            {matches.map((report) => (
              <li key={report.id}>
                <button
                  type="button"
                  className={
                    detail?.id === report.id
                      ? "reports-row active"
                      : "reports-row"
                  }
                  onClick={() => {
                    setSelected(report.id);
                    setCopied(false);
                  }}
                >
                  <FileText aria-hidden="true" />
                  <span>
                    <b>{report.title}</b>
                    <small>
                      {reportKindLabel(report.kind)} · {reportDate(report)}
                      {report.sources?.length
                        ? ` · ${report.sources.length} sources`
                        : ""}
                      {report.cost_usd
                        ? ` · $${report.cost_usd.toFixed(5)}`
                        : ""}
                    </small>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {detail ? (
            <article className="reports-detail">
              <header>
                <p className="eyebrow">{reportKindLabel(detail.kind)}</p>
                <h2>{detail.title}</h2>
                <div className="reports-detail-meta">
                  <small>
                    {reportDate(detail)}
                    {detail.kind === "weekly" && detail.period_start
                      ? ` · ${detail.period_start} → ${detail.period_end ?? detail.period_start}`
                      : ""}
                    {detail.cost_usd ? ` · $${detail.cost_usd.toFixed(5)}` : ""}
                  </small>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => {
                      void navigator.clipboard
                        .writeText(`${detail.title}\n\n${detail.body}`)
                        .then(() => setCopied(true))
                        .catch(() => setCopied(false));
                    }}
                  >
                    {copied ? "Copied" : "Copy Markdown"}
                  </button>
                </div>
              </header>
              {detail.summary ? (
                <p className="reports-summary">{detail.summary}</p>
              ) : null}
              <div className="reports-body">
                <Markdown remarkPlugins={[remarkGfm]}>
                  {detail.body.replace(/^# .*\n+/, "")}
                </Markdown>
              </div>
              {detail.sources.length ? (
                <section className="reports-sources">
                  <h3>Sources</h3>
                  <ul>
                    {detail.sources.map((source) => {
                      const href = sourceUrl(source.url);
                      return (
                        <li key={source.url}>
                          {href ? (
                            <a href={href} target="_blank" rel="noreferrer">
                              {source.title || href}
                            </a>
                          ) : (
                            source.title
                          )}
                        </li>
                      );
                    })}
                  </ul>
                </section>
              ) : null}
            </article>
          ) : null}
        </div>
      )}

      {actionError ? <p role="alert">{actionError}</p> : null}
    </section>
  );
}
