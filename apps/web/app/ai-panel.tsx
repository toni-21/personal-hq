"use client";
import { ExternalLink, Sparkles, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { usageView } from "./ai-usage.mjs";
import { BrandMark } from "./illustrations";

const MIN = 380;
const MAX = 760;
const DEFAULT = 480;
const STORE = "hq-ai-panel-width";

type UsagePayload = {
  configured: boolean;
  budget_gbp?: number;
  spent_gbp?: number;
  remaining_gbp?: number;
  percent?: number;
  limit_usd?: number | null;
  limit_reset?: string;
  resets_at?: string | null;
  stale?: boolean;
};

function clamp(value: number) {
  return Math.min(MAX, Math.max(MIN, value));
}

export function AiPanel({
  open,
  focus,
  onClearFocus,
  onClose,
}: {
  open: boolean;
  focus?: { name: string } | null;
  onClearFocus?: () => void;
  onClose: () => void;
}) {
  const [width, setWidth] = useState(DEFAULT);
  const [ready, setReady] = useState(false);
  const [frameReady, setFrameReady] = useState(false);
  const [usage, setUsage] = useState<UsagePayload | null>(null);
  const [spendOpen, setSpendOpen] = useState(false);
  const dragging = useRef(false);

  useEffect(() => {
    const saved = Number(localStorage.getItem(STORE));
    if (Number.isFinite(saved) && saved > 0) setWidth(clamp(saved));
    setReady(true);
  }, []);

  useEffect(() => {
    if (!open) {
      setSpendOpen(false);
      setFrameReady(false);
      return;
    }
    let alive = true;
    async function load() {
      try {
        const response = await fetch("/api/ai/usage", { cache: "no-store" });
        if (!response.ok) return;
        const result = (await response.json()) as UsagePayload;
        if (alive) setUsage(result);
      } catch {}
    }
    void load();
    const timer = setInterval(load, 300_000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [open]);

  const spend = usageView(usage);

  const resize = useCallback((next: number) => {
    const value = clamp(next);
    setWidth(value);
    try {
      localStorage.setItem(STORE, String(value));
    } catch {}
  }, []);

  useEffect(() => {
    if (!open) return;
    function move(event: PointerEvent) {
      if (!dragging.current) return;
      resize(window.innerWidth - event.clientX);
    }
    function up() {
      if (!dragging.current) return;
      dragging.current = false;
      document.body.classList.remove("resizing-ai");
    }
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
      document.body.classList.remove("resizing-ai");
    };
  }, [open, resize]);

  const aiBase = (process.env.NEXT_PUBLIC_HQ_AI_URL || "").replace(/\/$/, "");
  const host =
    typeof window === "undefined" ? "localhost" : window.location.hostname;
  const url = ready ? aiBase || `http://${host}:3000` : "about:blank";

  if (!open) return null;

  async function openTab(event: React.MouseEvent<HTMLAnchorElement>) {
    if (event.metaKey || event.ctrlKey || event.shiftKey) return;
    event.preventDefault();
    const popup = window.open("about:blank", "_blank");
    let target = url;
    try {
      const response = await fetch("/api/ai/chat-link", { cache: "no-store" });
      if (response.ok) {
        const result = (await response.json()) as { chat_id?: string | null };
        if (result.chat_id && aiBase) {
          target = `${aiBase}/c/${result.chat_id}`;
        } else if (result.chat_id) {
          target = `http://${window.location.hostname}:3000/c/${result.chat_id}`;
        }
      }
    } catch {}
    if (popup) popup.location.href = target;
  }

  return (
    <aside className="ai-panel" aria-label="AI workspace" style={{ width }}>
      <hr
        className="ai-resizer"
        aria-orientation="vertical"
        aria-label="Resize AI panel"
        aria-valuenow={width}
        aria-valuemin={MIN}
        aria-valuemax={MAX}
        tabIndex={0}
        onPointerDown={(event) => {
          dragging.current = true;
          event.currentTarget.setPointerCapture(event.pointerId);
          document.body.classList.add("resizing-ai");
        }}
        onKeyDown={(event) => {
          if (event.key === "ArrowLeft") {
            event.preventDefault();
            resize(width + 24);
          } else if (event.key === "ArrowRight") {
            event.preventDefault();
            resize(width - 24);
          } else if (event.key === "Home") {
            event.preventDefault();
            resize(MIN);
          } else if (event.key === "End") {
            event.preventDefault();
            resize(MAX);
          }
        }}
      />
      <header className="ai-head">
        <span>
          <Sparkles aria-hidden="true" />
          AI workspace
        </span>
        <div>
          {spend ? (
            <div className="ai-spend">
              <button
                type="button"
                className={`ai-spend-btn ai-spend-${spend.state}`}
                aria-expanded={spendOpen}
                aria-label={spend.detail}
                onClick={() => setSpendOpen((value) => !value)}
              >
                {spend.label}
              </button>
              {spendOpen ? (
                <div className="ai-spend-pop" role="status">
                  <p>{spend.label}</p>
                  <p>{spend.remaining}</p>
                  <p>
                    {spend.meta}
                    {spend.stale ? " · stale" : ""}
                  </p>
                  <a
                    href="https://openrouter.ai/settings/keys"
                    target="_blank"
                    rel="noreferrer"
                  >
                    OpenRouter settings
                  </a>
                </div>
              ) : null}
            </div>
          ) : null}
          <a
            href={url}
            target="_blank"
            rel="noreferrer"
            aria-label="Open AI in a new tab"
            onClick={openTab}
          >
            <ExternalLink aria-hidden="true" />
          </a>
          <button
            type="button"
            className="icon-btn"
            aria-label="Close AI panel"
            onClick={onClose}
          >
            <X aria-hidden="true" />
          </button>
        </div>
      </header>
      {focus ? (
        <div className="ai-context">
          <span>
            Context: <b>{focus.name}</b>
          </span>
          <button type="button" onClick={onClearFocus}>
            Clear
          </button>
        </div>
      ) : null}
      {ready ? (
        <div className="ai-frame" aria-busy={!frameReady}>
          {!frameReady ? (
            <div className="ai-frame-loading" role="status">
              <span className="mark" aria-hidden="true">
                <BrandMark />
              </span>
              <b>Opening AI workspace</b>
              <span>Loading Open WebUI…</span>
            </div>
          ) : null}
          <iframe
            className={frameReady ? "ready" : ""}
            src={url}
            title="Open WebUI"
            allow="clipboard-read; clipboard-write; microphone"
            onLoad={() => setFrameReady(true)}
          />
        </div>
      ) : null}
    </aside>
  );
}
