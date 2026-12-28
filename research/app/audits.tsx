"use client";
import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ChevronRight,
  Download,
  LoaderCircle,
  Play,
  RefreshCw,
  Search,
  Table2,
} from "lucide-react";
import type { AuditIndex, AuditView } from "./audit";
import { auditURL } from "./client";
import { displayDate, num } from "./common";
import { Flags, labels } from "./source-ui";
import { Findings } from "./findings";

const endpoint = "/api/v1/audits";
const queue = "?view=audits";
type Entry = AuditIndex["items"][number];
const stamp = (time: string) => new Date(time).toISOString().slice(0, 19).replace("T", " ") + " UTC";
async function get<T>(url: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(url, { cache: "no-store", ...options });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Could not load audits.");
  return data;
}
function run(id: string, revision: number) {
  return get<AuditView>(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "run", id, revision }),
  });
}
function detailURL(id: string, revision: number, uid?: string | null) {
  const params = new URLSearchParams({ id, revision: String(revision) });
  if (uid) params.set("uid", uid);
  return endpoint + "?" + params;
}
function Problem({ message }: { message: string }) {
  return (
    <div className="problem" role="alert">
      {message}{" "}
      <button className="action" onClick={() => location.reload()}>
        Reload
      </button>
    </div>
  );
}
export function Audits() {
  const p = new URLSearchParams(location.search);
  const id = p.get("source");
  return id ? (
    <RunView id={id} revision={Number(p.get("v"))} uid={p.get("run")} initial={Number(p.get("cell"))} />
  ) : (
    <Queue />
  );
}

const priorities = (item: Entry) =>
  item.audit?.review ? 0 : !item.table_count ? 4 : !item.audit ? 1 : item.audit.unassessed ? 2 : 3;
const filters = ["All sources", "Needs review", "To run", "No tables"] as const;
function Queue() {
  const [index, setIndex] = useState<AuditIndex>();
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<(typeof filters)[number]>("All sources");
  const [progress, setProgress] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const active = useRef(false);
  useEffect(() => {
    active.current = true;
    const controller = new AbortController();
    get<AuditIndex>(endpoint, { signal: controller.signal })
      .then(setIndex)
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => {
      active.current = false;
      controller.abort();
    };
  }, []);
  const all = index?.items ?? [];
  const eligible = all.filter((i) => i.table_count > 0);
  const reviewed = eligible.filter((i) => i.audit);
  const pending = eligible.filter((i) => !i.audit || i.audit.version !== index?.version);
  const targets = pending.length ? pending : eligible;
  const stats = (key: "review" | "unassessed" | "matched" | "replays" | "inconclusive") =>
    reviewed.reduce((n, item) => n + (item.audit?.[key] ?? 0), 0);
  const inFilter = (i: Entry, f: typeof filter) =>
    f === "All sources" ||
    (f === "Needs review" ? !!i.audit?.review : f === "To run" ? pending.includes(i) : !i.table_count);
  const rows = all
    .filter(
      (i) =>
        inFilter(i, filter) &&
        [i.title, i.venue, i.id, i.pmcid, i.doi, i.authors, i.status]
          .join(" ")
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
    )
    .sort((a, b) => priorities(a) - priorities(b));
  async function batch() {
    setError("");
    setNotice("");
    const failures: string[] = [];
    for (const [j, item] of targets.entries()) {
      if (!active.current) return;
      setProgress("Checking " + (j + 1) + " of " + targets.length);
      try {
        const result = await run(item.id, item.revision);
        if (!result.report || !result.uid) throw new Error("Missing audit result.");
        const audit = { ...result.report.summary, uid: result.uid };
        setIndex(
          (prev) =>
            prev && { ...prev, items: prev.items.map((i) => (i.id === item.id ? { ...i, audit } : i)) },
        );
      } catch (e) {
        failures.push(item.id + " · " + (e as Error).message);
      }
    }
    setProgress("");
    setNotice(
      "Saved " +
        (targets.length - failures.length) +
        " of " +
        targets.length +
        " runs. Earlier runs remain available.",
    );
    setError(failures.join(" "));
  }
  return (
    <section className="section audits">
      <div className="between audit-title">
        <div>
          <h1>Numerical audits</h1>
          <p>
            Check published percentages, p-value bounds and confidence intervals in saved tables.{" "}
            <a href="?view=integrity&mode=forensics">Open forensics</a>
          </p>
        </div>
        {targets.length > 0 && (
          <button className="export audit-run" onClick={batch} disabled={!!progress}>
            {progress ? (
              <LoaderCircle className="spin" size={16} />
            ) : pending.length ? (
              <Play size={15} />
            ) : (
              <RefreshCw size={15} />
            )}
            {progress || (pending.length ? "Run checks" : "Run again") + " · " + targets.length}
          </button>
        )}
      </div>
      {error && <Problem message={error} />}
      {notice && (
        <p role="status" className="saved-msg">
          {notice}
        </p>
      )}
      {!index && !error && <p role="status">Loading saved audits…</p>}
      {index &&
        (!all.length ? (
          <div className="empty panel">
            <Table2 size={26} />
            No sources collected yet. <a href="?view=library">Open source library</a>
          </div>
        ) : (
          <>
            <div className="panel totals">
              <div>
                <span>Sources with tables</span>
                <strong>
                  {eligible.length} <small>of {all.length}</small>
                </strong>
              </div>
              <div>
                <span>Audited</span>
                <strong>
                  {reviewed.length} <small>of {eligible.length}</small>
                </strong>
              </div>
              <div>
                <span>Consistent</span>
                <strong>{num(stats("matched"))}</strong>
              </div>
              <div className={stats("review") ? "amber" : ""}>
                <span>Needs review</span>
                <strong>{num(stats("review"))}</strong>
              </div>
              <div>
                <span>Unassessed</span>
                <strong>{num(stats("unassessed"))}</strong>
              </div>
            </div>
            <p className="audit-note">
              {stats("replays") > 0 && (
                <>PubBug replayed {num(stats("replays") - stats("inconclusive"))} percentages. </>
              )}
              Counts cover recognized cells in the latest saved versions. Missing tables stay outside the
              totals. <a href="?view=methods">Methods</a>
            </p>
            <div className="tools-row">
              <label className="search">
                <Search size={16} />
                <input
                  aria-label="Search audit sources"
                  type="search"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search title, author or identifier…"
                />
              </label>
              <div className="filters">
                {filters.map((f) => (
                  <button key={f} aria-pressed={f === filter} onClick={() => setFilter(f)}>
                    {f} <span>{all.filter((i) => inFilter(i, f)).length}</span>
                  </button>
                ))}
              </div>
            </div>
            <div className="panel audit-queue">
              <div className="audit-line audit-key">
                <span>Source</span>
                <span>Checks</span>
                <span>Latest run</span>
              </div>
              {rows.map((i) => (
                <AuditRow key={i.id} item={i} />
              ))}
              {!rows.length && <p className="empty">No sources match these filters.</p>}
            </div>
            <p className="audit-note">
              Each run checks the selected snapshot locally. Retracted reports are retained for
              historical review. Arithmetic alone cannot establish study quality.
            </p>
          </>
        ))}
    </section>
  );
}
function AuditRow({ item: i }: { item: Entry }) {
  const a = i.audit;
  const total = a ? a.matched + a.review + a.unassessed : 0;
  return (
    <a
      className="audit-line"
      href={
        i.table_count
          ? auditURL(i.id, i.revision, a?.uid)
          : "?view=library&source=" + i.id + "&v=" + i.revision
      }
    >
      <div>
        <div className="row-info">
          <small>
            {i.venue} · {i.id.startsWith("NCT") ? "" : "PMID "}
            {i.id} · v{i.revision}
          </small>
          <Flags value={i.status} />
        </div>
        <strong>{i.title}</strong>
      </div>
      <div className="row-status">
        {a ? (
          <>
            {a.review > 0 && <b className="amber">{a.review} to review</b>}
            <span>
              {total
                ? a.matched + " consistent" + (a.unassessed ? " · " + a.unassessed + " unassessed" : "")
                : "No recognized cells"}
            </span>
            {a.limited && <b className="amber">Partial run</b>}
            {!!a.inconclusive && <b className="amber">PubBug incomplete</b>}
          </>
        ) : i.table_count ? (
          <b>Ready to run</b>
        ) : (
          <span>{labels[i.coverage]} · No tables</span>
        )}
      </div>
      <small>
        {a
          ? displayDate(a.created)
          : i.table_count
            ? i.table_count + (i.table_count === 1 ? " table" : " tables")
            : "Open reader"}
      </small>
      <ChevronRight size={17} />
    </a>
  );
}

type Route = { id: string; revision: number; uid: string | null; initial: number };
function RunView({ id, revision, uid, initial }: Route) {
  const [detail, setDetail] = useState<AuditView>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const active = useRef(false);
  useEffect(() => {
    active.current = true;
    const controller = new AbortController();
    get<AuditView>(detailURL(id, revision, uid), { signal: controller.signal })
      .then(setDetail)
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => {
      active.current = false;
      controller.abort();
    };
  }, [id, revision, uid]);
  async function execute() {
    setError("");
    setBusy(true);
    try {
      const result = await run(id, revision);
      if (!active.current) return;
      location.assign(auditURL(id, revision, result.uid));
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }
  const doc = detail?.source;
  const report = detail?.report;
  const canRun = !!doc?.table_count;
  const retracted = doc?.status === "retracted" || detail?.latest.status === "retracted";
  return (
    <section className="section audits run-view">
      <div className="between audit-tools">
        <a className="action" href={queue}>
          <ArrowLeft size={16} />
          All audits
        </a>
        <div className="run-buttons">
          {detail && detail.history.length > 0 && (
            <select
              aria-label="Run history"
              value={detail.uid ?? ""}
              onChange={(e) => {
                const h = detail.history.find((h) => h.uid === e.target.value);
                if (h) location.assign(auditURL(id, h.revision, h.uid));
              }}
            >
              {!report && <option value="">Previous runs</option>}
              {detail.history.map((h, i) => (
                <option value={h.uid} key={h.uid}>
                  Run {detail.history.length - i} · v{h.revision} · {stamp(h.created)}
                </option>
              ))}
            </select>
          )}
          {detail?.uid && (
            <a className="outline" href={detailURL(id, revision, detail.uid) + "&download=1"} download>
              <Download size={15} />
              Export run
            </a>
          )}
          {canRun && (
            <button className="export" onClick={execute} disabled={busy}>
              {busy ? <LoaderCircle className="spin" size={15} /> : <RefreshCw size={15} />}
              {busy ? "Running…" : report ? "Run again" : "Run checks"}
            </button>
          )}
        </div>
      </div>
      {error && <Problem message={error} />}
      {!detail && !error && <p role="status">Opening audit…</p>}
      {detail && doc && (
        <>
          <div className="row-info">
            <small>
              {[doc.venue, doc.published.slice(0, 4)].filter(Boolean).map((value) => value + " · ")}
              {id.startsWith("NCT") ? "" : "PMID "}
              {id} · Saved v{revision}
            </small>
            <Flags value={doc.status} />
            <a href={"?view=library&source=" + id + "&v=" + revision}>
              Open source <ChevronRight size={13} />
            </a>
          </div>
          <h1>{doc.title}</h1>
          {retracted && (
            <p className="retraction-note">Retracted publication · Historical review only</p>
          )}
          {detail.latest.revision !== revision && (
            <p className="caution">
              You are inspecting a previous source version.{" "}
              <a href={auditURL(id, detail.latest.revision)}>Open latest version</a>
            </p>
          )}
          {!report ? (
            <div className="panel before-run">
              <Table2 size={25} />
              <h2>
                {canRun
                  ? "Ready to audit " +
                    doc.table_count +
                    " extracted " +
                    (doc.table_count === 1 ? "table" : "tables")
                  : "No tables available"}
              </h2>
              <p>
                {canRun
                  ? "Run checks to save a reproducible snapshot of recognized cells. The calculation runs locally."
                  : "This source version has no extracted article tables. Its numerical results are unassessed."}
              </p>
            </div>
          ) : initial !== 0 && (!uid || !report.checks[initial - 1]) ? (
            <p role="alert" className="problem">
              This link does not identify a check in a saved run.{" "}
              <a href={auditURL(id, revision, detail.uid)}>Open the run</a>
            </p>
          ) : (
            <Findings retracted={retracted} report={report} uid={detail.uid!} initial={initial} />
          )}
        </>
      )}
    </section>
  );
}
