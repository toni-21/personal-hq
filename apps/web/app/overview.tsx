"use client";
import { ArrowRight, Check, Flame, Plus } from "lucide-react";

import { EmptyCheck, TrailArt, WeekRing } from "./illustrations";
import "./overview.css";

import { itemBreadcrumbs, kindLabel } from "./endeavour-helpers.mjs";
import { KindIcon } from "./endeavour-tree";
import type { Endeavour, Item } from "./endeavours";
import {
  commitments,
  dueTasks,
  isoWeek,
  localToday,
  momentum,
  monthCalendar,
  recent,
  relativeDay,
} from "./overview-helpers.mjs";
import type { Report } from "./report-types";

type Profile = {
  display_name: string;
  locale: "en-GB" | "en-US";
  timezone: string;
};

type Props = {
  containers: Endeavour[];
  items: Item[];
  profile: Profile;
  now: Date;
  onOpenContainer: (id: string) => void;
  onOpenItem: (id: string) => void;
  onAdd: () => void;
  onToggleTask: (item: Item) => void;
  weeklyReport?: Report | null;
  onOpenReports?: () => void;
};

function partOfDay(now: Date, timezone: string) {
  const hour = Number(
    new Intl.DateTimeFormat("en-GB", {
      hour: "2-digit",
      hour12: false,
      timeZone: timezone,
    }).format(now),
  );
  if (!Number.isFinite(hour)) return "day";
  if (hour < 12) return "morning";
  if (hour < 18) return "afternoon";
  return "evening";
}

function clock(now: Date, timezone: string, locale: string) {
  return new Intl.DateTimeFormat(locale, {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone: timezone,
  }).format(now);
}

function time(now: Date, timezone: string) {
  return new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: timezone,
  }).format(now);
}

/** The Endeavour, then the item's item-level ancestors. */
function trailOf(containers: Endeavour[], items: Item[], item: Item) {
  const container = containers.find(
    (endeavour) => endeavour.id === item.endeavour_id,
  );
  const ancestors = itemBreadcrumbs(items, item.id).slice(0, -1);
  return [
    ...(container ? [container.name] : []),
    ...ancestors.map((crumb) => crumb.name),
  ].join(" / ");
}

export function Overview({
  containers,
  items,
  profile,
  now,
  onOpenContainer,
  onOpenItem,
  onAdd,
  onToggleTask,
  weeklyReport,
  onOpenReports,
}: Props) {
  const timezone = profile.timezone;
  const today = localToday(timezone, now);
  const allDue = dueTasks(items, timezone, today);
  const due = allDue.slice(0, 4);
  const weekly = commitments(items);
  const recentItems = recent(items, 3);
  const days = momentum(items, timezone, today);
  const calendar = monthCalendar(items, timezone, today);
  const completed = days.reduce((sum, day) => sum + day.count, 0);
  const best = days.reduce(
    (top, day) => (day.count > top.count ? day : top),
    days[0],
  );
  const checkins = weekly.reduce((sum, entry) => sum + entry.count, 0);
  const targets = weekly.reduce((sum, entry) => sum + entry.target, 0);
  const open = weekly.filter((entry) => !entry.met).length;
  const general = containers.find((endeavour) => endeavour.is_general);
  const sunday =
    new Intl.DateTimeFormat("en-GB", {
      weekday: "short",
      timeZone: timezone,
    }).format(now) === "Sun";
  const weeklyReview = sunday ? (weeklyReport ?? null) : null;

  return (
    <>
      <section className="greeting ov-head" aria-labelledby="ov-greeting">
        <div className="ov-head-copy">
          <div className="eyebrow">
            <span className="live" aria-hidden="true">
              <i />
              <i />
              <i />
            </span>
            {clock(now, timezone, profile.locale)} · {time(now, timezone)}
          </div>
          <h1 id="ov-greeting">
            Good {partOfDay(now, timezone)}, {profile.display_name}.
          </h1>
          <p>
            <b>
              {allDue.length} {allDue.length === 1 ? "task" : "tasks"} due today
              or overdue
            </b>{" "}
            and{" "}
            <b>
              {open} {open === 1 ? "commitment" : "commitments"}
            </b>{" "}
            still open this week.
          </p>
          <div className="ov-head-actions">
            <button type="button" className="primary" onClick={onAdd}>
              <Plus aria-hidden="true" />
              Add item
            </button>
            {onOpenReports ? (
              <button
                type="button"
                className="ov-text-action"
                onClick={onOpenReports}
              >
                Open Reports <ArrowRight aria-hidden="true" />
              </button>
            ) : null}
          </div>
        </div>
        <WeekRing
          week={isoWeek(today)}
          checkins={checkins}
          targets={targets}
          open={open}
        />
      </section>

      {weeklyReview ? (
        <section className="ov-weekly" aria-labelledby="ov-weekly-title">
          <div>
            <div className="eyebrow">Weekly review</div>
            <h2 id="ov-weekly-title">{weeklyReview.title}</h2>
            <p>
              {weeklyReview.summary ||
                weeklyReview.body.replace(/[#*_>`]/g, "").slice(0, 260)}
            </p>
          </div>
          {onOpenReports ? (
            <button type="button" onClick={onOpenReports}>
              Open report <ArrowRight aria-hidden="true" />
            </button>
          ) : null}
        </section>
      ) : null}

      <div className="ov-grid">
        <section className="ov-panel ov-today">
          <header className="ov-panel-head">
            <h2>Today</h2>
            <span>{allDue.length} tasks</span>
            {due.length ? (
              <button type="button" onClick={onAdd}>
                Add item <ArrowRight />
              </button>
            ) : null}
          </header>
          {due.length ? (
            due.map(({ item, overdue }) => (
              <div className="ov-task" key={item.id}>
                <button
                  type="button"
                  className="ov-check"
                  onClick={() => onToggleTask(item)}
                  aria-label={`Mark ${item.name} done`}
                >
                  <Check />
                </button>
                <button
                  type="button"
                  className="ov-task-title"
                  onClick={() => onOpenItem(item.id)}
                >
                  <b>{item.name}</b>
                  <small>
                    {trailOf(containers, items, item) || kindLabel(item.kind)}
                    <span aria-hidden="true"> · </span>
                    <em className={overdue ? "overdue" : "today"}>
                      {overdue ? "Overdue" : "Today"}
                    </em>
                  </small>
                </button>
              </div>
            ))
          ) : (
            <div className="ov-empty ov-empty-today">
              <EmptyCheck />
              <div>
                <b>Nothing due today</b>
                <p>Nothing is due today. Add a task, or leave the day clear.</p>
              </div>
              <button type="button" onClick={onAdd}>
                <Plus /> Add an item
              </button>
            </div>
          )}
        </section>

        <section className="ov-panel ov-week">
          <header className="ov-panel-head">
            <h2>This week</h2>
            <span>Mon–Sun</span>
          </header>
          {weekly.length ? (
            weekly.map(({ item, count, target, progress, met }) => (
              <button
                type="button"
                className="ov-commit"
                key={item.id}
                onClick={() => onOpenItem(item.id)}
              >
                <span className="ov-ring" aria-hidden="true">
                  <svg viewBox="0 0 44 44" aria-hidden="true">
                    <circle className="bg" cx="22" cy="22" r="19" />
                    <circle
                      className="fg"
                      cx="22"
                      cy="22"
                      r="19"
                      strokeDasharray="119.4"
                      strokeDashoffset={119.4 * (1 - progress)}
                    />
                  </svg>
                  <b>
                    {count}/{target}
                  </b>
                </span>
                <span className="ov-commit-body">
                  <b>{item.name}</b>
                  <small>
                    {trailOf(containers, items, item) || "Commitment"}
                  </small>
                </span>
                {item.streak_weeks ? (
                  <span className="ov-streak">
                    <Flame /> {item.streak_weeks} wk
                  </span>
                ) : (
                  <span className="ov-streak">{met ? "Met" : "Open"}</span>
                )}
              </button>
            ))
          ) : (
            <div className="ov-empty">
              <p>No active commitments this week.</p>
              <button type="button" onClick={onAdd}>
                <Plus /> Add an item
              </button>
            </div>
          )}
          <div className="ov-foot">
            <span>Targets reset Monday</span>
            <span>{open ? `${open} open` : "All met"}</span>
          </div>
        </section>

        <section className="ov-panel ov-resume">
          <header className="ov-panel-head">
            <h2>Pick up where you left off</h2>
            <span>Recently updated</span>
          </header>
          {recentItems.length ? (
            recentItems.map((item) => (
              <button
                type="button"
                className="ov-resume-row"
                key={item.id}
                onClick={() => onOpenItem(item.id)}
              >
                <span className="ov-kind" aria-hidden="true">
                  <KindIcon kind={item.kind} />
                </span>
                <span className="ov-resume-body">
                  <b>{item.name}</b>
                  <small>
                    {(trailOf(containers, items, item) ||
                      kindLabel(item.kind)) +
                      " · updated " +
                      relativeDay(item.updated_at, timezone, today)}
                  </small>
                </span>
                <ArrowRight className="ov-arrow" />
              </button>
            ))
          ) : (
            <div className="ov-empty">
              <p>No items have been updated yet.</p>
              {general ? (
                <button
                  type="button"
                  onClick={() => onOpenContainer(general.id)}
                >
                  <ArrowRight /> Open {general.name}
                </button>
              ) : null}
            </div>
          )}
        </section>

        <section className="ov-panel ov-momentum">
          <header className="ov-panel-head">
            <h2>Momentum</h2>
            <span>Tasks completed</span>
          </header>
          {completed ? (
            <>
              <div className="ov-bars">
                {days.map((day) => (
                  <div
                    className={day.today ? "ov-bar-col today" : "ov-bar-col"}
                    key={day.day}
                    title={`${clock(new Date(`${day.day}T12:00:00Z`), "UTC", "en-GB")} · ${day.count}`}
                  >
                    <span className="ov-bar">
                      <i
                        style={{
                          height: day.count
                            ? `${Math.max(
                                8,
                                (day.count /
                                  Math.max(
                                    ...days.map((entry) => entry.count),
                                    1,
                                  )) *
                                  100,
                              )}%`
                            : "2%",
                        }}
                      />
                    </span>
                    <small>{day.label}</small>
                  </div>
                ))}
              </div>
              <div className="ov-foot">
                <span>
                  <b>{completed} tasks</b> completed
                </span>
                <span>Best day · {best.label}</span>
              </div>
            </>
          ) : (
            <div className="ov-empty ov-empty-trail">
              <TrailArt />
              <div>
                <b>No completions yet</b>
                <p>Finish a task and the week's trail starts here.</p>
              </div>
              <button type="button" onClick={onAdd}>
                <Plus /> Add a task
              </button>
            </div>
          )}
        </section>

        <section className="ov-panel ov-calendar" aria-labelledby="ov-month">
          <header className="ov-panel-head">
            <h2 id="ov-month">Month</h2>
            <span>{calendar.label}</span>
          </header>
          <div className="ov-calendar-weekdays" aria-hidden="true">
            {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((day) => (
              <span key={day}>{day.slice(0, 1)}</span>
            ))}
          </div>
          <div className="ov-calendar-grid">
            {calendar.weeks.flat().map((day) => (
              <div
                key={day.day}
                className={[
                  "ov-cal-day",
                  day.inMonth ? "" : "out",
                  day.today ? "today" : "",
                ]
                  .filter(Boolean)
                  .join(" ")}
                title={`${day.label} ${calendar.label}${day.due ? ` · ${day.due} due` : ""}${day.completed ? ` · ${day.completed} completed` : ""}`}
              >
                <b>{day.label}</b>
                <span className="ov-cal-dots" aria-hidden="true">
                  {day.due ? <i className="due" /> : null}
                  {day.completed ? <i className="done" /> : null}
                </span>
              </div>
            ))}
          </div>
        </section>
      </div>
    </>
  );
}
