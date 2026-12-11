/**
 * Small, product-specific line drawings. They all use the same 1.6px stroke,
 * one accent and no borrowed icon set, so empty states and the week summary
 * feel like part of Personal HQ rather than a dashboard template.
 */

export function BrandMark() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M6.5 5.5v13M17.5 5.5v13M6.5 12h11" />
      <circle cx="17.5" cy="5.5" r="1.7" />
    </svg>
  );
}

export function WeekRing({
  week,
  checkins,
  targets,
  open,
}: {
  week: number;
  checkins: number;
  targets: number;
  open: number;
}) {
  const progress = targets ? Math.min(1, checkins / targets) : 0;
  return (
    <div className="ov-week-ring-card">
      <div className="ov-ring-figure">
        <svg viewBox="0 0 120 120" aria-hidden="true">
          <circle className="track" cx="60" cy="60" r="48" />
          <circle
            className="progress"
            cx="60"
            cy="60"
            r="48"
            strokeDasharray="301.6"
            strokeDashoffset={301.6 * (1 - progress)}
          />
          <path className="tick" d="M60 6v7M60 107v7M6 60h7M107 60h7" />
        </svg>
        <div className="ov-ring-number">
          <b>
            {checkins}
            <span>/{targets || 0}</span>
          </b>
          <small>check-ins</small>
        </div>
      </div>
      <div className="ov-ring-copy">
        <span>Week {week}</span>
        <b>{open ? `${open} still open` : "All commitments met"}</b>
        <small>Targets reset Monday</small>
      </div>
    </div>
  );
}

export function TrailArt() {
  return (
    <svg
      className="empty-art trail-art"
      viewBox="0 0 220 74"
      aria-hidden="true"
    >
      <path className="trail-path" d="M4 58C34 58 42 16 76 16s42 42 76 42" />
      <circle cx="4" cy="58" r="3.5" />
      <circle cx="40" cy="32" r="3.5" />
      <circle cx="76" cy="16" r="4.5" className="accent" />
      <circle cx="116" cy="36" r="3.5" />
      <circle cx="152" cy="58" r="3.5" />
      <path className="check" d="M186 22l8 8 16-18" />
    </svg>
  );
}

export function EmptyCheck() {
  return (
    <svg
      className="empty-art empty-check"
      viewBox="0 0 56 56"
      aria-hidden="true"
    >
      <rect x="8" y="11" width="34" height="34" rx="7" />
      <path d="M16 29l7 7 17-19" />
      <path className="accent" d="M42 18h7M42 27h5M42 36h7" />
    </svg>
  );
}

export function LedgerArt() {
  return (
    <svg
      className="empty-art ledger-art"
      viewBox="0 0 84 72"
      aria-hidden="true"
    >
      <path d="M14 12h48a8 8 0 0 1 8 8v40H22a8 8 0 0 1-8-8Z" />
      <path d="M22 12v48M32 28h24M32 38h18M32 48h12" />
      <circle className="accent" cx="62" cy="18" r="5" />
    </svg>
  );
}

export function FolioArt() {
  return (
    <svg className="empty-art folio-art" viewBox="0 0 84 72" aria-hidden="true">
      <path d="M18 10h36l14 14v38H18Z" />
      <path d="M54 10v16h14M28 36h28M28 46h20M28 56h12" />
      <path className="accent" d="M4 28h8M4 40h5" />
    </svg>
  );
}

export function BudgetArt() {
  return (
    <svg
      className="empty-art ledger-art"
      viewBox="0 0 84 72"
      aria-hidden="true"
    >
      <path d="M14 18h56v40H14z" />
      <path d="M14 28h56M24 38h15M24 48h9" />
      <path className="accent" d="M55 42h15" />
      <circle className="accent" cx="55" cy="42" r="4" />
    </svg>
  );
}

export function GoalArt() {
  return (
    <svg
      className="empty-art ledger-art"
      viewBox="0 0 84 72"
      aria-hidden="true"
    >
      <circle cx="38" cy="38" r="25" />
      <circle cx="38" cy="38" r="13" />
      <circle className="accent" cx="38" cy="38" r="3.5" />
      <path d="M38 12V4M38 12l17 5-17 6" />
    </svg>
  );
}
