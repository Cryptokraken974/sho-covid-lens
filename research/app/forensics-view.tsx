"use client";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  Check,
  ChevronRight,
  CircleAlert,
  Download,
  FileSearch,
  Files,
  Fingerprint,
  Image as ImageIcon,
  Info,
  LoaderCircle,
  LockKeyhole,
  Play,
  ScanSearch,
  ShieldCheck,
  Sparkles,
  Table2,
} from "lucide-react";
import { displayDate, num } from "./common";
import { Flags, labels } from "./source-ui";
import { auditURL } from "./client";
import type { Command, Finding, ForensicView, Media, Reference } from "./forensics";
import { PrivateFiles } from "./private-files";

const api = "/api/v1/forensics",
  base = "?view=integrity&mode=forensics";
const topic = {
  arithmetic: "Arithmetic",
  coherence: "Statistics",
  reuse: "Data reuse",
  figures: "Images",
};
const outcomes = {
  confirm: "Observation confirmed",
  dismiss: "Dismissed",
  defer: "More evidence requested",
};
const imageLink = (hash: string) => api + "?hash=" + hash;
const paperLink = (p: { id: string; revision: number }) =>
  "?view=library&source=" + p.id + "&v=" + p.revision;
const tabs = ["Findings", "Papers", "Figures"] as const;
type Tab = (typeof tabs)[number];

async function request<T>(args: string | Command, signal?: AbortSignal): Promise<T> {
  const res = await fetch(api + (typeof args === "string" ? args : ""), {
    signal,
    cache: "no-store",
    ...(typeof args === "string"
      ? {}
      : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(args) }),
  });
  const body = await res.json();
  if (!res.ok) throw Error(body.error || "Unable to load the report.");
  return body;
}
export function IntegrityMenu({ active }: { active: "conduct" | "forensics" | "private" }) {
  return (
    <div className="fx-switch" aria-label="Integrity tools">
      <a href="?view=integrity" aria-current={active === "conduct" ? "page" : undefined}>
        <ShieldCheck size={16} />
        Trial conduct
      </a>
      <a href={base} aria-current={active === "forensics" ? "page" : undefined}>
        <Fingerprint size={16} />
        Forensics
      </a>
      <a href={base + "&private=1"} aria-current={active === "private" ? "page" : undefined}>
        <LockKeyhole size={15} />
        Private files
      </a>
    </div>
  );
}

export function Forensics() {
  const personal = new URLSearchParams(location.search).get("private") === "1";
  return (
    <section className="protocols fx">
      <IntegrityMenu active={personal ? "private" : "forensics"} />
      {personal ? <PrivateFiles /> : <LibraryScan />}
    </section>
  );
}
function LibraryScan() {
  const [initial] = useState(() => new URLSearchParams(location.search));
  const [view, setView] = useState<ForensicView>(),
    [busy, setBusy] = useState(""),
    [error, setError] = useState(""),
    [notice, setNotice] = useState("");
  const [tab, setTab] = useState<Tab>(
      initial.get("tab") === "Figures"
        ? "Figures"
        : initial.get("tab") === "Papers"
          ? "Papers"
          : "Findings",
    ),
    [selected, setSelected] = useState(initial.get("finding"));
  const active = useRef(false);
  const picked = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const button = picked.current,
      list = button?.parentElement;
    if (button && list && list.scrollWidth > list.clientWidth) {
      list.scrollLeft +=
        button.getBoundingClientRect().left -
        list.getBoundingClientRect().left -
        (list.clientWidth - button.offsetWidth) / 2;
    }
  }, [selected, tab, view]);
  useEffect(() => {
    const ctrl = new AbortController();
    active.current = true;
    const uid = initial.get("uid");
    request<ForensicView>(uid ? "?uid=" + encodeURIComponent(uid) : "", ctrl.signal)
      .then(setView)
      .catch((e) => {
        if (!ctrl.signal.aborted) setError(e.message);
      });
    return () => {
      active.current = false;
      ctrl.abort();
    };
  }, [initial]);
  function address(uid: string | null, pane: Tab, id?: string | null) {
    const q = new URLSearchParams();
    if (uid) q.set("uid", uid);
    if (pane !== "Findings") q.set("tab", pane);
    if (id && pane === "Findings") q.set("finding", id);
    history.replaceState(null, "", base + (q.size ? "&" + q : ""));
  }
  async function submit(cmd: Command) {
    if (busy) return;
    setBusy(
      cmd.action === "collect"
        ? "Collecting the versioned PMC file…"
        : cmd.action === "run"
          ? cmd.ai
            ? "Running checks and finding context with local AI…"
            : "Replaying tables and comparing figures…"
          : "Saving decision…",
    );
    setError("");
    setNotice("");
    try {
      if (cmd.action === "collect") {
        await request(cmd);
        const latest = await request<ForensicView>("");
        if (!active.current) return;
        setView(latest);
        setSelected(null);
        address(null, "Figures");
        setNotice("Figure archived. Run checks to include the new file.");
      } else {
        const next = await request<ForensicView>(cmd);
        if (!active.current) return;
        setView(next);
        if (cmd.action === "run") {
          setTab("Findings");
          setSelected(null);
          address(next.uid, "Findings");
          setNotice(
            cmd.ai && !next.report?.ai
              ? "Report saved. No matching context passages were available for the model."
              : "Report saved with the exact source versions.",
          );
        } else setNotice("Decision recorded.");
      }
    } catch (e) {
      if (active.current) setError((e as Error).message);
    } finally {
      if (active.current) setBusy("");
    }
  }
  if (!view)
    return error ? (
      <p className="problem" role="alert">
        {error} <a href={base}>Current library</a>
      </p>
    ) : (
      <p role="status">Reading paper and figure versions…</p>
    );
  const { uid, manifest: m, report: r } = view,
    coverage = r?.coverage;
  const all = r?.findings ?? [],
    chosen = all.find((f) => f.key === selected) ?? all[0];
  const items = m.papers,
    media = m.media,
    available = media.filter((x) => x.hash).length;
  const count = items.reduce((n, x) => n + x.table_count, 0);
  const priority = all.filter((x) => x.state === "review").length;
  const limited = coverage && Object.values(coverage).some((c) => c.limited);
  const run = (ai: boolean) => submit({ action: "run", basis: view.basis, ai });
  const current = !view.stale;
  return (
    <>
      <div className="pr-mast between">
        <div>
          <h1>Research forensics</h1>
          <p>
            Check published numbers, repeated results and figure similarities. Each lead needs a source
            review.
          </p>
        </div>
        {current && !!items.length && (
          <div className="pr-actions">
            <button className="outline" disabled={!!busy} onClick={() => run(false)}>
              <Play size={14} />
              Run checks
            </button>
            <button className="ig-primary" disabled={!!busy} onClick={() => run(true)}>
              {busy ? <LoaderCircle className="spin" size={16} /> : <Sparkles size={16} />}Run with local
              AI
            </button>
          </div>
        )}
      </div>
      {(busy || notice) && (
        <p role="status" className="fx-info">
          {busy || notice}
        </p>
      )}
      {error && (
        <p role="alert" className="problem">
          {error}
        </p>
      )}
      {view.stale && (
        <p className="fx-info">
          This report uses earlier evidence. <a href={base}>Open the current library</a>
        </p>
      )}
      <div className="fx-counts panel">
        <Metric
          icon={<Files />}
          label="Research papers"
          number={items.length}
          detail={items.filter((x) => x.coverage === "full_text").length + " with full text"}
        />
        <Metric
          icon={<Table2 />}
          label="Published tables"
          number={count}
          detail={coverage ? num(coverage.arithmetic.checked) + " numerical checks" : "Awaiting checks"}
        />
        <Metric
          icon={<ScanSearch />}
          label="Table comparisons"
          number={coverage ? num(coverage.reuse.checked) : "—"}
          detail={
            coverage
              ? num(coverage.coherence.checked) + " statistical checks"
              : "Within and across papers"
          }
        />
        <Metric
          icon={<ImageIcon />}
          label="Figures screened"
          number={coverage ? coverage.figures.scanned + " / " + media.length : "—"}
          detail={
            coverage
              ? num(coverage.figures.checked) + " image comparisons"
              : available + " files available"
          }
        />
      </div>
      <div className="fx-controls between">
        <div className="fx-tabs">
          {tabs.map((t, i) => (
            <button
              disabled={!!busy}
              key={t}
              aria-pressed={tab === t}
              onClick={() => {
                setTab(t);
                address(uid, t, selected);
              }}
            >
              {t}
              <small>{[all.length, items.length, media.length][i]}</small>
            </button>
          ))}
        </div>
        <div className="pr-actions">
          {!!view.history.length && (
            <select
              aria-label="Forensic history"
              disabled={!!busy}
              value={uid ?? ""}
              onChange={(e) => location.assign(base + (e.target.value ? "&uid=" + e.target.value : ""))}
            >
              <option value="">Current sources</option>
              {view.history.map((h, i) => (
                <option key={h.uid} value={h.uid}>
                  #{view.history.length - i} · {h.model ? "AI + checks" : "Checks"} ·{" "}
                  {displayDate(h.created)}
                </option>
              ))}
            </select>
          )}
          {uid && (
            <a href={api + "?uid=" + uid + "&download=1"} download>
              <Download size={15} />
              Export JSON
            </a>
          )}
        </div>
      </div>
      {(limited || m.omitted > 0) && (
        <p className="fx-info">
          Coverage limits reached.{" "}
          {m.omitted > 0 ? m.omitted + " additional papers are outside this run." : ""} See run details
          below.
        </p>
      )}
      {tab === "Papers" ? (
        <Papers view={view} />
      ) : tab === "Figures" ? (
        <Gallery
          media={media}
          scanned={coverage?.figures.scanned ?? 0}
          canCollect={current && !busy}
          collect={(ref) =>
            submit({ action: "collect", id: ref.id, revision: ref.revision, filename: ref.filename })
          }
        />
      ) : !r || !chosen ? (
        <div className="fx-empty panel">
          <FileSearch size={30} />
          <h2>
            {!items.length
              ? "Add papers to start"
              : !r
                ? "Ready to compare this library"
                : "No leads from the completed checks"}
          </h2>
          <p>
            {!items.length ? (
              <a href="?view=library">Open source library</a>
            ) : !r ? (
              "Run the checks on saved materials. Local AI can also find passages that may explain a match."
            ) : (
              "Check the source coverage below. Missing inputs and unrecognized patterns can leave problems undetected."
            )}
          </p>
        </div>
      ) : (
        <div className="fx-layout">
          <aside className="fx-queue">
            <div className="between">
              <b>Review queue</b>
              <small>{priority} to check</small>
            </div>
            {all.map((item) => (
              <button
                key={item.key}
                ref={chosen.key === item.key ? picked : null}
                aria-pressed={chosen.key === item.key}
                disabled={!!busy}
                onClick={() => {
                  setSelected(item.key);
                  address(uid, "Findings", item.key);
                  setNotice("");
                }}
              >
                <span className="between">
                  <Badge state={item.state} />
                  <small>{topic[item.topic]}</small>
                </span>
                <b>{item.title}</b>
                <span>{item.summary}</span>
                <small>
                  {view.decisions.some((n) => n.finding === item.key) ? "Reviewed · " : ""}PMID{" "}
                  {Array.from(new Set(item.evidence.map((e) => e.id))).join(" · ")}
                </small>
              </button>
            ))}
            <a href={base + "&private=1"}>
              <LockKeyhole size={15} />
              Check private files <ChevronRight size={14} />
            </a>
          </aside>
          <FindingCard key={chosen.key + uid} view={view} item={chosen} busy={!!busy} submit={submit} />
        </div>
      )}
      {r && coverage && (
        <details className="fx-log panel">
          <summary>
            Run details and limits · v{m.version} · {uid?.slice(0, 10)}
          </summary>
          <p>
            Includes the latest archived editions of research papers, including retracted reports for
            historical review. Corrections and notices remain in the source library.
          </p>
          <p>
            PubBug · {coverage.arithmetic.replays} replays, {coverage.arithmetic.failed} inconclusive.
            Another {coverage.arithmetic.unassessed} numerical candidates were unassessed. The
            statistical checks compare supported groups and reported precision.
          </p>
          <p>
            Compared eligible numerical blocks and {coverage.identifiers.checked} distinct trial or
            dataset identifiers. Figure analysis used {coverage.figures.decoder || "no decoder"} with a
            maximum of 12 stored raster figures at 640 pixels per side. Unavailable figures and patient
            records are outside the archive scan.
          </p>
          {limited && (
            <p>
              Incomplete searches ·{" "}
              {Object.entries(coverage)
                .filter(([, v]) => v.limited)
                .map(([k]) => k)
                .join(", ")}
              . This includes bounded searches and low-information inputs.
            </p>
          )}
          <p>
            {r.ai
              ? "Local model " +
                r.ai.model +
                " searched selected passages for " +
                r.ai.entries.length +
                " leads. Suggestions may be wrong."
              : "No model suggestions in this report."}{" "}
            The downloadable record includes the original references and hashes. Findings cannot
            establish intent or misconduct.
          </p>
        </details>
      )}
    </>
  );
}
function Metric({
  icon,
  label,
  number,
  detail,
}: {
  icon: React.ReactNode;
  label: string;
  number: number | string;
  detail: string;
}) {
  return (
    <div>
      <span>
        {icon}
        {label}
      </span>
      <b>{number}</b>
      <small>{detail}</small>
    </div>
  );
}
export function Badge({ state }: { state: "context" | "review" }) {
  return (
    <span className={"fx-badge " + state}>
      {state === "review" ? <CircleAlert size={14} /> : <Info size={14} />}
      {state === "review" ? "Review" : "Context"}
    </span>
  );
}
function Papers({ view }: { view: ForensicView }) {
  return (
    <section className="fx-papers panel">
      <h2>Source coverage</h2>
      {view.manifest.papers.map((p) => (
        <article key={p.id}>
          <div>
            <small>
              PMID {p.id} · v{p.revision} · {p.published} <Flags value={p.status} />
            </small>
            <a href={paperLink(p)}>
              {p.title} <ArrowUpRight size={14} />
            </a>
          </div>
          <span>
            {labels[p.coverage]}
            {p.coverage !== "full_text" ? " only" : ""}
          </span>
          {p.table_count ? (
            <a href={auditURL(p.id, p.revision)}>
              {p.table_count} tables <ArrowUpRight size={14} />
            </a>
          ) : (
            <small>No tables</small>
          )}
        </article>
      ))}
    </section>
  );
}
function Gallery({
  media,
  scanned,
  canCollect,
  collect,
}: {
  media: Media[];
  scanned: number;
  canCollect: boolean;
  collect: (m: Media) => void;
}) {
  let seen = 0;
  return (
    <>
      <p className="fx-info">
        Only retrieved figure files can be compared. A missing file may be unavailable from the public
        PMC package. Compare other images in <a href={base + "&private=1"}>Private files</a>.
      </p>
      <div className="fx-gallery">
        {media.map((m, i) => (
          <article key={i} className="panel">
            {m.hash ? (
              <a href={imageLink(m.hash)} target="_blank" rel="noreferrer">
                <img src={imageLink(m.hash)} loading="lazy" alt={m.label + " from PMID " + m.id} />
              </a>
            ) : (
              <div>
                <ImageIcon size={28} />
                No image file
              </div>
            )}
            <section>
              <small>
                <a href={paperLink(m)}>PMID {m.id}</a> · {m.label}
              </small>
              <p>{m.caption || m.filename}</p>
              {m.hash ? (
                <b>
                  <Check size={15} /> {++seen <= scanned ? "Screened" : "Archived only"}
                </b>
              ) : m.url ? (
                <button className="action" disabled={!canCollect} onClick={() => collect(m)}>
                  <Download size={15} />
                  Fetch from PMC
                </button>
              ) : (
                <small>Unsupported reference</small>
              )}
            </section>
          </article>
        ))}
      </div>
    </>
  );
}
function FindingCard({
  view,
  item,
  busy,
  submit,
}: {
  view: ForensicView;
  item: Finding;
  busy: boolean;
  submit: (c: Command) => void;
}) {
  const notes = view.decisions.filter((n) => n.finding === item.key);
  const entry = view.report?.ai?.entries.find((e) => e.finding === item.key);
  const ai = entry?.choice ? entry.passages[entry.choice - 1] : null;
  const ids = Array.from(new Set(item.evidence.map((e) => e.id)));
  const evidence = item.evidence,
    half = evidence.length / 2,
    paired = item.rule.startsWith("table-") && Number.isInteger(half);
  return (
    <section className="fx-card panel">
      <div className="between">
        <span className="fx-type">
          <Fingerprint size={17} />
          {topic[item.topic]}
        </span>
        <Badge state={item.state} />
      </div>
      <h2>{item.title}</h2>
      <p>{item.summary}</p>
      {ids.map((id) => {
        const p = view.manifest.papers.find((x) => x.id === id)!;
        return (
          <div className="fx-source" key={id}>
            <Flags value={p.status} />
            <a href={paperLink(p)}>
              {p.title} <ArrowUpRight size={14} />
            </a>
          </div>
        );
      })}
      <h3>Source evidence</h3>
      {paired ? (
        <Comparison entries={evidence} />
      ) : (
        <div className="fx-evidence">
          {evidence.map((e, i) => (
            <Evidence key={i} entry={e} />
          ))}
        </div>
      )}
      <div className="fx-why">
        <b>What to verify</b>
        <p>{item.detail}</p>
      </div>
      {ai && (
        <div className="fx-ai">
          <b>
            <Sparkles size={14} /> Passage suggested by {view.report?.ai?.model}
          </b>
          <p>{ai.text}</p>
          <small>
            PMID {ai.id} · {ai.locator} · Check the original context
          </small>
        </div>
      )}
      <details key={notes.length} className="pr-note">
        <summary>Record decision</summary>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            submit({
              action: "decide",
              uid: view.uid!,
              finding: item.key,
              decision: f.get("decision") as "confirm" | "defer" | "dismiss",
              reviewer: String(f.get("reviewer")),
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
              <option value="defer">Request more evidence</option>
              <option value="confirm">Confirm observation</option>
              <option value="dismiss">Dismiss observation</option>
            </select>
          </label>
          <label>
            Reason and evidence
            <textarea required maxLength={3000} rows={3} name="rationale" />
          </label>
          <small>Saved to the shared report. Earlier decisions remain visible.</small>
          <button disabled={busy} className="ig-primary">
            Save decision
          </button>
        </form>
      </details>
      {notes.map((n) => (
        <div className="fx-note" key={n.id}>
          <b>{outcomes[n.decision]}</b> · {n.reviewer} · {displayDate(n.created)}
          <p>{n.rationale}</p>
        </div>
      ))}
    </section>
  );
}
export function Region({
  src,
  box,
  width,
  height,
}: {
  src: string;
  box: { x: number; y: number; width: number; height: number };
  width: number;
  height: number;
}) {
  return (
    <div className="fx-region">
      <img src={src} alt="Compared panel with a marked region" />
      <span
        style={{
          left: (box.x / width) * 100 + "%",
          top: (box.y / height) * 100 + "%",
          width: (box.width / width) * 100 + "%",
          height: (box.height / height) * 100 + "%",
        }}
      />
    </div>
  );
}
function Evidence({ entry: e }: { entry: Reference }) {
  return (
    <div className="fx-cell">
      <small>
        PMID {e.id} · {e.locator}
      </small>
      {e.image && e.box && e.sourceWidth && e.sourceHeight && (
        <a href={imageLink(e.image)} target="_blank" rel="noreferrer">
          <Region src={imageLink(e.image)} box={e.box} width={e.sourceWidth} height={e.sourceHeight} />
        </a>
      )}
      <p>{e.text}</p>
    </div>
  );
}

function Comparison({ entries }: { entries: Reference[] }) {
  const half = entries.length / 2;
  function heading(ref: Reference) {
    const table = ref.locator.split(" · ")[0].replace(/^table-wrap\[(\d+)\].*/, "Table $1");
    return (
      <>
        <small>PMID {ref.id}</small>
        {table}
      </>
    );
  }
  const rows = entries.slice(0, half);
  return (
    <>
      <div className="fx-compare">
        <table>
          <thead>
            <tr>
              <th>Match</th>
              <th>{heading(entries[0])}</th>
              <th>{heading(entries[half])}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((entry, i) => {
              const next = entries[half + i],
                stamp = entry.locator.match(/\b(hours?|days?|weeks?|months?|years?)\s*(\d{1,4})\b/i);
              return (
                <tr key={i}>
                  <th>
                    {stamp && next.locator.includes(stamp[0])
                      ? stamp[1] + " " + stamp[2]
                      : "Cell " + (i + 1)}
                  </th>
                  <td>{entry.text}</td>
                  <td>{next.text}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <details className="fx-addresses">
        <summary>Show all {entries.length} source addresses</summary>
        <div className="fx-pair">
          {rows.map((a, i) => (
            <div key={i}>
              <Evidence entry={a} />
              <Evidence entry={entries[half + i]} />
            </div>
          ))}
        </div>
      </details>
    </>
  );
}
