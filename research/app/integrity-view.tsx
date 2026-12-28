"use client";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  BookOpen,
  ChevronDown,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  CircleDashed,
  Download,
  FileText,
  Info,
  LoaderCircle,
  Search,
  Sparkles,
  Save,
} from "lucide-react";
import { Forensics, IntegrityMenu } from "./forensics-view";
import type { Report } from "./contract";
import type { Check, Command, IntegrityIndex, IntegrityView } from "./integrity";
import { Flags, labels } from "./source-ui";
import { displayDate } from "./common";
import { auditURL } from "./client";
import { api as protocolApi, docURL, pairURL, fileURL } from "./protocol-client";

const api = "/api/v1/integrity",
  base = "?view=integrity";
type Pair = IntegrityIndex["items"][number];
type Screen = IntegrityView["report"];
const states = { review: "Review", aligned: "Aligned", documented: "Documented", unclear: "Unclear" };
const decisions = {
  confirm: "Observation confirmed",
  dismiss: "Dismissed",
  defer: "More evidence needed",
};
const interpreted = {
  masked: "masked",
  aware: "assignment known",
  access: "access allowed",
  exception: "exception",
  unknown: "unclear",
};
function name(p: Pair, r: Report) {
  return r.cases.find((x) => x.study.registry_id === p.trial.id)?.study.name || "PMID " + p.paper.id;
}
function address(p: Pair, uid?: string | null) {
  return base + "&" + pairURL(p.paper.id, p.trial.id, uid);
}
async function get<T>(data: string | Command, signal?: AbortSignal): Promise<T> {
  const res = await fetch(api + (typeof data === "string" ? data : ""), {
    signal,
    cache: "no-store",
    ...(typeof data === "string"
      ? {}
      : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) }),
  });
  const body = await res.json();
  if (!res.ok) throw Error(body.error || "Unable to load the integrity screen.");
  return body;
}
export function Integrity({ report }: { report: Report }) {
  if (new URLSearchParams(location.search).get("mode") === "forensics") return <Forensics />;
  return <Conduct report={report} />;
}
function Conduct({ report }: { report: Report }) {
  const [index, setIndex] = useState<IntegrityIndex>(),
    [error, setError] = useState(""),
    [query, setQuery] = useState("");
  const [params] = useState(() => new URLSearchParams(location.search));
  const current = useRef<HTMLAnchorElement>(null);
  useEffect(() => {
    const ctrl = new AbortController();
    get<IntegrityIndex>("", ctrl.signal)
      .then(setIndex)
      .catch((e) => {
        if (!ctrl.signal.aborted) setError(e.message);
      });
    return () => ctrl.abort();
  }, []);
  useEffect(() => {
    if (innerWidth <= 780) current.current?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [index]);
  const pair = index?.items.find(
    (i) =>
      (!params.has("pmid") || i.paper.id === params.get("pmid")) &&
      (!params.has("nct") || i.trial.id === params.get("nct")),
  );
  const filtered = index?.items.filter((i) =>
    [i.paper.title, i.paper.id, i.trial.id, name(i, report)]
      .join(" ")
      .toLowerCase()
      .includes(query.trim().toLowerCase()),
  );
  return (
    <section className="protocols ig">
      <IntegrityMenu active="conduct" />
      <div className="pr-mast between">
        <div>
          <h1>Trial integrity</h1>
          <p>
            Check how a trial was conducted against its registration and protocol. A flag alone cannot
            establish fraud.
          </p>
        </div>
        <a href="?view=methods" className="action">
          <BookOpen size={16} />
          Methods
        </a>
      </div>
      {error ? (
        <p role="alert" className="problem">
          {error}
        </p>
      ) : !index ? (
        <p role="status">Finding trial records…</p>
      ) : (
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
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
            <div className="pr-links">
              {filtered?.map((i) => (
                <a
                  key={i.paper.id + i.trial.id}
                  href={address(i, i.link === "Historical link only" ? i.screen?.uid : null)}
                  ref={i === pair ? current : undefined}
                  aria-current={i === pair ? "page" : undefined}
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
              {!filtered?.length && <p>{query ? "No matching reports." : "No linked reports yet."}</p>}
            </div>
            <details className="ig-other">
              <summary>Missing trial links ({index.extra.length})</summary>
              <p>These papers lack a linked registration. You can still check available tables.</p>
              {index.extra.map((p) => (
                <p key={p.id}>
                  <a
                    href={
                      p.table_count
                        ? auditURL(p.id, p.revision, p.audit?.uid)
                        : "?view=library&source=" + p.id
                    }
                  >
                    {p.title} <ArrowUpRight size={13} />
                  </a>{" "}
                  <Flags value={p.status} />
                </p>
              ))}
              {index.missing.length > 0 && (
                <p>
                  <a href="?view=protocols">Import missing registry records ({index.missing.length})</a>
                </p>
              )}
            </details>
          </aside>
          <div className="pr-body">
            {pair ? (
              <Trial pair={pair} title={name(pair, report)} params={params} model={index.model} />
            ) : (
              <div className="panel ig-blank">
                <h2>
                  {index.items.length ? "No matching linked pair" : "Link an article and registration"}
                </h2>
                <p>
                  <a href="?view=protocols">Check report links</a> or{" "}
                  <a href="?view=library">import sources</a> to screen a trial.
                </p>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}

function Trial({
  pair,
  title,
  params,
  model,
}: {
  pair: Pair;
  title: string;
  params: URLSearchParams;
  model: string;
}) {
  const pmid = pair.paper.id,
    nct = pair.trial.id;
  const [view, setView] = useState<IntegrityView>(),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(""),
    [message, setMessage] = useState("");
  const [open, setOpen] = useState(params.get("check") || ""),
    [filter, setFilter] = useState("All checks");
  const pinned = params.has("comparison") || params.has("uid") || pair.link === "Historical link only";
  const active = useRef(false);
  useEffect(() => {
    active.current = true;
    const ctrl = new AbortController();
    const q = new URLSearchParams({ pmid, nct });
    for (const key of ["uid", "comparison"]) if (params.has(key)) q.set(key, params.get(key)!);
    if (!q.has("uid") && !q.has("comparison") && pair.link === "Historical link only" && pair.saved)
      q.set("comparison", pair.saved.uid);
    get<IntegrityView>("?" + q, ctrl.signal)
      .then(setView)
      .catch((e) => {
        if (!ctrl.signal.aborted) setError(e.message);
      });
    return () => {
      active.current = false;
      ctrl.abort();
    };
  }, [pmid, nct, params, pair]);
  const opened = useRef<HTMLElement>(null);
  const initialCheck = useRef(params.has("check"));
  useEffect(() => {
    if (initialCheck.current && view) {
      initialCheck.current = false;
      opened.current?.scrollIntoView({ block: "start" });
    }
  }, [view]);
  function link(uid: string | null, code: string) {
    const url = new URLSearchParams(pairURL(pmid, nct, uid));
    if (!uid && params.has("comparison")) url.set("comparison", params.get("comparison")!);
    if (code) url.set("check", code);
    history.replaceState(null, "", base + "&" + url);
  }
  async function submit(command: Command) {
    if (busy) return;
    setBusy(
      command.action === "run" && command.ai
        ? "Checking masking passages with " + model + " on this machine…"
        : "Saving…",
    );
    setError("");
    setMessage("");
    try {
      const next = await get<IntegrityView>(command);
      if (!active.current) return;
      setView(next);
      link(next.uid, open);
      setMessage(
        command.action === "decide"
          ? "Decision recorded."
          : command.action === "run" && command.ai
            ? "Local AI review saved."
            : "Checks saved.",
      );
      if (command.action === "run") setFilter("All checks");
    } catch (e) {
      if (active.current) setError((e as Error).message);
    } finally {
      if (active.current) setBusy("");
    }
  }
  if (!view)
    return error ? (
      <p className="problem" role="alert">
        {error} <a href={address(pair)}>Open current records</a>
      </p>
    ) : (
      <p role="status">Checking the registry and publication…</p>
    );
  const { uid, report: r } = view,
    { ai, source: s, numerical: stats } = r,
    p = s.paper;
  const plans = s.plans.filter((x) => x.saved);
  const run = (withAI: boolean) =>
    submit({
      action: "run",
      pmid,
      nct,
      ai: withAI,
      basis: r.comparison,
      ...(pinned ? { comparison: r.comparison } : {}),
    });
  const lead = (c: Check) => ai?.leads.find((l) => l.code === c.code);
  const attention = (c: Check) => c.state === "review" || !!lead(c)?.attention;
  const filters: Record<string, Check[]> = {
    "All checks": [...r.checks].sort((a, b) => Number(attention(b)) - Number(attention(a))),
    "Needs review": r.checks.filter(attention),
    Blinding: r.checks.filter((c) => c.topic === "masking"),
    Allocation: r.checks.filter((c) => c.topic === "allocation"),
    Unclear: r.checks.filter((c) => c.state === "unclear" && !attention(c)),
  };
  const partial = p.coverage !== "full_text";
  const late = /^\d{4}-\d\d-\d\d$/.test(p.published) && s.selected.posted > p.published;
  const selected = view.history.find((h) => h.uid === uid);
  return (
    <>
      <header className="panel pr-header">
        <div className="pr-title between">
          <div className="row-info">
            <small>
              {title} · PMID {pmid}
            </small>
            <Flags value={p.status} />
          </div>
          <div className="pr-actions">
            {!!view.history.length && (
              <select
                aria-label="Saved screens"
                disabled={!!busy}
                value={uid ?? ""}
                onChange={(e) => location.assign(address(pair, e.target.value))}
              >
                <option value="">Current sources</option>
                {view.history.map((h, i) => (
                  <option key={h.uid} value={h.uid}>
                    #{view.history.length - i} · {h.model ? "AI + rules" : "Rules"} ·{" "}
                    {displayDate(h.created)}
                  </option>
                ))}
              </select>
            )}
            {uid && (
              <a href={api + "?" + pairURL(pmid, nct, uid) + "&download=1"} download>
                <Download size={15} />
                Export JSON
              </a>
            )}
          </div>
        </div>
        <h2>{p.title}</h2>
        <div className="pr-meta">
          <a href={"?view=library&source=" + pmid + "&v=" + p.revision}>
            {labels[p.coverage]}
            {partial ? " only" : ""} · v{p.revision} <ArrowUpRight size={14} />
          </a>
          <a href={"?view=protocols&" + pairURL(pmid, nct, uid || pinned ? r.comparison : null)}>
            {nct} · {plans.length} plan {plans.length === 1 ? "file" : "files"}{" "}
            <ArrowUpRight size={14} />
          </a>
          {p.table_count > 0 && (
            <a href={auditURL(pmid, p.revision, stats?.uid)}>
              {stats ? "Table checks · " + stats.review + " flagged" : "Audit tables"}
              <ArrowUpRight size={14} />
            </a>
          )}
        </div>
        {(late || partial || !plans.length) && (
          <p className="pr-limit">
            <Info size={15} /> {partial && "Full article unavailable here. "}
            {!plans.length && "No plan PDF saved. "}
            {late &&
              "This registry edition (" +
                s.selected.posted +
                ") postdates the paper (" +
                p.published +
                "). Verify earlier versions."}
          </p>
        )}
        {(view.stale || pinned) && (
          <p className="ig-pinned">
            {view.stale ? "Newer source records exist." : "Viewing pinned evidence."}{" "}
            <a href={address(pair)}>Check current sources</a>
          </p>
        )}
        <div className="ig-ai between">
          <div>
            <b>
              <Sparkles size={16} /> {ai ? "Local AI · " + ai.model : "Local AI review"}
            </b>
            <p>
              {ai
                ? "Compared " +
                  ai.inputs.plan.length +
                  " plan and " +
                  ai.inputs.paper.length +
                  " paper passages across five roles."
                : "Use " + model + " to compare who could see assignments in the plan and the paper."}
            </p>
          </div>
          <div className="pr-actions">
            {!uid && (
              <button className="outline" disabled={!!busy} onClick={() => run(false)}>
                <Save size={15} />
                Save checks
              </button>
            )}
            <button type="button" className="ig-primary" disabled={!!busy} onClick={() => run(true)}>
              {busy ? <LoaderCircle size={16} /> : <Sparkles size={16} />}
              {ai ? "Rerun local AI" : "Run local AI"}
            </button>
          </div>
        </div>
        {busy || message ? (
          <p className="pr-limit" role="status">
            {busy || message}
          </p>
        ) : null}
        {error && (
          <p role="alert" className="problem">
            {error}
          </p>
        )}
      </header>
      <section className="panel ig-list">
        <div className="ig-filters" aria-label="Filter checks">
          {Object.entries(filters).map(([k, items]) => (
            <button
              key={k}
              aria-pressed={filter === k}
              disabled={!!busy}
              onClick={() => {
                setFilter(k);
                setOpen("");
                link(uid, "");
              }}
            >
              {k}
              <b>{items.length}</b>
            </button>
          ))}
        </div>
        {!filters[filter].length && (
          <p className="ig-blank">No checks match this filter. Evidence gaps can still remain.</p>
        )}
        {filters[filter].map((c) => {
          const expanded = open === c.code,
            l = lead(c);
          const notes = view.decisions.filter((n) => n.code === c.code);
          const Icon = attention(c) ? CircleAlert : c.state === "unclear" ? CircleDashed : CircleCheck;
          return (
            <article
              ref={expanded ? opened : null}
              className="ig-item"
              key={c.code}
              data-open={expanded}
            >
              <button
                className="ig-line"
                aria-expanded={expanded}
                disabled={!!busy}
                onClick={() => {
                  const code = expanded ? "" : c.code;
                  setOpen(code);
                  link(uid, code);
                  setMessage("");
                }}
              >
                <span className="ig-title">
                  <b>{c.title}</b>
                  {c.role && <small>{c.listed ? "Listed as masked" : "Not listed as masked"}</small>}
                </span>
                <span className="ig-summary">
                  {c.summary}
                  {l && (l.paper || l.plan) ? (
                    <small>
                      <Sparkles size={13} /> AI suggests · Plan {interpreted[l.planned]} · Report{" "}
                      {interpreted[l.reported]}
                    </small>
                  ) : null}
                  {notes[0] && (
                    <small>
                      {decisions[notes[0].decision]} · {notes[0].reviewer}
                    </small>
                  )}
                </span>
                <span className={"ig-badge " + (attention(c) ? "review" : c.state)}>
                  <Icon size={14} />
                  {l?.attention && c.state !== "review" ? "AI lead" : states[c.state]}
                </span>
                <ChevronDown size={16} />
              </button>
              {expanded && (
                <div className="ig-detail">
                  <Evidence screen={r} check={c} />
                  <details key={notes.length} className="pr-note">
                    <summary>{uid ? "Record decision" : "Save checks to record a decision"}</summary>
                    {uid ? (
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          const f = new FormData(e.currentTarget);
                          void submit({
                            action: "decide",
                            pmid,
                            nct,
                            uid,
                            code: c.code,
                            reviewer: String(f.get("reviewer")),
                            decision: f.get("decision") as "confirm" | "dismiss" | "defer",
                            rationale: String(f.get("rationale")),
                          });
                        }}
                      >
                        <label>
                          Reviewer
                          <input required maxLength={100} name="reviewer" />
                        </label>
                        <label>
                          Decision
                          <select name="decision" defaultValue="defer">
                            <option value="defer">Need more evidence</option>
                            <option value="confirm">Confirm observation</option>
                            <option value="dismiss">Dismiss observation</option>
                          </select>
                        </label>
                        <label>
                          Reason and evidence
                          <textarea required maxLength={3000} rows={3} name="rationale" />
                        </label>
                        <small>Saved decisions remain in the history of this screen.</small>
                        <button disabled={!!busy} className="ig-primary">
                          Save decision
                        </button>
                      </form>
                    ) : (
                      <button className="outline" disabled={!!busy} onClick={() => run(false)}>
                        Save rule checks
                      </button>
                    )}
                  </details>
                  {notes.map((n) => (
                    <div key={n.id} className="ig-note">
                      <b>{decisions[n.decision]}</b> · {n.reviewer} · {displayDate(n.created)}
                      <p>{n.rationale}</p>
                    </div>
                  ))}
                </div>
              )}
            </article>
          );
        })}
      </section>
      <details className="ig-log">
        <summary>
          Evidence and run details · {selected ? displayDate(selected.created) : "Unsaved preview"}
        </summary>
        <p>
          Rules v{r.version} · {s.link} ·{" "}
          <a href={fileURL(nct, s.selected)} download>
            Registry source
          </a>
        </p>
        <p>
          Screen {uid ?? "not saved"}
          <br />
          Comparison {r.comparison}
        </p>
        {ai && (
          <>
            <p>
              AI examines selected passages. It can miss relevant evidence or misinterpret roles.{" "}
              {ai.discarded} unsupported selections were dropped. AI suggestions are separate from rule
              results.
            </p>
            <p>
              Model {ai.digest}
              <br />
              Prompt and inputs {ai.prompt_sha256}
            </p>
          </>
        )}
        <p>
          Check the trial arm, dates, amendments and the outcome at issue. A documented method does not
          prove what happened in practice.
        </p>
      </details>
    </>
  );
}
function Evidence({ screen, check: c }: { screen: Screen; check: Check }) {
  const { source: s, ai } = screen;
  const lead = ai?.leads.find((l) => l.code === c.code);
  const plan = ai && lead?.plan ? ai.inputs.plan[lead.plan - 1] : null;
  const paper = ai && lead?.paper ? ai.inputs.paper[lead.paper - 1] : null;
  const plans = plan
    ? [
        plan,
        ...c.plans.filter(
          (q) => q.filename !== plan.filename || q.page !== plan.page || q.text !== plan.text,
        ),
      ]
    : c.plans;
  const articles = paper
    ? [paper, ...c.publication.filter((q) => q.locator !== paper.locator || q.text !== paper.text)]
    : c.publication;
  const timing =
    lead?.timing === "before_outcome"
      ? "before or during assessment"
      : lead?.timing === "after_assessment"
        ? "after assessment"
        : "timing unclear";
  return (
    <>
      <p className="ig-why">
        <b>What to verify</b> {c.detail}
      </p>
      {lead && (
        <div className="ig-suggestion">
          <Sparkles size={15} />{" "}
          <span>
            <b>AI suggestion</b> · {lead.attention ? "Possible difference in access. " : ""}
            {plan || paper
              ? "Plan " +
                interpreted[lead.planned] +
                " · Report " +
                interpreted[lead.reported] +
                (lead.reported === "aware" ? " · " + timing : "") +
                ". Verify against the passages below."
              : "No role-specific passage selected. Check the original sources."}
          </span>
        </div>
      )}
      <div className="ig-columns">
        <section>
          <h4>
            <FileText size={16} /> Registry &amp; plan
          </h4>
          {c.registry.length > 0 ? (
            <details open={!c.role}>
              <summary>
                {c.role
                  ? c.listed
                    ? "Role listed as masked"
                    : "Role absent from masking list"
                  : "Registry fields"}{" "}
                · {s.selected.posted || "Undated"}
              </summary>
              {c.registry.map((item, j) => (
                <div className="ig-field" key={j}>
                  <small>{item.locator}</small>
                  <p>{item.text}</p>
                </div>
              ))}
            </details>
          ) : (
            <p className="ig-none">No matching registry fields.</p>
          )}
          {plans.map((ref, i) => {
            const doc = s.plans.find((d) => d.filename === ref.filename);
            return (
              <div key={i} className="ig-quote">
                <small>
                  {ref === plan ? "AI selection" : "Candidate passage"} · {doc?.date || "Undated plan"}
                </small>
                <p>{ref.text}</p>
                {doc?.saved && (
                  <a
                    href={
                      protocolApi + "?" + docURL(s.trial.id, s.trial.revision, doc) + "#page=" + ref.page
                    }
                    download
                  >
                    {ref.filename} · p. {ref.page} <Download size={13} />
                  </a>
                )}
              </div>
            );
          })}
          {!plans.length && (
            <p className="ig-none">
              {s.plans.some((d) => d.saved)
                ? "No matching plan passage selected."
                : "No plan PDF available in this screen."}
            </p>
          )}
        </section>
        <section>
          <h4>
            <BookOpen size={16} /> Published report
          </h4>
          {articles.map((item, i) => (
            <div className="ig-quote" key={i}>
              <small>
                {item === paper ? "AI selection" : "Article"} · {item.locator}
              </small>
              <p>{item.text}</p>
            </div>
          ))}
          {!articles.length && (
            <p className="ig-none">
              {c.topic === "registration"
                ? "Indexed publication date · " + (s.paper.published || "Unknown")
                : "No matching passage selected from the available " +
                  labels[s.paper.coverage].toLowerCase() +
                  "."}
            </p>
          )}
          <a href={"?view=library&source=" + s.paper.id + "&v=" + s.paper.revision}>
            Inspect paper v{s.paper.revision} <ArrowUpRight size={13} />
          </a>
        </section>
      </div>
    </>
  );
}
