"use client";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  BookOpen,
  CalendarDays,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  CircleDashed,
  ClipboardList,
  Download,
  FileText,
  FolderOpen,
  LoaderCircle,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import { displayDate } from "./common";
import type { Report } from "./contract";
import type { ProtocolIndex, ProtocolView, Finding, Command, Decision, Plan } from "./protocol";
import { api, pairURL, fetchReview, version, fileURL } from "./protocol-client";
import { Editions, Documents, Changes, Registered } from "./protocol-records";
import { labels, Flags } from "./source-ui";
import { corpus } from "./client";

const tabs = ["Checks", "Outcomes", "Changes", "Documents"] as const;
type Tab = (typeof tabs)[number];
type Pair = ProtocolIndex["items"][number];
const states = {
  review: ["Needs review", CircleAlert],
  aligned: ["Aligned", CircleCheck],
  documented: ["Documented", BookOpen],
  unclear: ["Unclear", CircleDashed],
} as const;
const topic = {
  outcome: "Outcome",
  population: "Analysis population",
  exclusions: "Exclusions",
  masking: "Masking",
};
const choices = { confirm: "Confirm observation", dismiss: "Dismiss", defer: "Defer" };
const base = "?view=protocols";
function keepVisible(button: HTMLElement | null) {
  const rail = button?.parentElement;
  if (!button || !rail || rail.scrollWidth <= rail.clientWidth) return;
  const left = button.getBoundingClientRect().left - rail.getBoundingClientRect().left;
  if (left < 0 || left + button.offsetWidth > rail.clientWidth)
    rail.scrollLeft += left + (button.offsetWidth - rail.clientWidth) / 2;
}
function useRailSelection<T extends HTMLElement>(selection: unknown, context: string) {
  const ref = useRef<T>(null);
  useEffect(() => {
    const reveal = () => keepVisible(ref.current);
    reveal();
    window.addEventListener("resize", reveal);
    return () => window.removeEventListener("resize", reveal);
  }, [selection, context]);
  return ref;
}
function url(pair: Pair, uid?: string | null) {
  return base + "&" + pairURL(pair.paper.id, pair.trial.id, uid);
}
function Badge({ state }: { state: Finding["state"] }) {
  const [title, Icon] = states[state];
  return (
    <span className={"protocol-badge " + state}>
      <Icon size={14} />
      {title}
    </span>
  );
}
function name(pair: Pair, report: Report) {
  const study = report.cases.find((c) => c.study.registry_id === pair.trial.id);
  return study?.study.name || pair.trial.id;
}

export function Protocols({ report }: { report: Report }) {
  const [index, setIndex] = useState<ProtocolIndex>();
  const [q, setQ] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [params] = useState(() => new URLSearchParams(location.search));
  useEffect(() => {
    const c = new AbortController();
    fetchReview<ProtocolIndex>("", c.signal)
      .then(setIndex)
      .catch((e) => {
        if (!c.signal.aborted) setError(e.message);
      });
    return () => c.abort();
  }, []);
  async function collect(nct: string) {
    setBusy(nct);
    setError("");
    try {
      await corpus.collect(nct);
      location.assign(base + "&nct=" + nct);
    } catch (e) {
      setError((e as Error).message);
      setBusy("");
    }
  }
  const pmid = params.get("pmid"),
    nct = params.get("nct");
  const pair = index?.items.find((i) => (!pmid || i.paper.id === pmid) && (!nct || i.trial.id === nct));
  const selectedPair = useRailSelection<HTMLAnchorElement>(pair, q);
  const pairs =
    index?.items.filter((i) =>
      [i.paper.title, i.paper.id, i.trial.id, i.trial.title, name(i, report)]
        .join(" ")
        .toLowerCase()
        .includes(q.trim().toLowerCase()),
    ) ?? [];
  return (
    <section className="protocols">
      {error && (
        <p role="alert" className="problem">
          {error}
        </p>
      )}
      {!index && !error && <p role="status">Finding linked registrations…</p>}
      {index && (
        <>
          <div className="pr-mast between">
            <div>
              <h1>Protocol review</h1>
              <p>Compare a trial registration with the published methods and outcomes.</p>
            </div>
            <a className="action" href="?view=library">
              <FolderOpen size={16} />
              Source library
            </a>
          </div>
          <div className="pr-layout">
            <aside className="pr-rail">
              <div className="between">
                <b>Linked reports</b>
                <small>{index.items.length}</small>
              </div>
              <label className="search">
                <Search size={16} />
                <input
                  aria-label="Search linked reports"
                  placeholder="Trial, PMID or title…"
                  type="search"
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                />
              </label>
              <div className="pr-links">
                {pairs.map((i) => (
                  <a
                    key={i.paper.id + i.trial.id}
                    href={url(i)}
                    aria-current={pair === i ? "page" : undefined}
                    ref={pair === i ? selectedPair : undefined}
                  >
                    <div className="between">
                      <b>{name(i, report)}</b>
                      <ChevronRight size={15} />
                    </div>
                    <span>{i.paper.title}</span>
                    <small>
                      {i.trial.id} · {labels[i.paper.coverage]}
                    </small>
                  </a>
                ))}
                {!pairs.length && <p>{q ? "No matching reports." : "No linked reports yet."}</p>}
              </div>
              <details>
                <summary>How reports are linked</summary>
                <p>
                  These are candidate pairs from trial IDs in article text or a registry results
                  citation. Verify the arm and population. A shared ID can cover multiple comparisons.
                </p>
                <small>
                  {index.trials} registrations · {index.sources} sources
                </small>
              </details>
              {index.missing.map(({ paper, nct }) => (
                <div key={paper.id + nct} className="pr-gap">
                  <small>PMID {paper.id} mentions</small>
                  <button className="action" disabled={!!busy} onClick={() => collect(nct)}>
                    {busy === nct ? "Importing…" : "Import " + nct}
                  </button>
                </div>
              ))}
            </aside>
            {pair ? (
              <Workspace pair={pair} params={params} report={report} />
            ) : (
              <div className="panel before-run">
                <ClipboardList size={28} />
                <h2>{pmid || nct ? "No matching linked pair" : "Link an article and registration"}</h2>
                <p>
                  Collect both the publication and the trial record in the source library. An NCT
                  identifier in the article or a registry results link connects them.
                </p>
                <a href="?view=library">Open source library</a>
              </div>
            )}
          </div>
        </>
      )}
    </section>
  );
}

function Workspace({ pair, params, report }: { pair: Pair; params: URLSearchParams; report: Report }) {
  const pmid = pair.paper.id,
    nct = pair.trial.id;
  const [data, setData] = useState<ProtocolView>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [editing, setEditing] = useState(false);
  const [tab, setTab] = useState<Tab>(tabs.find((t) => t === params.get("tab")) ?? "Checks");
  const [pos, setPos] = useState(Number(params.get("check")) || 1);
  const [page, setPage] = useState({ filename: "", page: 1 });
  const alive = useRef(false);
  const selectedCheck = useRailSelection<HTMLButtonElement>(data?.report?.checks[pos - 1], tab);
  useEffect(() => {
    alive.current = true;
    const ctl = new AbortController();
    fetchReview<ProtocolView>(pairURL(pmid, nct, params.get("uid")), ctl.signal)
      .then((d) => {
        setData(d);
        setEditing(!d.report);
      })
      .catch((e) => {
        if (!ctl.signal.aborted) setError(e.message);
      });
    return () => {
      alive.current = false;
      ctl.abort();
    };
  }, [pmid, nct, params]);
  useEffect(() => {
    if (!data) return;
    history.replaceState(null, "", url(pair, data.uid) + "&tab=" + tab + "&check=" + pos);
  }, [data, pair, tab, pos]);
  async function act(command: Command) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const response = await fetchReview<ProtocolView>(command);
      if (!alive.current) return;
      if (command.action === "collect" || command.action === "history") {
        const next = await fetchReview<ProtocolView>(pairURL(pmid, nct, data?.uid));
        setData(next);
        setEditing(true);
        setMessage(
          command.action === "collect"
            ? "Document saved. Compare versions to include it in a new review."
            : "File imported. Choose its posting date below to compare versions.",
        );
      } else {
        setData(response);
        if (command.action === "save") {
          setEditing(false);
          setPos(1);
          setTab(response.report?.baseline ? "Changes" : "Checks");
          setMessage("Comparison saved. Identical inputs reopen the same review.");
        } else setMessage("Decision recorded in the local archive.");
      }
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  }
  const r = data?.report;
  const current = r?.checks[pos - 1];
  const openPage = (plan: Plan, page: number) => {
    setPage({ filename: plan.filename, page });
    setTab("Documents");
  };
  const related = report.cases.find(
    (c) =>
      c.study.registry_id === nct &&
      c.sources.some((s) => s.doi && s.doi.toLowerCase() === pair.paper.doi.toLowerCase()),
  );
  return (
    <div className="pr-body">
      {!data && !error && <p role="status">Opening comparison…</p>}
      {error && (
        <div className="problem" role="alert">
          {error} <a href={url(pair)}>Open latest</a>
        </div>
      )}
      {data && (
        <>
          <header className="panel pr-header">
            <div className="pr-title between">
              <div className="row-info">
                <small>
                  {name(pair, report)} · PMID {pmid}
                </small>
                <Flags value={pair.paper.status} />
              </div>
              <div className="pr-actions">
                {data.runs.length > 1 && (
                  <select
                    aria-label="Saved reviews"
                    value={data.uid ?? ""}
                    onChange={(e) => location.assign(url(pair, e.target.value))}
                  >
                    {data.runs.map((run, i) => (
                      <option key={run.uid} value={run.uid}>
                        Review {data.runs.length - i} · {displayDate(run.saved)} · {run.uid.slice(0, 6)}
                      </option>
                    ))}
                  </select>
                )}
                {data.uid && (
                  <a href={api + "?" + pairURL(pmid, nct, data.uid) + "&download=1"} download>
                    <Download size={15} />
                    Export
                  </a>
                )}
                <button
                  className="outline"
                  aria-expanded={editing}
                  onClick={() => setEditing((v) => !v)}
                >
                  <SlidersHorizontal size={15} />
                  {editing ? "Close setup" : "Versions"}
                </button>
              </div>
            </div>
            <h2>{r?.paper.title || pair.paper.title}</h2>
            <div className="pr-meta">
              <a
                href={
                  "?view=integrity&" + pairURL(pmid, nct) + (data.uid ? "&comparison=" + data.uid : "")
                }
              >
                Integrity screen <ArrowUpRight size={14} />
              </a>
              <a
                href={
                  "?view=library&source=" + pmid + "&v=" + (r?.paper.revision ?? pair.paper.revision)
                }
              >
                {labels[r?.paper.coverage ?? pair.paper.coverage]} · v
                {r?.paper.revision ?? pair.paper.revision} <ArrowUpRight size={14} />
              </a>
              <a
                href={"?view=library&source=" + nct + "&v=" + (r?.trial.revision ?? data.trial.revision)}
              >
                {nct} <ArrowUpRight size={14} />
              </a>
              {related && (
                <a href={"?case=" + related.id + "&tab=Sources"}>
                  Case evidence <ArrowUpRight size={14} />
                </a>
              )}
            </div>
            {r && (
              <div className="pr-timeline">
                {[
                  ["First posted", r.first_posted],
                  ["Study start", r.started],
                  ["Paper published", r.paper.published],
                  ["Registry edition", r.selected.posted],
                ].map(([label, date]) => (
                  <div key={label}>
                    <small>{label}</small>
                    <b>{date.length === 10 ? displayDate(date) : date || "Unknown"}</b>
                  </div>
                ))}
              </div>
            )}
            {r && (
              <p className="pr-limit">
                <CalendarDays size={15} />
                {r.selected.posted &&
                r.paper.published.length === 10 &&
                r.selected.posted > r.paper.published
                  ? "This registry edition was posted after the paper. "
                  : ""}
                {r.baseline
                  ? "Compare the dated changes before interpreting differences."
                  : "One edition cannot establish an outcome switch."}{" "}
                <button className="action" onClick={() => setTab("Changes")}>
                  Timeline
                </button>
              </p>
            )}
            {r &&
              (r.paper.revision !== pair.paper.revision || r.trial.revision !== pair.trial.revision) && (
                <p className="caution">
                  A newer local source is available. This review keeps the selected versions.
                </p>
              )}
            {(pair.link === "Multiple trial IDs in article" || pair.link === "Historical link only") && (
              <p className="caution">{pair.link}. Verify this pairing before interpreting the checks.</p>
            )}
            {(r?.paper.status === "retracted" || pair.paper.status === "retracted") && (
              <p className="problem">Retracted publication · Historical review only</p>
            )}
            {editing && <Editions data={data} busy={busy} act={act} />}
            {busy && (
              <div className="row-info" role="status">
                <LoaderCircle size={16} className="spin" />
                Saving local evidence…
              </div>
            )}
            {!busy && message && (
              <div className="saved-msg" role="status">
                {message}
              </div>
            )}
            {r && (
              <div className="tabs pr-tabs">
                {tabs.map((t) => (
                  <button
                    key={t}
                    aria-pressed={tab === t}
                    onClick={() => {
                      setTab(t);
                      setMessage("");
                    }}
                  >
                    {t} {t === "Checks" && <span>{r.checks.length}</span>}
                    {t === "Documents" && <span>{r.plans.length}</span>}
                  </button>
                ))}
              </div>
            )}
          </header>
          {!r && !editing && (
            <button className="export" onClick={() => setEditing(true)}>
              Set up comparison
            </button>
          )}
          {r && data.uid && (
            <>
              {tab === "Checks" && (
                <>
                  <div className="pr-checks">
                    {r.checks.map((c, i) => (
                      <button
                        key={i}
                        aria-pressed={pos === i + 1}
                        ref={pos === i + 1 ? selectedCheck : undefined}
                        onClick={() => {
                          setPos(i + 1);
                          setMessage("");
                        }}
                      >
                        <b>
                          {topic[c.topic]}
                          {c.topic === "outcome" && r.checks[1]?.topic === "outcome"
                            ? " " + (i + 1)
                            : ""}
                        </b>
                        <Badge state={c.state} />
                      </button>
                    ))}
                  </div>
                  {current ? (
                    <FindingCard
                      key={data.uid + "-" + pos}
                      data={data}
                      check={current}
                      pos={pos}
                      act={act}
                      busy={busy}
                      openPage={openPage}
                    />
                  ) : (
                    <p className="problem">No check at this position. Choose a check above.</p>
                  )}
                </>
              )}
              {tab === "Outcomes" && <Registered report={r} />}
              {tab === "Changes" && (
                <Changes report={r} configure={() => setEditing(true)} openPage={openPage} />
              )}
              {tab === "Documents" && (
                <Documents
                  report={r}
                  available={data.available}
                  initial={page}
                  busy={busy}
                  act={act}
                  current={data.trial.revision}
                  configure={() => setEditing(true)}
                />
              )}
              <details className="panel run-trace">
                <summary>Provenance and limits</summary>
                <p>
                  Rules {r.version} · {r.link} · {labels[r.paper.coverage]}
                </p>
                <p>
                  Selected registry edition · {version(r.selected)} ·{" "}
                  <a href={fileURL(nct, r.selected)} download>
                    Download JSON
                  </a>
                </p>
                <p>
                  Study record SHA-256 <code>{r.selected.hash}</code>
                </p>
                <p>
                  Review SHA-256 <code>{data.uid}</code>
                </p>
                <p>
                  The checks use matched passages from the registration and publication. PDF extracts are
                  leads for manual review. A difference alone cannot establish selective reporting or
                  misconduct. <a href="?view=methods">Methods</a>
                </p>
              </details>
            </>
          )}
        </>
      )}
    </div>
  );
}

export type Action = (command: Command) => Promise<boolean | undefined>;
export type OpenPage = (plan: Plan, page: number) => void;
function FindingCard({
  data,
  check,
  pos,
  act,
  busy,
  openPage,
}: {
  data: ProtocolView;
  check: Finding;
  pos: number;
  act: Action;
  busy: boolean;
  openPage: OpenPage;
}) {
  const r = data.report!;
  const [show, setShow] = useState(false);
  const [decision, setDecision] = useState<Decision>("defer");
  const [reviewer, setReviewer] = useState(""),
    [rationale, setRationale] = useState("");
  const notes = data.decisions.filter((n) => n.position === pos);
  return (
    <article className="panel pr-card">
      <div className="between">
        <small>{check.title}</small>
        <Badge state={check.state} />
      </div>
      <h3>{check.summary}</h3>
      <p>{check.detail}</p>
      <div className="pr-compare">
        {(["registry", "publication"] as const).map((side) => (
          <div key={side}>
            <h4>
              {side === "registry" ? (
                <>
                  <ClipboardList size={16} />
                  Registration
                </>
              ) : (
                <>
                  <FileText size={16} />
                  Publication
                </>
              )}
            </h4>
            <small>
              {side === "registry"
                ? version(r.selected)
                : labels[r.paper.coverage] + " · v" + r.paper.revision}
            </small>
            {check[side].map((e, i) => (
              <div className="passage" key={i}>
                <p>{e.text}</p>
                <small>{e.locator.replace("protocolSection.", "")}</small>
              </div>
            ))}
            {!check[side].length && (
              <p className="pr-empty">No supporting passage identified in this version.</p>
            )}
          </div>
        ))}
      </div>
      {r.plans.map((plan) => {
        const snippets = plan.saved?.passages.filter((s) => s.topic === check.topic);
        return snippets?.length ? (
          <details className="pr-snips" key={plan.filename}>
            <summary>
              {plan.label} · {snippets.length} page matches
            </summary>
            <small>
              Keyword matches from the linked PDF. Check the applicable arm and document date.
            </small>
            {snippets.map((s) => (
              <div className="passage" key={s.page}>
                <p>{s.text}</p>
                <button className="action" onClick={() => openPage(plan, s.page)}>
                  Read page {s.page}
                  <ChevronRight size={14} />
                </button>
              </div>
            ))}
          </details>
        ) : null;
      })}
      <div className="pr-note">
        <div className="between">
          <h4>Reviewer decisions</h4>
          <button className="outline" aria-expanded={show} onClick={() => setShow(!show)}>
            {show ? "Cancel" : "Record decision"}
          </button>
        </div>
        {show && (
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (
                await act({
                  action: "decide",
                  uid: data.uid!,
                  pmid: r.paper.id,
                  nct: r.trial.id,
                  position: pos,
                  decision,
                  reviewer,
                  rationale,
                })
              ) {
                setShow(false);
                setRationale("");
              }
            }}
          >
            <label>
              Decision
              <select value={decision} onChange={(e) => setDecision(e.target.value as Decision)}>
                {(Object.keys(choices) as Decision[]).map((d) => (
                  <option key={d} value={d}>
                    {choices[d]}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Reviewer
              <input
                required
                maxLength={100}
                value={reviewer}
                onChange={(e) => setReviewer(e.target.value)}
              />
            </label>
            <label>
              Rationale
              <textarea
                required
                maxLength={3000}
                rows={3}
                value={rationale}
                onChange={(e) => setRationale(e.target.value)}
                placeholder="Cite the evidence and consider alternative explanations."
              />
            </label>
            <small>
              Each decision is retained locally and included in exports. Leave out patient identifiers.
            </small>
            <button className="export" disabled={busy || !reviewer.trim() || !rationale.trim()}>
              Save decision
            </button>
          </form>
        )}
        {notes.map((n, i) => (
          <div className="passage" key={n.id}>
            <b>{choices[n.decision]}</b>
            <small>
              {i === 0 ? "Latest" : "Earlier"} · {n.reviewer} · {new Date(n.created).toLocaleString()}
            </small>
            <p>{n.rationale}</p>
          </div>
        ))}
      </div>
    </article>
  );
}
