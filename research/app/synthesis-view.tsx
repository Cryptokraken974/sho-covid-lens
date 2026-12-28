"use client";
import { useEffect, useRef, useState } from "react";
import {
  BookOpen,
  CalendarDays,
  ChevronRight,
  Download,
  FlaskConical,
  History,
  Info,
  LoaderCircle,
  RotateCcw,
  Save,
  Plus,
  UsersRound,
} from "lucide-react";
import { NewQuestion } from "./new-question";
import { Certainty } from "./certainty";
import { human, num } from "./common";
import type {
  Candidate,
  Command,
  Options,
  QuestionInput,
  RatingInput,
  SynthesisView,
} from "./synthesis";
import { finding, Plots, Selection, Sensitivity, StudyDetail } from "./synthesis-results";

const endpoint = "/api/v1/synthesis";
const tabs = ["Forest plot", "Studies", "Sensitivity", "Certainty"] as const;
type Tab = (typeof tabs)[number];
const metrics = { rr: "Risk ratio", rd: "Risk difference", reported: "As reported" };
const models = { common: "Common effect", random: "Random effects" };
function link(claim: string, uid?: string) {
  const params = new URLSearchParams({ view: "synthesis", claim });
  if (uid) params.set("uid", uid);
  return "?" + params;
}
async function request<T = SynthesisView>(command: Command, signal?: AbortSignal): Promise<T> {
  let url = endpoint;
  const options: RequestInit = { cache: "no-store", signal };
  if (command.action === "sources") url += "?sources=1";
  else if (command.action === "view") {
    const p = new URLSearchParams({ claim: command.claim });
    if (command.uid) p.set("uid", command.uid);
    url += "?" + p;
  } else {
    options.method = "POST";
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(command);
  }
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw Error(data.error || "Unable to load evidence.");
  return data;
}

function Compose({ back }: { back: string }) {
  const [sources, setSources] = useState<Candidate[]>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const ctl = new AbortController();
    request<{ sources: Candidate[] }>({ action: "sources" }, ctl.signal)
      .then((result) => setSources(result.sources))
      .catch((e) => {
        if (!ctl.signal.aborted) setError(e.message);
      });
    return () => ctl.abort();
  }, []);
  async function create(question: QuestionInput) {
    setBusy(true);
    setError("");
    try {
      const next = await request<{ claim: string; uid: string }>({ action: "create", question });
      location.replace(link(next.claim, next.uid));
      return true;
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
      return false;
    }
  }
  if (!sources)
    return error ? (
      <p className="problem" role="alert">
        {error} <a href={back}>Back to synthesis</a>
      </p>
    ) : (
      <p className="sy-wait" role="status">
        Finding trial reports…
      </p>
    );
  return (
    <NewQuestion
      sources={sources}
      onClose={() => location.replace(back)}
      onCreate={create}
      busy={busy}
      error={error}
    />
  );
}
export function Synthesis() {
  const p = new URLSearchParams(location.search);
  return p.get("new") === "1" ? (
    <Compose back={link(p.get("claim") || "hcq-mortality", p.get("uid") || undefined)} />
  ) : (
    <Workspace />
  );
}
function Workspace() {
  const [params] = useState(() => new URLSearchParams(location.search));
  const claim = params.get("claim") ?? "hcq-mortality";
  const [tab, setTab] = useState<Tab>(tabs.find((t) => t === params.get("tab")) ?? "Forest plot");
  const [data, setData] = useState<SynthesisView>();
  const [selected, selectStudy] = useState(params.get("study") || "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef<AbortController | null>(null);
  useEffect(() => {
    const ctl = new AbortController();
    request({ action: "view", claim, uid: params.get("uid") || undefined }, ctl.signal)
      .then((d) => {
        if (!ctl.signal.aborted) setData(d);
      })
      .catch((e) => {
        if (!ctl.signal.aborted) setError(e.message);
      });
    return () => {
      ctl.abort();
      pending.current?.abort();
    };
  }, [claim, params]);
  const focus = data?.report.included.includes(selected) ? selected : data?.report.included[0];
  useEffect(() => {
    if (!data) return;
    const q = new URLSearchParams(link(claim, data.saved ? data.uid : undefined));
    q.set("tab", tab);
    if (focus) q.set("study", focus);
    history.replaceState(null, "", "?" + q);
  }, [data, claim, tab, focus]);

  async function submit(command: Command) {
    if (pending.current) return false;
    const ctl = new AbortController();
    pending.current = ctl;
    setBusy(true);
    setError("");
    try {
      const next = await request(command, ctl.signal);
      if (ctl.signal.aborted) return false;
      setData(next);
      return true;
    } catch (e) {
      if (!ctl.signal.aborted) setError((e as Error).message);
      return false;
    } finally {
      pending.current = null;
      if (!ctl.signal.aborted) setBusy(false);
    }
  }
  if (!data)
    return error ? (
      <div className="problem" role="alert">
        {error} <a href="?view=synthesis">Open current synthesis</a>
      </div>
    ) : (
      <p className="sy-wait" role="status">
        Comparing study results…
      </p>
    );
  const { report: r, uid, stale, saved, ratings, questions } = data;
  const opt = r.settings;
  const selectedRows = r.studies.filter((s) => r.included.includes(s.case.id));
  const inspected = selectedRows.find((row) => row.case.id === focus);
  const participants = selectedRows.reduce((n, row) => {
    const v = finding(row)!;
    return n + v.treatment_n + v.control_n;
  }, 0);
  const disabled = stale || busy;
  const run = (settings: Options) => void submit({ action: "run", claim, basis: r.basis, settings });
  const rate = (rating: RatingInput) => submit({ action: "rate", claim, uid, rating });
  const isDefault =
    !opt.primary &&
    !opt.omit.length &&
    opt.model === "common" &&
    opt.metric === (r.binary ? "rr" : "reported");
  const otherQuestions = questions.filter((q) => q.count === 0);
  return (
    <section className="sy">
      <header className="between sy-heading">
        <div>
          <h1>Evidence synthesis</h1>
          <p>
            {r.manual
              ? "Reviewer-entered counts from the source library."
              : "Explore a curated sample of studies."}{" "}
            The literature search is incomplete.
          </p>
        </div>
        <div className="sy-actions">
          <a className="outline" href={link(claim, saved ? uid : undefined) + "&new=1"}>
            <Plus size={15} />
            New question
          </a>
          {data.history.length > 0 && (
            <label className="sy-history">
              <History size={16} /> <span>History · {data.history.length}</span>
              <select
                aria-label="Analysis history"
                value={saved ? uid : ""}
                onChange={(e) => location.assign(link(claim, e.target.value))}
              >
                <option value="">Current evidence · Default settings</option>
                {data.history.map((v, i) => (
                  <option key={v.uid} value={v.uid}>
                    #{data.history.length - i} · {metrics[v.settings.metric]}
                    {v.settings.metric !== "reported" ? " · " + models[v.settings.model] : ""} ·{" "}
                    {v.studies} {v.studies === 1 ? "study" : "studies"}
                    {v.settings.primary ? " · Primary only" : ""}
                    {v.settings.omit.length ? " · Without " + v.settings.omit.join(", ") : ""} ·{" "}
                    {v.saved.slice(0, 10)}
                    {v.level ? " · " + human(v.level) : ""}
                  </option>
                ))}
              </select>
            </label>
          )}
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
            <button className="export" disabled={disabled} onClick={() => run(opt)}>
              <Save size={15} />
              Save analysis
            </button>
          )}
        </div>
      </header>
      <div className="sy-grid">
        <div className="sy-sidebar">
          <aside aria-label="Research questions">
            <h3>Research questions</h3>
            {[...questions.filter((q) => q.count), ...otherQuestions].map((q) => (
              <a
                key={q.id}
                className="sy-question"
                aria-current={claim === q.id ? "page" : undefined}
                href={link(q.id)}
              >
                <div>
                  <small>
                    {q.id.startsWith("custom-") && "Library · "}
                    {q.topic}
                  </small>
                  <b>{q.label}</b>
                  <span>
                    {q.count === 0
                      ? "No eligible studies"
                      : q.count === 1
                        ? "1 eligible study"
                        : q.count + " eligible studies"}
                  </span>
                </div>
                <ChevronRight size={16} />
              </a>
            ))}
          </aside>
          <div className="sy-info">
            <h4>
              <BookOpen size={16} /> Reading the evidence
            </h4>
            <p>
              Only selected versions enter the plots. Imported articles need a reviewed outcome and study
              link before they can contribute.
            </p>
            <a href="?view=methods">
              Review methods <ChevronRight size={14} />
            </a>
          </div>
        </div>
        <div className="sy-body">
          <label className="sy-mobile">
            Research question
            <select value={claim} onChange={(e) => location.assign(link(e.target.value))}>
              {questions.map((q) => (
                <option key={q.id} value={q.id}>
                  {q.id.startsWith("custom-") && "Library · "}
                  {q.label} · {q.topic}
                </option>
              ))}
            </select>
          </label>
          <div className="panel sy-paper">
            <header className="sy-top">
              <div className="between">
                <span className="sy-kicker">
                  <FlaskConical size={16} />
                  {r.topic} · {r.label}
                </span>
                <span className="sy-chip">
                  {stale
                    ? "Archived analysis"
                    : r.included.length === 0
                      ? "No eligible studies"
                      : "Exploratory"}
                </span>
              </div>
              <h2>{r.claim.question}</h2>
              <div className="sy-meta">
                <span>
                  <UsersRound size={15} />
                  {r.claim.population}
                </span>
                <span>
                  <CalendarDays size={15} />
                  {r.manual && r.claim.outcome + " · "}
                  {r.claim.horizon}
                </span>
                <a href={"?view=timeline&claim=" + claim}>
                  <History size={15} /> Timeline
                </a>
              </div>
              <div className="sy-totals">
                <div>
                  <small>Studies included</small>
                  <b>
                    {r.included.length} of {r.studies.length}
                  </b>
                </div>
                <div>
                  <small>Participants analyzed</small>
                  <b>{participants ? num(participants) : "—"}</b>
                </div>
                <button onClick={() => setTab("Certainty")}>
                  <small>Certainty</small>
                  <b>
                    {ratings.length ? human(ratings[0].level) : "Not assessed"}{" "}
                    <ChevronRight size={15} />
                  </b>
                </button>
              </div>
            </header>
            {stale && (
              <p className="sy-warning">
                The evidence or rules have changed. This archived analysis is read-only.{" "}
                <a href={link(claim)}>Open current evidence</a>
              </p>
            )}
            <div className="tabs sy-tabs" role="group" aria-label="Synthesis sections">
              {tabs.map((t) => (
                <button key={t} aria-pressed={tab === t} onClick={() => setTab(t)}>
                  {t}
                </button>
              ))}
            </div>
            {error && (
              <div className="problem" role="alert">
                {error} <a href={link(claim)}>Reload current evidence</a>
              </div>
            )}
            <div className="sy-content" aria-busy={busy}>
              <div className="sy-toolbar">
                {r.binary && tab !== "Certainty" ? (
                  <>
                    <div className="sy-segment" role="group" aria-label="Effect measure">
                      {(Object.keys(metrics) as Options["metric"][])
                        .filter((metric) => !r.manual || metric !== "reported")
                        .map((metric) => (
                          <button
                            key={metric}
                            aria-pressed={metric === opt.metric}
                            disabled={disabled}
                            onClick={() =>
                              run({
                                ...opt,
                                metric,
                                model: metric === "reported" ? "common" : opt.model,
                              })
                            }
                          >
                            {metrics[metric]}
                          </button>
                        ))}
                    </div>
                    {opt.metric !== "reported" && (
                      <select
                        aria-label="Pooling model"
                        value={opt.model}
                        disabled={disabled}
                        onChange={(e) => run({ ...opt, model: e.target.value as Options["model"] })}
                      >
                        {Object.entries(models).map(([v, label]) => (
                          <option key={v} value={v}>
                            {label}
                          </option>
                        ))}
                      </select>
                    )}
                  </>
                ) : (
                  <span>
                    {metrics[opt.metric]}
                    {opt.metric !== "reported" && " · " + models[opt.model]}
                  </span>
                )}
                {busy && (
                  <span role="status">
                    <LoaderCircle size={16} className="spin" /> Saving…
                  </span>
                )}
              </div>
              {r.included.length > 0 &&
                r.studies
                  .filter((s) => s.blocked)
                  .map((s) => (
                    <p key={s.case.id} className="sy-warning">
                      {s.case.study.name} · {s.blocked}
                    </p>
                  ))}
              {r.manual && (
                <details className="sy-manual">
                  <summary>Study selection by {r.manual.reviewer}</summary>
                  <p>{r.manual.rationale}</p>
                  <p>
                    Counts and eligibility are reviewer supplied. Check them against the cited source
                    locations.
                  </p>
                </details>
              )}
              {(!isDefault || !!r.skipped.length) && (
                <div className="sy-filters">
                  <span>
                    {opt.primary && "Primary outcomes only · "}
                    {r.studies
                      .filter((e) => e.reason && !e.blocked)
                      .map((e) => e.case.study.name + " omitted")
                      .join(" · ")}
                  </span>
                  <a href={link(claim)}>
                    <RotateCcw size={13} />
                    Reset analysis
                  </a>
                </div>
              )}
              {tab === "Forest plot" && (
                <>
                  {inspected ? (
                    <Plots report={r} selected={inspected.case.id} onSelect={selectStudy} />
                  ) : (
                    <div className="sy-empty">
                      <Info size={19} />
                      <div>
                        <h3>No eligible estimate</h3>
                        <p>{r.studies.map((e) => e.case.study.name + " — " + e.reason).join(" ")}</p>
                        <button className="action" onClick={() => setTab("Studies")}>
                          Inspect study selection <ChevronRight size={14} />
                        </button>
                      </div>
                    </div>
                  )}
                  <div className="sy-callout">
                    <Info size={16} />
                    <p>{r.scope}</p>
                  </div>
                  {inspected && (
                    <StudyDetail
                      row={inspected}
                      registryRevision={
                        r.manual?.studies.find((s) => s.nct === inspected.case.study.registry_id)
                          ?.registry
                      }
                      brief
                    />
                  )}
                </>
              )}
              {tab === "Studies" && <Selection run={run} report={r} disabled={disabled} />}
              {tab === "Sensitivity" && <Sensitivity run={run} report={r} disabled={disabled} />}
              <div hidden={tab !== "Certainty"}>
                <Certainty
                  key={uid}
                  entries={ratings}
                  onSave={rate}
                  busy={busy}
                  blocked={
                    stale
                      ? "Reassess the current evidence before adding a judgment."
                      : !r.included.length
                        ? "No eligible result to assess."
                        : !saved
                          ? "Save this analysis before recording an assessment."
                          : ""
                  }
                />
              </div>
            </div>
            <footer className="sy-footer">
              <details>
                <summary>Analysis record · v{r.version}</summary>
                <p>{saved ? "Saved analysis" : "Unsaved default"} · SHA-256</p>
                <code>{uid}</code>
                <p>{r.manual ? "Reviewer inputs" : "Curated inputs"} · SHA-256</p>
                <code>{r.input_sha256}</code>
                <p>Study selection, local references and rules · SHA-256</p>
                <code>{r.basis}</code>
                <p>
                  {r.claim.outcome} · {r.claim.horizon}.{" "}
                  {opt.metric !== "reported" &&
                    "Inverse-variance weighting with normal 95% intervals. Random effects use the DerSimonian–Laird estimator. No continuity correction."}{" "}
                  A shared study ID, trial registration, report, DOI or cohort label blocks overlapping
                  comparisons pending review.
                </p>
              </details>
              <span>{saved ? "Saved · " : ""}Changes save as separate analyses.</span>
            </footer>
          </div>
        </div>
      </div>
    </section>
  );
}
