"use client";
import {
  Activity,
  Brain,
  ChevronRight,
  FileText,
  House,
  Menu,
  Moon,
  NotebookText,
  Plane,
  Search,
  Settings as SettingsIcon,
  Sparkles,
  Sun,
  Wallet,
  X,
} from "lucide-react";
import { Fragment, useCallback, useEffect, useRef, useState } from "react";

import {
  Access,
  type Owner,
  Preferences,
  type Profile,
  useOwner,
} from "./access";
import { AiPanel } from "./ai-panel";
import {
  itemBreadcrumbs,
  kindLabel,
  searchNodes,
} from "./endeavour-helpers.mjs";
import {
  ContainerDetail,
  ContainerForm,
  EndeavourTree,
  ItemDetail,
  ItemForm,
  type ItemTarget,
} from "./endeavour-tree";
import { useEndeavours } from "./endeavours";
import { FinancePage, useFinance } from "./finance";
import { MemoryPage, useMemories } from "./memories";
import { filterMemories, memoryTypeLabel } from "./memory-helpers.mjs";
import { matchesNote, noteParentLabel } from "./note-helpers.mjs";
import { NoteComposer, type NotePreset, NotesPage, useNotes } from "./notes";
import { Overview } from "./overview";
import { clock } from "./owner.mjs";
import { filterReports, reportKindLabel } from "./report-helpers.mjs";
import { ReportsPage, useReports } from "./reports";
import { TravelPage, useTravel } from "./travel";

type View =
  | { kind: "overview" }
  | { kind: "notes"; noteId?: string }
  | { kind: "memory"; memoryId?: string }
  | { kind: "finance" }
  | { kind: "travel" }
  | { kind: "reports"; reportId?: string }
  | { kind: "settings" }
  | { kind: "container"; id: string }
  | { kind: "item"; id: string };

const pages: Array<{ name: string; view: View }> = [
  { name: "Overview", view: { kind: "overview" } },
  { name: "Notes", view: { kind: "notes" } },
  { name: "Memory", view: { kind: "memory" } },
  { name: "Finance", view: { kind: "finance" } },
  { name: "Life & Travel", view: { kind: "travel" } },
  { name: "Reports", view: { kind: "reports" } },
  { name: "Settings", view: { kind: "settings" } },
];

function hashView(): View {
  const noteMatch = window.location.hash.match(/^#\/notes(?:\/([^/]+))?$/);
  if (noteMatch) {
    return {
      kind: "notes",
      noteId: noteMatch[1] ? decodeURIComponent(noteMatch[1]) : undefined,
    };
  }
  const memoryMatch = window.location.hash.match(/^#\/memory(?:\/([^/]+))?$/);
  if (memoryMatch) {
    return {
      kind: "memory",
      memoryId: memoryMatch[1] ? decodeURIComponent(memoryMatch[1]) : undefined,
    };
  }
  const reportMatch = window.location.hash.match(/^#\/reports(?:\/([^/]+))?$/);
  if (reportMatch) {
    return {
      kind: "reports",
      reportId: reportMatch[1] ? decodeURIComponent(reportMatch[1]) : undefined,
    };
  }
  if (window.location.hash === "#/finance") {
    return { kind: "finance" };
  }
  if (window.location.hash === "#/travel") {
    return { kind: "travel" };
  }
  const match = window.location.hash.match(/^#\/(endeavour|item)\/([^/]+)$/);
  if (match) {
    return {
      kind: match[1] === "endeavour" ? "container" : "item",
      id: decodeURIComponent(match[2]),
    };
  }
  return { kind: "overview" };
}

export default function Home() {
  const owner = useOwner();
  return owner.profile ? (
    <Dashboard owner={owner} profile={owner.profile} />
  ) : (
    <Access owner={owner} />
  );
}

function Dashboard({ owner, profile }: { owner: Owner; profile: Profile }) {
  const { locale, timezone, theme: mode, display_name } = profile;
  const light = mode === "light";
  const endeavours = useEndeavours(true);
  const containers = endeavours.endeavours ?? [];
  const items = endeavours.items ?? [];
  const notes = useNotes();
  const memories = useMemories();
  const reportsState = useReports();
  const finance = useFinance();
  const travel = useTravel();
  const noteItems = notes.data?.notes ?? [];
  const memoryItems = memories.data ?? [];
  const reportItems = reportsState.reports ?? [];
  const latestWeekly =
    reportItems
      .filter((report) => report.kind === "weekly")
      .sort((a, b) => (a.created_at < b.created_at ? 1 : -1))[0] ?? null;
  const notesWritable = notes.data?.writable ?? false;
  const [view, setView] = useState<View>({ kind: "overview" });
  const [now, setNow] = useState(() => new Date());
  const [status, setStatus] = useState("Checking");
  const [showArchived, setShowArchived] = useState(false);
  const [aiOpen, setAiOpen] = useState(false);
  const [aiFocus, setAiFocus] = useState<{
    id: string;
    name: string;
    type: "container" | "item";
  } | null>(null);
  const [query, setQuery] = useState("");
  const [itemTarget, setItemTarget] = useState<ItemTarget | null>(null);
  const [itemKey, setItemKey] = useState(0);
  const [containerKey, setContainerKey] = useState(0);
  const command = useRef<HTMLDialogElement>(null);
  const drawer = useRef<HTMLDialogElement>(null);
  const capture = useRef<HTMLDialogElement>(null);
  const newEndeavour = useRef<HTMLDialogElement>(null);
  const [composerOpen, setComposerOpen] = useState(false);
  const [composerPreset, setComposerPreset] = useState<NotePreset | null>(null);
  const [composerFromPage, setComposerFromPage] = useState(false);
  const [noteOpenKey, setNoteOpenKey] = useState(0);

  const refresh = useCallback(async () => {
    try {
      const response = await fetch("/api/status", { cache: "no-store" });
      setStatus(
        response.ok && (await response.json()).ready
          ? "Connected"
          : "Unavailable",
      );
    } catch {
      setStatus("Unavailable");
    }
  }, []);

  const navigate = useCallback((next: View) => {
    setView(next);
    if (next.kind === "container") {
      window.location.hash = `#/endeavour/${next.id}`;
    } else if (next.kind === "item") {
      window.location.hash = `#/item/${next.id}`;
    } else if (next.kind === "notes") {
      window.location.hash = next.noteId
        ? `#/notes/${encodeURIComponent(next.noteId)}`
        : "#/notes";
    } else if (next.kind === "memory") {
      window.location.hash = next.memoryId
        ? `#/memory/${encodeURIComponent(next.memoryId)}`
        : "#/memory";
    } else if (next.kind === "reports") {
      window.location.hash = next.reportId
        ? `#/reports/${encodeURIComponent(next.reportId)}`
        : "#/reports";
    } else if (next.kind === "finance") {
      window.location.hash = "#/finance";
    } else if (next.kind === "travel") {
      window.location.hash = "#/travel";
    } else if (window.location.hash) {
      window.history.replaceState(
        null,
        "",
        window.location.pathname + window.location.search,
      );
    }
    command.current?.close();
    drawer.current?.close();
    window.scrollTo({ top: 0 });
    requestAnimationFrame(() =>
      document.querySelector<HTMLElement>("main")?.focus(),
    );
  }, []);

  const openNote = useCallback(
    (id: string) => {
      setNoteOpenKey((key) => key + 1);
      navigate({ kind: "notes", noteId: id });
    },
    [navigate],
  );

  const openMemory = useCallback(
    (id: string) => {
      navigate({ kind: "memory", memoryId: id });
    },
    [navigate],
  );

  const openReport = useCallback(
    (report: { id: string }) => {
      navigate({ kind: "reports", reportId: report.id });
    },
    [navigate],
  );

  const openNewNote = useCallback(
    (preset: NotePreset | null, fromPage = false) => {
      command.current?.close();
      drawer.current?.close();
      setComposerPreset(preset);
      setComposerFromPage(fromPage);
      setComposerOpen(true);
    },
    [],
  );

  async function noteCreated(id: string) {
    setComposerOpen(false);
    // Let the index include the new note before opening it, otherwise the
    // remounted NotesPage cannot resolve the initial id and picks the first.
    await notes.reload();
    if (composerFromPage) openNote(id);
  }

  function askAi(target: {
    id: string;
    name: string;
    type: "container" | "item";
  }) {
    setAiFocus(target);
    setAiOpen(true);
    void fetch("/api/ai/focus", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
      body: JSON.stringify({
        node_type: target.type === "container" ? "endeavour" : "item",
        node_id: target.id,
      }),
    });
  }

  function clearAiFocus() {
    setAiFocus(null);
    void fetch("/api/ai/focus", {
      method: "DELETE",
      headers: { "Content-Type": "application/json", "X-HQ-Request": "1" },
      body: "{}",
    });
  }

  const openSearch = useCallback(() => {
    setQuery("");
    if (!command.current?.open) command.current?.showModal();
    requestAnimationFrame(() =>
      command.current?.querySelector<HTMLInputElement>("input")?.focus(),
    );
  }, []);

  const openDrawer = useCallback(() => {
    if (!drawer.current?.open) drawer.current?.showModal();
    requestAnimationFrame(() =>
      drawer.current
        ?.querySelector<HTMLButtonElement>(".drawer .search-trigger")
        ?.focus(),
    );
  }, []);

  const openItemForm = useCallback((target: ItemTarget) => {
    drawer.current?.close();
    command.current?.close();
    setItemTarget(target);
    setItemKey((key) => key + 1);
    if (!capture.current?.open) capture.current?.showModal();
    requestAnimationFrame(() =>
      capture.current?.querySelector<HTMLInputElement>("input")?.focus(),
    );
  }, []);

  const openNewEndeavour = useCallback(() => {
    drawer.current?.close();
    command.current?.close();
    setContainerKey((key) => key + 1);
    if (!newEndeavour.current?.open) newEndeavour.current?.showModal();
    requestAnimationFrame(() =>
      newEndeavour.current?.querySelector<HTMLInputElement>("input")?.focus(),
    );
  }, []);

  const addStandaloneItem = useCallback(() => {
    const home =
      containers.find((container) => container.is_general) ?? containers[0];
    if (!home) return;
    openItemForm({
      endeavourId: home.id,
      parentId: null,
      parentKind: null,
      parentName: home.name,
      containerName: home.name,
    });
  }, [containers, openItemForm]);

  useEffect(() => {
    setView(hashView());
    function apply() {
      setView(hashView());
    }
    window.addEventListener("hashchange", apply);
    return () => window.removeEventListener("hashchange", apply);
  }, []);

  useEffect(() => {
    setNow(new Date());
    refresh();
    const timer = setInterval(() => {
      setNow(new Date());
      refresh();
    }, 30000);
    function key(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        openSearch();
      }
    }
    window.addEventListener("keydown", key);
    return () => {
      clearInterval(timer);
      window.removeEventListener("keydown", key);
    };
  }, [refresh, openSearch]);

  useEffect(() => {
    document.documentElement.lang = locale;
    return () => {
      document.documentElement.lang = "en-GB";
    };
  }, [locale]);

  function toggleTheme() {
    owner.request("profile", { theme: light ? "dark" : "light" });
  }

  const { fallback } = clock(now, timezone);
  const selectedItem =
    view.kind === "item"
      ? items.find((item) => item.id === view.id)
      : undefined;
  const selectedContainer =
    view.kind === "container"
      ? containers.find((container) => container.id === view.id)
      : selectedItem
        ? containers.find(
            (container) => container.id === selectedItem.endeavour_id,
          )
        : undefined;
  const selectedId =
    view.kind === "container" || view.kind === "item" ? view.id : null;
  const crumbs: Array<{
    kind: "container" | "item";
    id: string;
    name: string;
  }> = [];
  let current = "";
  if (selectedContainer) {
    if (selectedItem) {
      crumbs.push({
        kind: "container",
        id: selectedContainer.id,
        name: selectedContainer.name,
      });
      for (const crumb of itemBreadcrumbs(items, selectedItem.id).slice(
        0,
        -1,
      )) {
        crumbs.push({ kind: "item", id: crumb.id, name: crumb.name });
      }
      current = selectedItem.name;
    } else {
      current = selectedContainer.name;
    }
  } else {
    current =
      view.kind === "settings"
        ? "Settings"
        : view.kind === "notes"
          ? "Notes"
          : view.kind === "memory"
            ? "Memory"
            : view.kind === "finance"
              ? "Finance"
              : view.kind === "travel"
                ? "Life & Travel"
                : view.kind === "reports"
                  ? "Reports"
                  : "Overview";
  }
  const pageMatches = pages.filter((page) =>
    page.name.toLowerCase().includes(query.trim().toLowerCase()),
  );
  const nodeMatches = searchNodes(containers, items, query);
  const noteMatches = query.trim()
    ? noteItems.filter((note) => matchesNote(note, query)).slice(0, 8)
    : [];
  const memoryMatches = query.trim()
    ? filterMemories(memoryItems, query).slice(0, 8)
    : [];
  const reportMatches = query.trim()
    ? filterReports(reportItems, query).slice(0, 8)
    : [];
  const firstPage = pageMatches[0];
  const firstNode = nodeMatches[0];
  const firstNote = noteMatches[0];
  const firstMemory = memoryMatches[0];
  const firstReport = reportMatches[0];
  const theme = (
    <button
      type="button"
      className="icon-btn"
      disabled={owner.busy}
      onClick={toggleTheme}
      aria-label={light ? "Switch to dark mode" : "Switch to light mode"}
    >
      {light ? <Moon aria-hidden="true" /> : <Sun aria-hidden="true" />}
    </button>
  );

  function openNode(match: (typeof nodeMatches)[number]) {
    if (match.type === "endeavour") {
      navigate({ kind: "container", id: match.node.id });
    } else {
      navigate({ kind: "item", id: match.node.id });
    }
  }

  const tree = (
    <EndeavourTree
      containers={containers}
      items={items}
      selectedId={selectedId}
      showArchived={showArchived}
      onSelectContainer={(id) => navigate({ kind: "container", id })}
      onSelectItem={(id) => navigate({ kind: "item", id })}
      onToggleArchived={() => setShowArchived(!showArchived)}
      onNew={openNewEndeavour}
    />
  );

  const footer = (
    <footer className="side-footer">
      <button
        type="button"
        aria-pressed={aiOpen}
        onClick={() => setAiOpen(!aiOpen)}
      >
        <Sparkles aria-hidden="true" />
        AI workspace
      </button>
      <button
        type="button"
        aria-current={view.kind === "settings" ? "page" : undefined}
        onClick={() => navigate({ kind: "settings" })}
      >
        <SettingsIcon aria-hidden="true" />
        Settings
      </button>
      <button
        type="button"
        className="connection"
        onClick={() => navigate({ kind: "settings" })}
      >
        <i data-state={status} aria-hidden="true" />
        Local · {status}
      </button>
    </footer>
  );

  return (
    <div className={light ? "shell light" : "shell"}>
      <aside className="sidebar">
        <div className="brand">
          <span className="mark" aria-hidden="true">
            <span className="eq">
              <i />
              <i />
              <i />
            </span>
          </span>
          Personal HQ
        </div>
        <button
          type="button"
          className="search-trigger"
          onClick={openSearch}
          aria-keyshortcuts="Meta+K Control+K"
        >
          <Search aria-hidden="true" />
          <span>Search</span>
          <kbd>⌘K</kbd>
        </button>
        <nav aria-label="Workspace">
          <button
            type="button"
            className="nav-item"
            aria-current={view.kind === "overview" ? "page" : undefined}
            onClick={() => navigate({ kind: "overview" })}
          >
            <House aria-hidden="true" />
            Overview
          </button>
          <button
            type="button"
            className="nav-item"
            aria-current={view.kind === "notes" ? "page" : undefined}
            onClick={() => navigate({ kind: "notes" })}
          >
            <NotebookText aria-hidden="true" />
            Notes
          </button>
          <button
            type="button"
            className="nav-item"
            aria-current={view.kind === "memory" ? "page" : undefined}
            onClick={() => navigate({ kind: "memory" })}
          >
            <Brain aria-hidden="true" />
            Memory
          </button>
          <button
            type="button"
            className="nav-item"
            aria-current={view.kind === "finance" ? "page" : undefined}
            onClick={() => navigate({ kind: "finance" })}
          >
            <Wallet aria-hidden="true" />
            Finance
          </button>
          <button
            type="button"
            className="nav-item"
            aria-current={view.kind === "travel" ? "page" : undefined}
            onClick={() => navigate({ kind: "travel" })}
          >
            <Plane aria-hidden="true" />
            Life & Travel
          </button>
          <button
            type="button"
            className="nav-item"
            aria-current={view.kind === "reports" ? "page" : undefined}
            onClick={() => navigate({ kind: "reports" })}
          >
            <FileText aria-hidden="true" />
            Reports
          </button>
        </nav>
        {tree}
        {footer}
      </aside>

      <div className="content">
        <div className="ambient" aria-hidden="true">
          <svg
            viewBox="0 0 1440 330"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            <path d="M-40 26 C 180 4 330 50 520 32 S 900 2 1100 28 S 1360 50 1480 22" />
            <path d="M-40 66 C 200 34 340 96 540 70 S 920 30 1120 66 S 1370 92 1480 58" />
            <path d="M-40 108 C 190 74 350 134 560 108 S 930 68 1130 104 S 1380 132 1480 96" />
            <path d="M-40 150 C 210 112 360 178 570 146 S 940 106 1140 146 S 1390 172 1480 136" />
            <path d="M-40 192 C 200 154 370 220 580 188 S 950 148 1150 190 S 1400 214 1480 178" />
            <path d="M-40 234 C 220 196 380 262 590 228 S 960 190 1160 232 S 1410 256 1480 220" />
            <path d="M-40 276 C 210 238 390 304 600 270 S 970 232 1170 274 S 1420 298 1480 262" />
            <path d="M-40 318 C 220 280 400 346 610 312 S 980 274 1180 316 S 1430 340 1480 304" />
          </svg>
        </div>

        <header className="topbar">
          <button
            type="button"
            className="mobile icon-btn"
            aria-label="Open navigation"
            onClick={openDrawer}
          >
            <Menu aria-hidden="true" />
          </button>
          <nav className="crumb" aria-label="Location">
            {crumbs.map((crumb, index) => (
              <Fragment key={`${crumb.kind}-${crumb.id}`}>
                {index > 0 ? <ChevronRight aria-hidden="true" /> : null}
                <button
                  type="button"
                  onClick={() =>
                    navigate(
                      crumb.kind === "container"
                        ? { kind: "container", id: crumb.id }
                        : { kind: "item", id: crumb.id },
                    )
                  }
                >
                  {crumb.name}
                </button>
              </Fragment>
            ))}
            {crumbs.length ? <ChevronRight aria-hidden="true" /> : null}
            {!crumbs.length ? (
              view.kind === "settings" ? (
                <SettingsIcon aria-hidden="true" />
              ) : view.kind === "notes" ? (
                <NotebookText aria-hidden="true" />
              ) : view.kind === "memory" ? (
                <Brain aria-hidden="true" />
              ) : view.kind === "finance" ? (
                <Wallet aria-hidden="true" />
              ) : view.kind === "travel" ? (
                <Plane aria-hidden="true" />
              ) : view.kind === "reports" ? (
                <FileText aria-hidden="true" />
              ) : (
                <House aria-hidden="true" />
              )
            ) : null}
            <b aria-current="page">{current}</b>
          </nav>
          <div className="top-actions">
            <button
              type="button"
              className="icon-btn"
              aria-pressed={aiOpen}
              onClick={() => setAiOpen(!aiOpen)}
              aria-label="Open AI workspace"
            >
              <Sparkles aria-hidden="true" />
            </button>
            <button
              type="button"
              className="icon-btn"
              onClick={openSearch}
              aria-label="Search workspace"
              aria-keyshortcuts="Meta+K Control+K"
            >
              <Search aria-hidden="true" />
            </button>
            {theme}
            <span className="avatar" aria-hidden="true">
              {display_name.slice(0, 1).toUpperCase()}
            </span>
          </div>
        </header>

        <main className="canvas" tabIndex={-1}>
          {fallback ? (
            <p role="alert">
              This browser cannot display {timezone}. Dates and times use UTC
              until you choose a supported time zone in Settings.
            </p>
          ) : null}
          {owner.error ? <p role="alert">{owner.error}</p> : null}
          {endeavours.error && view.kind === "overview" ? (
            <p role="alert">{endeavours.error}</p>
          ) : null}

          {view.kind === "settings" ? (
            <section className="settings">
              <div className="page-head">
                <h1>Settings</h1>
                <p>Profile, theme and local services.</p>
              </div>
              <Preferences owner={owner} profile={profile} />
              <section className="panel services">
                <div className="panel-head">
                  <h2>Local services</h2>
                  <span className="meta">Every 30 seconds</span>
                </div>
                <div className="line">
                  <Activity aria-hidden="true" />
                  API and database · {status}
                  <button type="button" onClick={refresh}>
                    Refresh
                  </button>
                </div>
              </section>
            </section>
          ) : view.kind === "finance" ? (
            <FinancePage
              data={finance.data}
              error={finance.error}
              loading={finance.loading}
              reload={finance.reload}
            />
          ) : view.kind === "travel" ? (
            <TravelPage
              data={travel.data}
              error={travel.error}
              loading={travel.loading}
              reload={travel.reload}
            />
          ) : view.kind === "reports" ? (
            <ReportsPage
              reports={reportsState.reports}
              failures={reportsState.failures}
              error={reportsState.error}
              loading={reportsState.loading}
              reload={reportsState.reload}
              focusId={view.reportId ?? null}
            />
          ) : view.kind === "memory" ? (
            <MemoryPage
              data={memories.data}
              error={memories.error}
              loading={memories.loading}
              reload={memories.reload}
              focusId={view.memoryId ?? null}
            />
          ) : view.kind === "notes" ? (
            <NotesPage
              key={noteOpenKey}
              locale={locale}
              timezone={timezone}
              data={notes.data}
              error={notes.error}
              loading={notes.loading}
              reload={notes.reload}
              containers={containers}
              items={items}
              initialId={view.noteId ?? null}
              onOpenItem={(id) => navigate({ kind: "item", id })}
              onOpenContainer={(id) => navigate({ kind: "container", id })}
              onNewNote={() => openNewNote(null, true)}
              onSelectNote={(id) =>
                window.history.replaceState(
                  null,
                  "",
                  `#/notes/${encodeURIComponent(id)}`,
                )
              }
            />
          ) : endeavours.endeavours === null ? (
            <p role="status">Loading endeavours…</p>
          ) : view.kind === "overview" ? (
            <Overview
              containers={containers}
              items={items}
              profile={profile}
              now={now}
              onOpenContainer={(id) => navigate({ kind: "container", id })}
              onOpenItem={(id) => navigate({ kind: "item", id })}
              onAdd={addStandaloneItem}
              onToggleTask={(item) =>
                void endeavours.mutate("PATCH", `/api/items/${item.id}`, {
                  status: item.status === "done" ? "active" : "done",
                })
              }
              weeklyReport={latestWeekly}
              onOpenReports={() => navigate({ kind: "reports" })}
            />
          ) : view.kind === "container" ? (
            selectedContainer ? (
              <ContainerDetail
                key={selectedContainer.id}
                container={selectedContainer}
                items={items}
                busy={endeavours.busy}
                error={endeavours.error}
                timezone={timezone}
                showArchived={showArchived}
                mutate={endeavours.mutate}
                notes={noteItems}
                notesError={notes.error}
                notesLoading={notes.loading}
                notesWritable={notesWritable}
                onOpenNote={openNote}
                onAddNote={(preset) => openNewNote(preset)}
                onSelectItem={(id) => navigate({ kind: "item", id })}
                onAddItem={openItemForm}
                onAskAi={askAi}
                onDelete={async () => {
                  if (
                    await endeavours.mutate(
                      "DELETE",
                      `/api/endeavours/${selectedContainer.id}`,
                    )
                  )
                    navigate({ kind: "overview" });
                }}
                onArchived={() => navigate({ kind: "overview" })}
              />
            ) : (
              <section className="empty">
                <h1>This Endeavour is not here</h1>
                <p>It may have been archived or removed.</p>
                <button
                  type="button"
                  className="primary"
                  onClick={() => navigate({ kind: "overview" })}
                >
                  Back to overview
                </button>
              </section>
            )
          ) : selectedItem && selectedContainer ? (
            <ItemDetail
              key={selectedItem.id}
              item={selectedItem}
              container={selectedContainer}
              items={items}
              busy={endeavours.busy}
              error={endeavours.error}
              timezone={timezone}
              showArchived={showArchived}
              mutate={endeavours.mutate}
              notes={noteItems}
              notesError={notes.error}
              notesLoading={notes.loading}
              notesWritable={notesWritable}
              onOpenNote={openNote}
              onAddNote={(preset) => openNewNote(preset)}
              onSelectContainer={(id) => navigate({ kind: "container", id })}
              onSelectItem={(id) => navigate({ kind: "item", id })}
              onAddItem={openItemForm}
              onAskAi={askAi}
              onDelete={async () => {
                if (
                  await endeavours.mutate(
                    "DELETE",
                    `/api/items/${selectedItem.id}`,
                  )
                )
                  navigate(
                    selectedItem.parent_item_id
                      ? { kind: "item", id: selectedItem.parent_item_id }
                      : { kind: "container", id: selectedContainer.id },
                  );
              }}
              onArchived={(parentId) =>
                navigate(
                  parentId
                    ? { kind: "item", id: parentId }
                    : { kind: "container", id: selectedContainer.id },
                )
              }
            />
          ) : (
            <section className="empty">
              <h1>This item is not here</h1>
              <p>It may have been archived, moved or removed.</p>
              <button
                type="button"
                className="primary"
                onClick={() => navigate({ kind: "overview" })}
              >
                Back to overview
              </button>
            </section>
          )}
        </main>
      </div>

      <AiPanel
        open={aiOpen}
        focus={aiFocus}
        onClearFocus={clearAiFocus}
        onClose={() => setAiOpen(false)}
      />

      <NoteComposer
        open={composerOpen}
        preset={composerPreset}
        containers={containers}
        items={items}
        vault={notes.data?.vault ?? ""}
        onClose={() => setComposerOpen(false)}
        onCreated={noteCreated}
      />

      <dialog
        ref={command}
        className="palette"
        aria-label="Search pages, Endeavours, items, notes, memory and reports"
      >
        <div className="dialog-head">
          <b>Search</b>
          <button
            type="button"
            className="icon-btn"
            aria-label="Close"
            onClick={() => command.current?.close()}
          >
            <X aria-hidden="true" />
          </button>
        </div>
        <input
          aria-label="Search workspace"
          placeholder="Find a page, Endeavour, item, note, memory or report…"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            event.preventDefault();
            if (firstPage) navigate(firstPage.view);
            else if (firstNode) openNode(firstNode);
            else if (firstNote) openNote(firstNote.id);
            else if (firstMemory) openMemory(firstMemory.id);
            else if (firstReport) openReport(firstReport);
          }}
        />
        {firstPage || firstNode || firstNote || firstMemory || firstReport ? (
          <div className="search-results">
            {pageMatches.length ? (
              <section>
                <small>Pages</small>
                {pageMatches.map((page) => (
                  <button
                    type="button"
                    key={page.name}
                    onClick={() => navigate(page.view)}
                  >
                    {page.name}
                  </button>
                ))}
              </section>
            ) : null}
            {nodeMatches.length ? (
              <section>
                <small>Endeavours and items</small>
                {nodeMatches.map((match) => (
                  <button
                    type="button"
                    key={`${match.type}-${match.node.id}`}
                    onClick={() => openNode(match)}
                  >
                    <span>{match.node.name}</span>
                    <em>
                      {match.type === "item"
                        ? kindLabel(match.node.kind)
                        : "Endeavour"}
                    </em>
                  </button>
                ))}
              </section>
            ) : null}
            {noteMatches.length ? (
              <section>
                <small>Notes</small>
                {noteMatches.map((note) => (
                  <button
                    type="button"
                    key={note.id}
                    onClick={() => openNote(note.id)}
                  >
                    <span>{note.title}</span>
                    <em>{noteParentLabel(note)}</em>
                  </button>
                ))}
              </section>
            ) : null}
            {memoryMatches.length ? (
              <section>
                <small>Memory</small>
                {memoryMatches.map((memory) => (
                  <button
                    type="button"
                    key={memory.id}
                    onClick={() => openMemory(memory.id)}
                  >
                    <span>{memory.content}</span>
                    <em>{memoryTypeLabel(memory.type)}</em>
                  </button>
                ))}
              </section>
            ) : null}
            {reportMatches.length ? (
              <section>
                <small>Reports</small>
                {reportMatches.map((report) => (
                  <button
                    type="button"
                    key={report.id}
                    onClick={() => openReport(report)}
                  >
                    <span>{report.title}</span>
                    <em>{reportKindLabel(report.kind)}</em>
                  </button>
                ))}
              </section>
            ) : null}
          </div>
        ) : (
          <p className="muted">
            No matching pages, Endeavours, items, notes, memory or reports.
          </p>
        )}
      </dialog>

      <dialog ref={drawer} className="drawer" aria-label="Navigation">
        <div className="dialog-head">
          <b>Personal HQ</b>
          <button
            type="button"
            className="icon-btn"
            aria-label="Close"
            onClick={() => drawer.current?.close()}
          >
            <X aria-hidden="true" />
          </button>
        </div>
        <button
          type="button"
          className="search-trigger"
          aria-label="Search workspace"
          onClick={openSearch}
        >
          <Search aria-hidden="true" />
          <span>Search</span>
        </button>
        <button
          type="button"
          className="nav-item"
          aria-current={view.kind === "overview" ? "page" : undefined}
          onClick={() => navigate({ kind: "overview" })}
        >
          <House aria-hidden="true" />
          Overview
        </button>
        <button
          type="button"
          className="nav-item"
          aria-current={view.kind === "notes" ? "page" : undefined}
          onClick={() => navigate({ kind: "notes" })}
        >
          <NotebookText aria-hidden="true" />
          Notes
        </button>
        <button
          type="button"
          className="nav-item"
          aria-current={view.kind === "memory" ? "page" : undefined}
          onClick={() => navigate({ kind: "memory" })}
        >
          <Brain aria-hidden="true" />
          Memory
        </button>
        <button
          type="button"
          className="nav-item"
          aria-current={view.kind === "finance" ? "page" : undefined}
          onClick={() => navigate({ kind: "finance" })}
        >
          <Wallet aria-hidden="true" />
          Finance
        </button>
        <button
          type="button"
          className="nav-item"
          aria-current={view.kind === "travel" ? "page" : undefined}
          onClick={() => navigate({ kind: "travel" })}
        >
          <Plane aria-hidden="true" />
          Life & Travel
        </button>
        <button
          type="button"
          className="nav-item"
          aria-current={view.kind === "reports" ? "page" : undefined}
          onClick={() => navigate({ kind: "reports" })}
        >
          <FileText aria-hidden="true" />
          Reports
        </button>
        {tree}
        {footer}
      </dialog>

      <dialog ref={capture} className="capture" aria-label="New item">
        <div className="dialog-head">
          <b>New item</b>
          <button
            type="button"
            className="icon-btn"
            aria-label="Close"
            onClick={() => capture.current?.close()}
          >
            <X aria-hidden="true" />
          </button>
        </div>
        {itemTarget ? (
          <ItemForm
            key={itemKey}
            target={itemTarget}
            busy={endeavours.busy}
            error={endeavours.error}
            mutate={endeavours.mutate}
            onDone={() => capture.current?.close()}
            onCancel={() => capture.current?.close()}
          />
        ) : null}
      </dialog>

      <dialog ref={newEndeavour} className="capture" aria-label="New Endeavour">
        <div className="dialog-head">
          <b>New Endeavour</b>
          <button
            type="button"
            className="icon-btn"
            aria-label="Close"
            onClick={() => newEndeavour.current?.close()}
          >
            <X aria-hidden="true" />
          </button>
        </div>
        <ContainerForm
          key={containerKey}
          busy={endeavours.busy}
          error={endeavours.error}
          mutate={endeavours.mutate}
          onDone={() => newEndeavour.current?.close()}
          onCancel={() => newEndeavour.current?.close()}
        />
      </dialog>
    </div>
  );
}
