import {
  ArrowRight,
  BookOpen,
  ChevronRight,
  Landmark,
  MessageSquarePlus,
  Newspaper,
  ScrollText,
  TriangleAlert,
} from "lucide-react";
import { displayDate, External, human, num } from "./common";
import type { Statement, TimelineRecord, TimelineView } from "./timeline";
import { useState, useRef, useEffect } from "react";

export type Event = TimelineRecord | Statement;
export type Jump = (date: string, id?: string) => void;
export const kinds = {
  regulatory: "Regulatory action",
  trial: "Trial decision",
  recommendation: "Recommendation",
  statement: "Public statement",
  announcement: "Announcement",
  concern: "Editorial review",
  erratum: "Erratum",
  correction: "Correction",
  retraction: "Retraction",
  article: "Journal article",
  preprint: "Preprint",
};
export const policy = (e: Event): e is Statement => "institution" in e;
export const ordered = (events: Event[]) =>
  [...events].sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id));
export function title(r: TimelineRecord) {
  return (
    r.study +
    " · " +
    (r.replaces && r.kind === "article" && r.title.toLowerCase().includes("corrected edition")
      ? "Corrected article"
      : kinds[r.kind])
  );
}
export function eventName(e: Event) {
  return policy(e) ? e.institution + " · " + e.title : title(e);
}
export function Badge({ event: e }: { event: Event }) {
  const Icon = policy(e)
    ? Landmark
    : e.kind === "article" || e.kind === "preprint"
      ? BookOpen
      : e.kind === "announcement"
        ? Newspaper
        : TriangleAlert;
  return (
    <span className={"tl-badge tl-" + e.kind}>
      <Icon size={14} />
      {policy(e) ? e.institution + " · " : ""}
      {kinds[e.kind]}
    </span>
  );
}
export function Rail({ events, focus, jump }: { events: Event[]; focus: string; jump: Jump }) {
  const [filter, set] = useState("All");
  const rail = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const panel = rail.current;
    const target = panel?.querySelector<HTMLElement>("[aria-current]");
    if (panel) {
      panel.scrollTop = target
        ? target.getBoundingClientRect().top - panel.getBoundingClientRect().top + panel.scrollTop
        : 0;
      panel.scrollLeft = target
        ? target.getBoundingClientRect().left - panel.getBoundingClientRect().left + panel.scrollLeft
        : 0;
    }
  }, [focus, filter]);
  const list = events
    .filter((e) => filter === "All" || (filter === "Statements") === policy(e))
    .reverse();
  return (
    <aside className="panel tl-rail" aria-label="Public record">
      <div className="tl-rail-top">
        <h3>Public record</h3>
        <span>{events.length} events</span>
      </div>
      <div className="tl-segments" role="group" aria-label="Filter timeline">
        {["All", "Research", "Statements"].map((label) => (
          <button type="button" aria-pressed={filter === label} onClick={() => set(label)} key={label}>
            {label}
          </button>
        ))}
      </div>
      <div className="tl-scroll" ref={rail}>
        {list.map((e) => (
          <button
            type="button"
            key={e.id}
            aria-current={e.id === focus ? "true" : undefined}
            onClick={() => jump(e.date, e.id)}
            className={"tl-marker " + (policy(e) ? "policy" : "research")}
          >
            <small>
              {displayDate(e.date)} · {policy(e) ? e.institution : e.venue}
            </small>
            <strong>{policy(e) ? e.title : title(e)}</strong>
          </button>
        ))}
        {!list.length && <p>No matching entries by this date.</p>}
      </div>
    </aside>
  );
}
function Count({ record: r }: { record: TimelineRecord }) {
  const v = r.result;
  if (!v) return null;
  const pp = v.measure === "risk_difference";
  const fmt = (n: number) => n.toFixed(pp ? 1 : 2).replace("-", "−");
  return (
    <div className="tl-numbers">
      <div>
        <small>Analyzed</small>
        <strong>{num(v.treatment_n + v.control_n)}</strong>
      </div>
      <div>
        <small>Treatment</small>
        <strong>
          {v.treatment_events !== null ? num(v.treatment_events) + " / " : ""}
          {num(v.treatment_n)}
        </strong>
      </div>
      <div>
        <small>Control</small>
        <strong>
          {v.control_events !== null ? num(v.control_events) + " / " : ""}
          {num(v.control_n)}
        </strong>
      </div>
      {v.estimate !== null && v.low !== null && v.high !== null && (
        <div>
          <small>
            {human(v.measure)}
            {pp ? " (pp)" : ""} · 95% {v.interval === "credible" ? "CrI" : "CI"}
          </small>
          <strong>
            {fmt(v.estimate)}{" "}
            <span>
              [{fmt(v.low)}, {fmt(v.high)}]
            </span>
          </strong>
        </div>
      )}
    </div>
  );
}
export function Paper({
  event: r,
  records,
  active,
  jump,
  expanded = false,
  later = false,
}: {
  event: TimelineRecord;
  records: TimelineRecord[];
  active: string[];
  jump: Jump;
  expanded?: boolean;
  later?: boolean;
}) {
  const old = records.find((e) => e.id === (r.replaces ?? r.applies_to));
  const next = records.find(
    (e) => e.replaces === r.id || (e.kind === "retraction" && e.applies_to === r.id),
  );
  const replaced = !!old && !!r.replaces;
  const inactive = !later && !active.includes(r.id) && ["article", "preprint"].includes(r.kind);
  const flags = records.filter((e) => e.applies_to === r.id && ["concern", "erratum"].includes(e.kind));
  return (
    <article className="tl-record" data-source={r.id}>
      <div className="tl-line">
        <Badge event={r} />
        <span>
          {r.venue} · {displayDate(r.date)}
        </span>
      </div>
      <h3>
        {r.study} <span>· {r.title}</span>
      </h3>
      {inactive && (
        <p className="tl-warning">
          {next?.kind === "retraction"
            ? "Retracted by this date."
            : next
              ? "Replaced by a later edition."
              : "Edition unresolved."}{" "}
          Excluded from the study count.
        </p>
      )}
      {flags.length > 0 && (
        <p className="tl-warning">
          Check editorial history.{" "}
          {flags.map((f) => (
            <button className="tl-inline" key={f.id} onClick={() => jump(f.date, f.id)}>
              {f.venue} · {displayDate(f.date)}
            </button>
          ))}
        </p>
      )}
      {r.kind === "announcement" && (
        <p className="tl-muted">Preliminary communication · counted separately from study reports</p>
      )}
      {r.result && (
        <p className="tl-muted">
          {r.design} · {human(r.role)} outcome
        </p>
      )}
      <Count record={r} />
      {replaced && (
        <div className="tl-change">
          Replaces the{" "}
          <button onClick={() => jump(old.date, old.id)}>
            {displayDate(old.date)} {kinds[old.kind].toLowerCase()}
          </button>{" "}
          from the same study.
          {old.result && r.result && (
            <span>
              {" "}
              {old.result.treatment_events !== null && r.result.treatment_events !== null ? (
                <>
                  Events in treatment and control changed from {num(old.result.treatment_events)} and{" "}
                  {num(old.result.control_events!)} to {num(r.result.treatment_events)} and{" "}
                  {num(r.result.control_events!)}.
                </>
              ) : (
                <>
                  Analyzed participants {num(old.result.treatment_n + old.result.control_n)} →{" "}
                  {num(r.result.treatment_n + r.result.control_n)}.
                </>
              )}
            </span>
          )}
        </div>
      )}
      {r.applies_to && old && (
        <p>
          Concerns the{" "}
          <button className="tl-inline" onClick={() => jump(old.date, old.id)}>
            {displayDate(old.date)} report
          </button>
          .
        </p>
      )}
      <p>{r.note}</p>
      {!r.result && ["article", "preprint"].includes(r.kind) && (
        <p className="tl-muted">Publication recorded. No numerical result extracted for this edition.</p>
      )}
      <details key={r.id + String(expanded)} open={expanded}>
        <summary>Source and date evidence</summary>
        <p>
          <External url={r.date_url}>Release record</External> · {r.locator}
        </p>
        {r.result && (
          <>
            <p>{r.result.notes}</p>
            <p>
              <External url={r.url}>Report</External> · {r.result.locator}
            </p>
            {r.result.cutoff && <p>Analysis cutoff · {displayDate(r.result.cutoff)}</p>}
          </>
        )}
        {r.pin ? (
          <a href={"?view=library&source=" + r.pin.id + "&v=" + r.pin.revision}>
            Captured edition · PMID {r.pin.id} · v{r.pin.revision} <ChevronRight size={14} />
          </a>
        ) : (
          <a href={"?case=" + r.case_id + "&tab=Sources"}>
            Current source trail <ChevronRight size={14} />
          </a>
        )}
      </details>
      {later && (
        <button className="action" onClick={() => jump(r.date, r.id)}>
          Inspect this date <ArrowRight size={14} />
        </button>
      )}
    </article>
  );
}
export function StatementCard({
  entry: s,
  view,
  jump,
  onReview,
  later = false,
}: {
  entry: Statement;
  view: TimelineView;
  jump: Jump;
  onReview?: () => void;
  later?: boolean;
}) {
  const prev = (later ? view.all_statements : view.report.statements).find((x) => x.id === s.previous);
  const reviews = view.appraisals.filter((a) => a.statement === s.id);
  return (
    <article className="tl-record tl-institution" data-statement={s.id}>
      <div className="tl-line">
        <Badge event={s} />
        <span>{displayDate(s.date)}</span>
      </div>
      <h3>{s.title}</h3>
      <p>{s.summary}</p>
      <p>
        <b>Scope</b> · {s.scope}
      </p>
      {prev && (
        <div className="tl-change">
          Previous in this series ·{" "}
          <button onClick={() => jump(prev.date, prev.id)}>
            {displayDate(prev.date)} · {prev.title}
          </button>
          <p>{prev.summary}</p>
        </div>
      )}
      {s.reviewer && <p className="tl-muted">Recorded by {s.reviewer} · reviewer-entered source</p>}
      <p className="tl-muted">
        <External url={s.url}>Original source</External> · {s.locator}
      </p>
      <div className="tl-links">
        {onReview && (
          <button className="outline" onClick={onReview}>
            <MessageSquarePlus size={15} />
            Appraise statement
          </button>
        )}
        {(later || s.date !== view.report.as_of) && (
          <button className="action" onClick={() => jump(s.date, s.id)}>
            View at issue <ArrowRight size={14} />
          </button>
        )}
        {reviews.length > 0 && (
          <span className="tl-muted">
            {human(reviews[0].fit)} · {human(reviews[0].strength)} strength
          </span>
        )}
      </div>
    </article>
  );
}

export function HistoryPanel({ view, open }: { view: TimelineView; open: (uid: string) => void }) {
  return (
    <section className="tl-section">
      <h3>Saved snapshots</h3>
      <p className="tl-muted">
        Reviewers assess the selected evidence retrospectively. Each entry belongs to one exact snapshot.
        Names are self-reported.
      </p>
      {!view.history.length && (
        <p>No saved dates yet. Save a snapshot or appraise a statement to start a history.</p>
      )}
      {view.history.map((item) => (
        <div className="tl-history" key={item.uid}>
          <div className="tl-line">
            <strong>{displayDate(item.as_of)}</strong>
            <button className="action" onClick={() => open(item.uid)}>
              {item.uid === view.uid ? "View this snapshot" : "Open snapshot"} <ArrowRight size={14} />
            </button>
          </div>
          <small>
            Saved {displayDate(item.saved)} · {item.uid.slice(0, 12)}
          </small>
          {item.appraisals.map((a) => (
            <div className="tl-assessment" key={a.id}>
              <h4>
                <ScrollText size={16} />{" "}
                {view.all_statements.find((s) => s.id === a.statement)?.title ?? a.statement}
              </h4>
              <p>
                {human(a.fit)} · Evidence strength {human(a.strength).toLowerCase()}
              </p>
              <p>{a.reason}</p>
              <p>
                <b>Counterpoint</b> · {a.counterpoint}
              </p>
              {a.sources.length > 0 && (
                <p>
                  Sources ·{" "}
                  {a.sources
                    .map(
                      (id) =>
                        [...view.report.records, ...view.later].find((e) => e.id === id)?.title ?? id,
                    )
                    .join(" · ")}
                </p>
              )}
              <small>
                {a.reviewer} · recorded {displayDate(a.created)}
              </small>
            </div>
          ))}
        </div>
      ))}
    </section>
  );
}
