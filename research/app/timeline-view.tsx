"use client";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Download,
  History,
  Info,
  Plus,
  Save,
} from "lucide-react";
import { displayDate, human, num } from "./common";
import type { Command, TimelineView, Statement, TimelineRecord } from "./timeline";
import { AppraisalForm, StatementForm, PublicationForm } from "./timeline-forms";
import {
  Rail,
  Paper,
  StatementCard,
  HistoryPanel,
  ordered,
  policy,
  eventName,
  type Event,
  type Jump,
} from "./timeline-events";

const endpoint = "/api/v1/timeline";
const sections = ["At this date", "Later changes", "Review history"] as const;
type Section = (typeof sections)[number];
const first = "2019-12-01";
const dateNumber = (d: string) => Date.parse(d) / 86400000;
const dayString = (n: number) => new Date(n * 86400000).toISOString().slice(0, 10);
function link(claim: string, options: Record<string, string> = {}) {
  return "?" + new URLSearchParams({ view: "timeline", claim, ...options });
}
async function request<T = TimelineView>(body: Command, signal?: AbortSignal): Promise<T> {
  const { action, ...values } = body;
  const url =
    action === "view"
      ? endpoint + "?" + new URLSearchParams(values as Record<string, string>)
      : endpoint;
  const response = await fetch(
    url,
    action === "view"
      ? { cache: "no-store", signal }
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
          signal,
        },
  );
  const json = await response.json();
  if (!response.ok) throw Error(json.error || "Unable to read the public record.");
  return json;
}

function DateBar({
  events,
  asOf,
  today,
  jump,
}: {
  events: Event[];
  asOf: string;
  today: string;
  jump: Jump;
}) {
  const days = [...new Set(events.map((e) => e.date))].sort();
  const [draft, setDraft] = useState<{ origin: string; date: string }>();
  const preview = draft?.origin === asOf ? draft.date : asOf;
  const set = (date: string) => setDraft({ origin: asOf, date });
  const valid = preview >= first && preview <= today && preview.length === 10;
  const display = valid ? preview : asOf;
  useEffect(() => {
    setDraft(undefined);
  }, [asOf]);
  const [full, expand] = useState(false);
  const min = full
    ? first
    : dayString(
        Math.max(dateNumber(first), Math.min(dateNumber(asOf), dateNumber(days[0] ?? asOf) - 14)),
      );
  const max = full ? today : [asOf, days.at(-1) ?? asOf].sort()[1];
  const lo = dateNumber(min),
    hi = Math.max(lo + 1, dateNumber(max));
  const position = (d: string) =>
    Math.min(100, Math.max(0, (100 * (dateNumber(d) - lo)) / (hi - lo))) + "%";
  const earlier = days.filter((d) => d < asOf).at(-1),
    later = days.find((d) => d > asOf);
  useEffect(() => {
    if (preview === asOf || preview < first || preview > today || preview.length !== 10) return;
    const timer = setTimeout(() => jump(preview), 180);
    return () => clearTimeout(timer);
  }, [preview, asOf, today, jump]);
  return (
    <section className="tl-time" aria-label="Choose a cutoff">
      <div className="tl-line">
        <div className="tl-day">
          <small>Evidence through</small>
          <strong>{displayDate(display)}</strong>
        </div>
        <div className="tl-step">
          <button
            className="outline"
            aria-label="Previous event"
            disabled={!earlier}
            onClick={() => earlier && jump(earlier)}
          >
            <ChevronLeft size={17} />
          </button>
          <input
            type="date"
            aria-label="Cutoff date"
            min={first}
            max={today}
            value={preview}
            onChange={(e) => set(e.target.value)}
            onBlur={() => {
              if (preview < first || preview > today) set(asOf);
            }}
          />
          <button
            className="outline"
            aria-label="Next event"
            disabled={!later}
            onClick={() => later && jump(later)}
          >
            <ChevronRight size={17} />
          </button>
        </div>
      </div>
      <div className="tl-slider">
        <div className="tl-track" aria-hidden="true">
          <div style={{ width: position(display) }} />
          {days.map((d) => (
            <i key={d} className={d > asOf ? "future" : ""} style={{ left: position(d) }} />
          ))}
        </div>
        <input
          type="range"
          min={lo}
          max={hi}
          value={dateNumber(display)}
          aria-label="Evidence date slider"
          aria-valuetext={displayDate(display)}
          onChange={(e) => set(dayString(+e.target.value))}
        />
      </div>
      <div className="tl-scale">
        <span>{displayDate(min)}</span>
        <button onClick={() => expand(!full)}>{full ? "Fit to events" : "Full date range"}</button>
        <span>{displayDate(max)}</span>
      </div>
    </section>
  );
}

type FormState =
  | { type: "add" }
  | { type: "appraise"; statement: Statement }
  | { type: "date"; source: TimelineView["undated"][number] };
export function Timeline() {
  const [initial] = useState(() => new URLSearchParams(location.search));
  const claim = initial.get("claim") ?? "hcq-mortality";
  const [tab, setTab] = useState<Section>(
    sections.find((s) => s === initial.get("tab")) ?? "At this date",
  );
  const [focus, select] = useState(initial.get("event") ?? "");
  const [target, load] = useState(() =>
    initial.has("uid")
      ? { uid: initial.get("uid")! }
      : initial.has("as_of")
        ? { as_of: initial.get("as_of")! }
        : {},
  );
  const [view, setView] = useState<TimelineView>();
  const [form, setForm] = useState<FormState>();
  const [busy, wait] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [filter, filterBy] = useState("");
  const holder = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const abort = new AbortController();
    setLoading(true);
    setError("");
    request({ action: "view", claim, ...target }, abort.signal)
      .then((result) => {
        if (!abort.signal.aborted) setView(result);
      })
      .catch((e) => {
        if (!abort.signal.aborted) setError(e.message);
      })
      .finally(() => {
        if (!abort.signal.aborted) setLoading(false);
      });
    return () => abort.abort();
  }, [target, claim]);
  // Make a newly visible appraisal reloadable before the browser paints the tab.
  useLayoutEffect(() => {
    if (!view || loading || error) return;
    const params: Record<string, string> = view.saved ? { uid: view.uid } : { as_of: view.report.as_of };
    if (focus) params.event = focus;
    if (tab !== "At this date") params.tab = tab;
    history.replaceState(null, "", link(claim, params));
  }, [view, focus, tab, loading, claim, error]);
  useEffect(() => {
    if (form) holder.current?.scrollIntoView({ block: "start" });
  }, [form]);
  const jump = useCallback((date: string, id = "") => {
    select(id);
    setTab("At this date");
    filterBy("");
    setError("");
    load({ as_of: date });
  }, []);
  async function write(body: Command) {
    if (busy || loading) return false;
    wait(true);
    setError("");
    try {
      if (body.action === "add" || body.action === "date") {
        const result = await request<{ id: string; date: string }>(body);
        jump(result.date, result.id);
      } else {
        const data = await request(body);
        setView(data);
        if (body.action === "appraise") setTab("Review history");
      }
      setForm(undefined);
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      wait(false);
    }
  }
  if (!view)
    return error ? (
      <p className="problem" role="alert">
        {error} <a href="?view=timeline">Open timeline</a>
      </p>
    ) : (
      <p className="sy-wait" role="status">
        Reconstructing public releases…
      </p>
    );
  const { report: r, uid, stale, saved, undated, history: past } = view;
  const asOf = r.as_of;
  const events = ordered([...r.records, ...r.statements]);
  const future = ordered([
    ...view.later,
    ...view.all_statements.filter((s) => s.date > asOf && s.claims.includes(claim)),
  ]);
  const current = events.find((e) => e.id === focus) ?? events.at(-1);
  const statement = current && policy(current) ? current : r.statements.at(-1);
  const focused = current && !policy(current) ? current : null;
  const active = r.records.filter((e) => r.active.includes(e.id));
  const eligible = r.records.filter(
    (e) => r.active.includes(e.id) || !["article", "preprint"].includes(e.kind),
  );
  const available = eligible.map((e) => ({ id: e.id, title: e.title }));
  const total = active.reduce(
    (a, e) => a + (e.result ? e.result.treatment_n + e.result.control_n : 0),
    0,
  );
  const newest = view.appraisals.find((a) => a.statement === statement?.id);
  const options = { claim, as_of: asOf, basis: uid };
  const disabled = busy || stale || loading;
  function edit(choice?: FormState) {
    setForm(choice);
    setError("");
  }
  const handlers = { busy, error, onCancel: () => edit() };
  if (form)
    return (
      <div ref={holder} className="tl-form panel">
        {form.type === "add" ? (
          <StatementForm
            {...handlers}
            statements={view.all_statements}
            claims={view.claims}
            current={claim}
            onSave={(statement) => write({ action: "add", claim, statement })}
          />
        ) : form.type === "appraise" ? (
          <AppraisalForm
            {...handlers}
            statement={form.statement}
            asOf={asOf}
            available={available}
            onSave={(appraisal) =>
              write({ action: "appraise", ...options, statement: form.statement.id, appraisal })
            }
          />
        ) : (
          <PublicationForm
            {...handlers}
            source={form.source}
            onSave={(publication) => write({ action: "date", claim, publication })}
          />
        )}
      </div>
    );
  const showPaper = (e: TimelineRecord, expand = false) => (
    <Paper key={e.id} event={e} records={r.records} active={r.active} jump={jump} expanded={expand} />
  );
  const announcements = r.records.filter(
    (e) => e.kind === "announcement" && !active.some((p) => p.case_id === e.case_id),
  );
  const featured = focused;
  const showStatement = (s: Statement) => (
    <StatementCard
      key={s.id}
      entry={s}
      view={view}
      jump={jump}
      onReview={disabled ? undefined : () => edit({ type: "appraise", statement: s })}
    />
  );
  const other = r.records.filter((e) => e !== featured && ![...active, ...announcements].includes(e));
  return (
    <div className="tl">
      <header className="tl-line tl-header">
        <div>
          <h1>Evidence timeline</h1>
          <p>Reconstruct what was public when a decision was made.</p>
        </div>
        <div className="tl-tools">
          <button className="outline" onClick={() => edit({ type: "add" })} disabled={loading || busy}>
            <Plus size={16} />
            Add statement
          </button>
          {saved ? (
            <a
              className="export"
              download
              href={endpoint + "?" + new URLSearchParams({ claim, uid, download: "1" })}
            >
              <Download size={15} />
              Export JSON
            </a>
          ) : (
            <button
              className="export"
              onClick={() => void write({ action: "save", ...options })}
              disabled={disabled}
            >
              <Save size={15} />
              Save snapshot
            </button>
          )}
        </div>
      </header>
      <div className="panel tl-controls" inert={busy}>
        <div className="tl-question">
          <label>
            Research question
            <select
              value={claim}
              onChange={(e) => location.assign(link(e.target.value, { as_of: asOf }))}
            >
              {view.claims.map((q) => (
                <option key={q.id} value={q.id}>
                  {q.topic} · {q.label}
                </option>
              ))}
            </select>
          </label>
          <p>{r.claim.question}</p>
        </div>
        <DateBar asOf={asOf} today={view.today} events={[...events, ...future]} jump={jump} />
      </div>
      {error && (
        <p role="alert" className="problem">
          {error} <a href={link(claim, { as_of: asOf })}>Reload this date</a>
        </p>
      )}
      {stale && (
        <p className="tl-warning">
          Archived snapshot · The record for this date has changed.{" "}
          <a href={link(claim, { as_of: asOf })}>Open the updated record</a>
        </p>
      )}
      <div className="tl-grid" aria-busy={loading} inert={busy}>
        <Rail events={events} focus={current?.id || ""} jump={jump} />
        <section className="panel tl-body">
          <div className="tl-line tl-tabs">
            <div className="tabs" role="group" aria-label="Timeline sections">
              {sections.map((s) => (
                <button key={s} aria-pressed={tab === s} aria-label={s} onClick={() => setTab(s)}>
                  {s}
                  {s !== "At this date" && (
                    <span>{s === "Later changes" ? future.length : past.length}</span>
                  )}
                </button>
              ))}
            </div>
            <a className="tl-latest" href={"?view=synthesis&claim=" + claim}>
              Current synthesis <ArrowRight size={14} />
            </a>
          </div>
          {tab === "At this date" && (
            <>
              <div className="tl-stats">
                <div>
                  <small>Studies with reports</small>
                  <b>{num(active.length)}</b>
                </div>
                <div>
                  <small>Participants analyzed</small>
                  <b>{total ? num(total) : "—"}</b>
                </div>
                <div>
                  <small>Statements</small>
                  <b>{r.statements.length}</b>
                </div>
                <div>
                  <small>Evidence strength</small>
                  <b>{newest ? human(newest.strength) : "Unassessed"}</b>
                </div>
              </div>
              <p className="tl-context">
                <Info size={15} />
                Selected sources through {displayDate(asOf)}. This collection is incomplete. Evidence
                strength reflects a retrospective appraisal of the selected statement.
              </p>
              {featured && showPaper(featured, true)}
              {statement && (
                <div className="tl-pick">
                  <label>
                    Institutional statement
                    <select
                      aria-label="Institutional statement"
                      value={statement.id}
                      onChange={(e) => select(e.target.value)}
                    >
                      {[...r.statements].reverse().map((s) => (
                        <option value={s.id} key={s.id}>
                          {s.date} · {eventName(s)}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
              )}
              {statement && showStatement(statement)}
              {!statement && <p className="tl-empty">No linked institutional statement by this date.</p>}
              {(!featured || [...active, ...announcements].some((e) => e !== featured)) && (
                <div className="tl-divider">
                  <h3>{featured ? "Other study evidence" : "Study evidence"}</h3>
                  <span>{displayDate(asOf)}</span>
                </div>
              )}
              {[...active, ...announcements].filter((e) => e !== featured).map((e) => showPaper(e))}
              {!active.length && (
                <p className="tl-empty">
                  No eligible study report in this collection at the cutoff. The literature search is
                  incomplete.
                </p>
              )}
              {!!other.length && (
                <details className="tl-past">
                  <summary>Other releases and earlier editions · {other.length}</summary>
                  {[...other].reverse().map((e) => showPaper(e))}
                </details>
              )}
              {!!undated.length && !stale && (
                <section className="tl-section">
                  <h3>Outside the dated record</h3>
                  {undated.map((d) => (
                    <div className="tl-history" key={d.id}>
                      <strong>{d.title}</strong>
                      <p>{d.reason}</p>
                      {d.can_date && (
                        <button className="outline" onClick={() => edit({ type: "date", source: d })}>
                          Verify release date
                        </button>
                      )}
                    </div>
                  ))}
                </section>
              )}
            </>
          )}
          {tab === "Later changes" && (
            <section className="tl-after">
              <div className="tl-section">
                <h3>After {displayDate(asOf)}</h3>
                <p className="tl-muted">
                  These later releases are outside the snapshot. Compare subsequent findings, notices and
                  changes in recommendations with the earlier record.
                </p>
                {statement && view.later.length > 0 && (
                  <div className="tl-change">
                    <p>
                      Revisit the {statement.institution} statement of {displayDate(statement.date)}{" "}
                      using the research available through {displayDate(view.later.at(-1)!.date)}.
                    </p>
                    <button
                      className="action"
                      onClick={() => jump(view.later.at(-1)!.date, statement.id)}
                    >
                      Compare with later research <ArrowRight size={14} />
                    </button>
                  </div>
                )}
                <select
                  aria-label="Filter later events"
                  value={filter}
                  onChange={(e) => filterBy(e.target.value)}
                >
                  <option value="">All later events</option>
                  <option value="study">Research only</option>
                  <option value="statement">Statements only</option>
                </select>
              </div>
              {future
                .filter((e) => !filter || policy(e) === (filter === "statement"))
                .map((e) =>
                  policy(e) ? (
                    <StatementCard key={e.id} entry={e} view={view} jump={jump} later />
                  ) : (
                    <Paper
                      key={e.id}
                      event={e}
                      active={[]}
                      records={[...r.records, ...view.later].filter((d) => d.date <= e.date)}
                      jump={jump}
                      later
                    />
                  ),
                )}
              {!future.some((e) => !filter || policy(e) === (filter === "statement")) && (
                <p className="tl-empty">No matching later events in this collection.</p>
              )}
            </section>
          )}
          {tab === "Review history" && (
            <HistoryPanel
              view={view}
              open={(uid) => {
                load({ uid });
                select("");
                setTab("At this date");
              }}
            />
          )}
          <footer>
            <details>
              <summary>
                <History size={15} /> {saved ? "Saved snapshot" : "Snapshot preview"} ·{" "}
                {displayDate(asOf)}
              </summary>
              <code>{uid}</code>
              <p>
                SHA-256 · rules v{r.version}. One edition per study. Later changes are excluded. External
                pages may now contain revisions. Same-day events have no assumed order.
              </p>
              <p>
                CI means confidence interval. CrI means credible interval. Differences marked pp use
                percentage points. Values come from the selected editions.
              </p>
            </details>
            <a href="?view=methods">
              Review methods <ChevronRight size={14} />
            </a>
          </footer>
        </section>
      </div>
    </div>
  );
}
