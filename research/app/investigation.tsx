import { useState, useEffect } from "react";
import { corpus } from "./client";
import type { Summary } from "./corpus";
import {
  Bookmark,
  Check,
  ChevronRight,
  Link2,
  FileText,
  BookOpen,
  ClipboardCheck,
  Info,
  ArrowRight,
  BarChart3,
  ListChecks,
  BookMarked,
} from "lucide-react";
import type { Case, Report, Source, Result } from "./contract";
import { External, Status, num, human, displayDate, version } from "./common";

const tabs = { Overview: BarChart3, Sources: BookOpen, Checks: ListChecks };
export type Tab = keyof typeof tabs;
type InvestigationProps = {
  item: Case;
  report: Report;
  saved: boolean;
  save: () => void;
  tab: Tab;
  changeTab: (tab: Tab) => void;
  open: (id: string) => void;
};
function source(item: Case, r: Result) {
  return item.sources.find((s) => s.id === r.document_id)!;
}

export default function Investigation({
  item,
  report,
  saved,
  save,
  tab,
  changeTab,
  open,
}: InvestigationProps) {
  const [copied, setCopied] = useState(false);
  const [fallback, setFallback] = useState<{ tab: Tab; url: string } | null>(null);
  const { study, sources, comparison, claim } = item;
  const related = report.cases.filter((c) => c.id !== item.id && c.claim.id === claim.id);
  async function share() {
    const url = new URL(location.pathname, location.origin);
    url.searchParams.set("case", item.id);
    url.searchParams.set("tab", tab);
    try {
      await navigator.clipboard.writeText(url.href);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setFallback({ tab, url: url.href });
    }
  }
  return (
    <article className="panel paper" aria-label={study.name + " case"}>
      <div className="intro">
        <div className="between">
          <div className="eyebrow">
            {study.name}
            <Status state={item.state} />
          </div>
          <div className="icons">
            <button
              className="iconbtn"
              title="Copy case link"
              aria-label="Copy case link"
              onClick={share}
            >
              {copied ? <Check /> : <Link2 />}
            </button>
            <button
              className="iconbtn"
              title={saved ? "Remove bookmark" : "Save case"}
              aria-label="Save case"
              aria-pressed={saved}
              onClick={save}
            >
              <Bookmark fill={saved ? "currentColor" : "none"} />
            </button>
          </div>
        </div>
        {copied && (
          <span role="status" className="toast">
            Link copied
          </span>
        )}
        {fallback?.tab === tab && (
          <input
            className="copy"
            aria-label="Case link"
            value={fallback.url}
            onFocus={(e) => e.target.select()}
            readOnly
          />
        )}
        <h2>{item.title}</h2>
        <p>{item.summary}</p>
        <div className="meta intro-meta">
          <span>{comparison.label}</span>
          <a href={"?view=synthesis&claim=" + claim.id + "&study=" + item.id}>
            Synthesis <ArrowRight size={14} />
          </a>
          <a href={"?view=timeline&claim=" + claim.id}>
            Timeline <ArrowRight size={14} />
          </a>
          {study.registry_id && (
            <External url={"https://clinicaltrials.gov/study/" + study.registry_id}>
              {study.registry_id}
            </External>
          )}
        </div>
      </div>
      <div className="tabs" role="group" aria-label="Case sections">
        {(Object.keys(tabs) as Tab[]).map((name) => {
          const Icon = tabs[name];
          return (
            <button key={name} onClick={() => changeTab(name)} aria-pressed={tab === name}>
              <Icon size={16} />
              {name}
              {name === "Sources" && <span>{sources.length}</span>}
            </button>
          );
        })}
      </div>
      <div className="body">
        {tab === "Overview" && (
          <>
            {item.results.length === 2 ? (
              <Revision item={item} />
            ) : item.results.length === 1 ? (
              <Single item={item} result={item.results[0]} />
            ) : (
              <SourceTrail item={item} compact />
            )}
            <section className="interpretation">
              <Info size={18} />
              <div>
                <h3>Reviewer note</h3>
                <p>{item.explanation}</p>
              </div>
            </section>
            <div className="between foot">
              <span className="meta">
                <BookMarked size={15} /> Curated benchmark
              </span>
              <button className="action" onClick={() => changeTab("Sources")}>
                Inspect sources <ArrowRight size={15} />
              </button>
            </div>
          </>
        )}
        {tab === "Sources" && <SourceTrail item={item} />}
        {tab === "Checks" && <Checks item={item} report={report} />}
        {tab !== "Overview" && (
          <section className="context">
            <h3>Study question</h3>
            <p>{claim.question}</p>
            <dl>
              {[
                ["Design", study.design],
                ["Population", study.population],
                ["Outcome", claim.outcome],
                ["Follow-up", claim.horizon],
                ["Endpoint", human(comparison.endpoint_role)],
              ].map(([key, value]) => (
                <div key={key}>
                  <dt>{key}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
            {related.map((c) => (
              <button key={c.id} className="action" onClick={() => open(c.id)}>
                Same question · {c.study.name} <ChevronRight size={16} />
              </button>
            ))}
          </section>
        )}
      </div>
    </article>
  );
}

function Revision({ item }: { item: Case }) {
  const [first, last] = item.results;
  const counts = item.rule === "CORRECTION";
  const rows = item.results.map((r) => {
    const doc = source(item, r);
    const total = counts ? r.treatment_n + r.control_n : r.treatment_events! + r.control_events!;
    return { label: version(doc), total, date: displayDate(r.cutoff ?? doc.published_on) };
  });
  const max = Math.max(...rows.map((r) => r.total));
  const diff = rows[1].total - rows[0].total;
  const metric = counts ? "Participants analyzed" : "Deaths by data cutoff";
  return (
    <>
      <section className="comparison">
        <div className="between">
          <h3>{metric}</h3>
          <span className="delta">
            {diff > 0 ? "+" : ""}
            {num(diff)} {counts ? "participants" : "deaths"}
          </span>
        </div>
        <div className="bars">
          {rows.map((r, i) => (
            <div className="barrow" key={r.label}>
              <div>
                {r.label}
                <small>{r.date}</small>
              </div>
              <div className="track" aria-hidden="true">
                <div className="fill" style={{ width: (max ? (r.total / max) * 100 : 0) + "%" }} />
              </div>
              <strong>{num(r.total)}</strong>
            </div>
          ))}
        </div>
      </section>
      <table className="figures">
        <caption>
          {item.claim.outcome} · {item.claim.horizon}
        </caption>
        <thead>
          <tr>
            <th>Reported values</th>
            {rows.map((row) => (
              <th key={row.label}>{row.label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr>
            <th>{counts ? "Treatment arm" : "Treatment deaths"}</th>
            {[first, last].map((r) => (
              <td key={r.id}>{num(counts ? r.treatment_n : r.treatment_events!)}</td>
            ))}
          </tr>
          <tr>
            <th>{counts ? "Control arm" : "Control deaths"}</th>
            {[first, last].map((r) => (
              <td key={r.id}>{num(counts ? r.control_n : r.control_events!)}</td>
            ))}
          </tr>
          <tr>
            <th>{human(first.measure)}</th>
            {[first, last].map((r) => (
              <td key={r.id}>{r.estimate?.toFixed(2) ?? "—"}</td>
            ))}
          </tr>
          <tr>
            <th>95% {first.interval} interval</th>
            {[first, last].map((r) => (
              <td key={r.id}>{bounds(r)}</td>
            ))}
          </tr>
        </tbody>
      </table>
    </>
  );
}

function bounds(r: Result) {
  if (r.high === null || r.low === null) return "—";
  return r.low.toFixed(2) + " to " + r.high.toFixed(2);
}

function Single({ item, result: r }: { item: Case; result: Result }) {
  const diff = r.measure === "risk_difference";
  const unit = diff ? " percentage points" : "";
  return (
    <>
      <h3>
        {item.claim.outcome} · {item.claim.horizon}
      </h3>
      <p>{item.study.population}</p>
      <table className="figures">
        <thead>
          <tr>
            <th>Reported values</th>
            <th>Treatment</th>
            <th>Control</th>
          </tr>
        </thead>
        <tbody>
          {r.randomized_treatment_n !== null && (
            <tr>
              <th>Randomized</th>
              <td>{r.randomized_treatment_n}</td>
              <td>{r.randomized_control_n}</td>
            </tr>
          )}
          <tr>
            <th>Analyzed</th>
            <td>{r.treatment_n}</td>
            <td>{r.control_n}</td>
          </tr>
          <tr>
            <th>Events</th>
            <td>{r.treatment_events ?? "—"}</td>
            <td>{r.control_events ?? "—"}</td>
          </tr>
          <tr>
            <th>Reported share</th>
            {[r.treatment_pct, r.control_pct].map((n, i) => (
              <td key={i}>{pct(n)}</td>
            ))}
          </tr>
        </tbody>
      </table>
      {r.estimate !== null && (
        <div className="measure">
          <b>
            {r.measure === "odds_ratio" ? "Adjusted odds ratio" : human(r.measure)} · {r.estimate}
            {unit}
          </b>
          {r.interval && (
            <p>
              95% {r.interval} interval · {bounds(r)}
              {unit}
            </p>
          )}
        </div>
      )}
    </>
  );
}

function SourceTrail({ item, compact = false }: { item: Case; compact?: boolean }) {
  const [collected, setCollected] = useState<Summary[]>([]);
  useEffect(() => {
    // This optional cross-link never changes the curated evidence or its coverage.
    if (compact) return;
    const controller = new AbortController();
    corpus
      .list(controller.signal)
      .then((result) => setCollected(result.items))
      .catch(() => setCollected([]));
    return () => controller.abort();
  }, [compact]);
  const registration = collected.find((r) => r.id === item.study.registry_id);
  return (
    <section className="trail">
      <h3>{compact ? "Publication history" : "Source trail"}</h3>
      {!compact && (
        <p>
          Version dates and coverage reflect the material used in this case. Source descriptions are
          paraphrased.
        </p>
      )}
      {registration && (
        <a className="archive-link" href={"?view=library&source=" + registration.id}>
          Open saved trial registration <ChevronRight size={14} />
        </a>
      )}
      {item.sources.map((s: Source) => (
        <div className="source" key={s.id}>
          <span className="symbol">
            <FileText size={17} />
          </span>
          <div>
            <small>
              {displayDate(s.published_on)} · {s.venue} · {human(s.status)}
            </small>
            <h3>
              <External url={s.url}>{s.title}</External>
            </h3>
            {item.evidence
              .filter((e) => e.document_id === s.id)
              .map((e, i) => (
                <div key={i}>
                  <strong>{e.locator}</strong>
                  <p>{e.detail}</p>
                </div>
              ))}
            {!compact && (
              <div className="meta">
                Reviewed material · {human(s.coverage)}
                {s.doi && <div>DOI {s.doi}</div>}
                {s.doi &&
                  collected
                    .filter((d) => d.doi.toLowerCase() === s.doi?.toLowerCase())
                    .map((d) => (
                      <a key={d.id} className="archive-link" href={"?view=library&source=" + d.id}>
                        Current library record · {human(d.coverage)} <ChevronRight size={14} />
                      </a>
                    ))}
              </div>
            )}
          </div>
        </div>
      ))}
    </section>
  );
}
function pct(n: number | null) {
  return n === null ? "—" : n.toFixed(1) + "%";
}
function Checks({ item, report }: { item: Case; report: Report }) {
  const method = report.methods.find((m) => m.id === item.rule)!;
  return (
    <section className="checks">
      <div className="between">
        <h3>{method.name}</h3>
        <small>Rule v{report.ruleset}</small>
      </div>
      <p>{method.description}</p>
      {item.results.length === 0 && <p>No numerical check applies to this retraction notice.</p>}
      {item.results.map((r) => {
        const s = source(item, r);
        return (
          <div key={r.id} className="checkblock">
            <h3>
              <ClipboardCheck size={17} />
              {version(s)} · {displayDate(s.published_on)}
            </h3>
            <External url={s.url}>{r.locator}</External>
            <p>{r.notes}</p>
            <strong>
              {num(r.treatment_n)} treatment + {num(r.control_n)} control ={" "}
              {num(r.treatment_n + r.control_n)} participants
            </strong>
            {r.treatment_events === null ? (
              <p>
                Event percentages unassessed. Group sizes alone cannot reproduce a time-to-event model.
              </p>
            ) : (
              <table className="figures">
                <thead>
                  <tr>
                    <th>Arm</th>
                    <th>Published</th>
                    <th>Computed</th>
                    <th>Result</th>
                  </tr>
                </thead>
                <tbody>
                  {r.checks.map((check) => (
                    <tr key={check.arm}>
                      <th>
                        {human(check.arm)}
                        <small>
                          {r[`${check.arm}_events`]} / {r[`${check.arm}_n`]}
                        </small>
                      </th>
                      <td>{pct(r[`${check.arm}_pct`])}</td>
                      <td>{pct(check.computed)}</td>
                      <td>{human(check.state)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        );
      })}
      {item.results.some((r) => r.treatment_events !== null) && (
        <p>
          Percentages use analyzed counts and round to the nearest tenth, with halves rounded up.
          Estimates and intervals are transcribed.
        </p>
      )}
    </section>
  );
}
