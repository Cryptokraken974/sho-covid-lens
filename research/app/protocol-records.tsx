"use client";
import { useEffect, useState, useRef } from "react";
import { ChevronLeft, ChevronRight, Download, FileText, Search, Upload } from "lucide-react";
import { displayDate, External, human } from "./common";
import type { Review, ProtocolView, Plan } from "./protocol";
import type { Action, OpenPage } from "./protocols";
import { api, docURL, fetchReview, version, fileURL } from "./protocol-client";

export function Editions({ data, busy, act }: { data: ProtocolView; busy: boolean; act: Action }) {
  const [article, setArticle] = useState(data.articles[0].revision);
  const [selection, setSelection] = useState(data.editions[0].token);
  const [baseline, setBaseline] = useState("");
  const [fileError, setFileError] = useState("");
  const selected = data.editions.find((s) => s.token === selection)!;
  const earlier = data.editions.filter((s) => s.posted && s.posted < selected.posted);
  const nct = data.trial.id;
  function upload(file?: File) {
    if (!file) return;
    if (!file.size || file.size > 4194304) {
      setFileError("Choose one nonempty registration JSON file up to 4 MiB.");
      return;
    }
    setFileError("");
    const reader = new FileReader();
    reader.onload = () => {
      void act({ action: "history", nct, data: String(reader.result).split(",")[1] });
    };
    reader.onerror = () => setFileError("The selected file could not be read.");
    reader.readAsDataURL(file);
  }
  return (
    <div className="pr-setup">
      <h4>Compare versions</h4>
      <div className="pr-versions">
        <label>
          Paper
          <select value={article} onChange={(e) => setArticle(Number(e.target.value))}>
            {data.articles.map((a) => (
              <option key={a.revision} value={a.revision}>
                v{a.revision} · {displayDate(a.captured)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Registry edition
          <select
            value={selection}
            onChange={(e) => {
              setSelection(e.target.value);
              setBaseline("");
            }}
          >
            {data.editions.map((s) => (
              <option key={s.token} value={s.token}>
                {version(s)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Earlier edition
          <select
            value={baseline}
            onChange={(e) => setBaseline(e.target.value)}
            disabled={!earlier.length}
          >
            <option value="">
              {earlier.length ? "No earlier comparison" : "No earlier file available"}
            </option>
            {earlier.map((s) => (
              <option key={s.token} value={s.token}>
                {version(s)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <small>
        Dates on registry editions are posting dates. Document links come from local registration v
        {data.trial.revision}.
      </small>
      <div className="pr-actions">
        <button
          className="export"
          disabled={busy}
          onClick={() =>
            act({
              action: "save",
              pmid: data.articles[0].id,
              nct,
              article,
              registry: data.trial.revision,
              selection,
              baseline,
            })
          }
        >
          Save comparison
        </button>
        <label className="outline pr-upload">
          <Upload size={15} />
          Import dated JSON
          <input
            type="file"
            accept=".json,application/json"
            disabled={busy}
            aria-label="Import dated JSON"
            onChange={(e) => {
              upload(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
        </label>
        <External url={data.trial.url + "?tab=history"}>Official history</External>
      </div>
      <small>
        Import a preserved ClinicalTrials.gov v2 study file for {nct} up to 4 MiB. The original,
        including any public contacts, stays in local storage. Verify its origin independently.
      </small>
      {fileError && (
        <p role="alert" className="problem">
          {fileError}
        </p>
      )}
    </div>
  );
}
type Measure = Review["registered"][number];
function MeasureView({ item }: { item: Measure | null }) {
  if (!item) return <small>Absent or unmatched in this edition</small>;
  return (
    <div>
      <small>
        {item.role && human(item.role)}
        {item.time && " · " + item.time}
      </small>
      <b>{item.measure || "Unnamed outcome"}</b>
      {item.description && (
        <details>
          <summary>Definition</summary>
          <p>{item.description}</p>
        </details>
      )}
      <small>{item.locator.replace("protocolSection.", "")}</small>
    </div>
  );
}
export function Registered({ report: r }: { report: Review }) {
  const [q, setQ] = useState("");
  const rows = r.registered.filter((m) =>
    [m.measure, m.description, m.time, m.role].join(" ").toLowerCase().includes(q.trim().toLowerCase()),
  );
  return (
    <article className="panel pr-card">
      <div className="between">
        <h3>Registered outcomes</h3>
        <label className="search">
          <Search size={16} />
          <input
            aria-label="Search registered outcomes"
            type="search"
            value={q}
            placeholder="Find an outcome…"
            onChange={(e) => setQ(e.target.value)}
          />
        </label>
      </div>
      <p>
        {version(r.selected)} · {rows.length} of {r.registered.length} measures. Some may refer to other
        arms, cohorts or diseases.
      </p>
      {rows.map((m) => (
        <div className="passage" key={m.locator}>
          <MeasureView item={m} />
        </div>
      ))}
      {!rows.length && <p className="pr-empty">No registered outcomes to display.</p>}
    </article>
  );
}
export function Changes({
  report: r,
  configure,
  openPage,
}: {
  report: Review;
  configure: () => void;
  openPage: OpenPage;
}) {
  const timeline = [
    ["Study start", r.started],
    ["First posted", r.first_posted],
    ["Primary completion", r.completed],
    ["Earlier edition", r.baseline?.posted || ""],
    ["Selected edition submitted", r.selected.submitted],
    ["Selected edition posted", r.selected.posted],
    ["Paper published", r.paper.published],
    ...r.plans.map((p) => [p.filename + " · document date", p.date]),
  ]
    .filter((row) => row[1])
    .sort((a, b) => a[1].localeCompare(b[1]));
  return (
    <article className="panel pr-card">
      <div className="between">
        <h3>Registration timeline</h3>
        <button className="outline" onClick={configure}>
          Compare editions
        </button>
      </div>
      <p>First posting dates the public record. The selected edition may contain later amendments.</p>
      <ol className="pr-dates">
        {timeline.map(([label, day]) => (
          <li key={label}>
            <small>{day.length === 10 ? displayDate(day) : day}</small>
            <b>{label}</b>
          </li>
        ))}
      </ol>
      {r.first_posted && r.started && r.first_posted > r.started && (
        <div className="caution">
          This record was first posted after the recorded study start. Check other registries and dated
          protocols before inferring when the plan was set.
        </div>
      )}
      {r.plans.flatMap((p) => {
        const versions = p.saved?.versions ?? [];
        const excerpts = p.saved?.passages.filter((s) => s.topic === "changes") ?? [];
        const pages = new Set([...versions, ...excerpts].map((s) => s.page));
        return Array.from(pages, (page) => {
          const rows = versions.filter((v) => v.page === page);
          return (
            <div className="passage" key={p.filename + page}>
              {rows.length ? (
                <>
                  <h4>Primary endpoint by protocol version</h4>
                  <small>
                    {p.filename} · Page {page} · Dates reported in the document
                  </small>
                  <table className="pr-version-table">
                    <thead>
                      <tr>
                        <th>Version</th>
                        <th>Date</th>
                        <th>Primary endpoint</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((v) => (
                        <tr key={v.version}>
                          <th scope="row">{v.version}</th>
                          <td>{displayDate(v.date)}</td>
                          <td>{v.endpoint}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  <p>
                    Read the definitions and footnotes on the source page. This table alone cannot
                    establish when each version was publicly available.
                  </p>
                </>
              ) : (
                <>
                  <small>Potential amendment reference · {p.filename}</small>
                  <p>{excerpts.find((s) => s.page === page)?.text}</p>
                </>
              )}
              <button className="action" onClick={() => openPage(p, page)}>
                Read page {page}
                <ChevronRight size={14} />
              </button>
            </div>
          );
        });
      })}
      {!r.baseline ? (
        <div className="caution">
          No earlier edition was compared. Add a dated registry file or choose an earlier local capture
          to check for changes.
        </div>
      ) : (
        <>
          <h3>Changes between editions</h3>
          <p>
            These are differences in fields. Renaming or incomplete records can produce unmatched
            entries. A change does not establish when or why a decision was made.
          </p>
          <div className="pr-actions">
            <a href={fileURL(r.trial.id, r.baseline)} download>
              Earlier JSON · {version(r.baseline)}
            </a>
            <a href={fileURL(r.trial.id, r.selected)} download>
              Selected JSON · {version(r.selected)}
            </a>
          </div>
          {!r.differences.length && (
            <p className="saved-msg">
              No differences found in the outcome, masking and eligibility fields checked.
            </p>
          )}
          {r.differences.map((d, i) => (
            <div className="passage" key={i}>
              <h4>{d.field}</h4>
              <div className="pr-compare">
                <div>
                  <h4>Earlier</h4>
                  <MeasureView item={d.before} />
                </div>
                <div>
                  <h4>Selected</h4>
                  <MeasureView item={d.after} />
                </div>
              </div>
            </div>
          ))}
        </>
      )}
    </article>
  );
}

type DocProps = {
  report: Review;
  available: Plan[];
  initial: { filename: string; page: number };
  busy: boolean;
  act: Action;
  current: number;
  configure: () => void;
};
export function Documents({ report: r, available, initial, busy, act, current, configure }: DocProps) {
  const [chosen, setChosen] = useState(initial);
  const picked = r.plans.find((p) => p.filename === chosen.filename && p.saved);
  const nct = r.trial.id;
  return (
    <article className="panel pr-card">
      <h3>Protocols and analysis plans</h3>
      <p>
        Documents linked by registration v{r.trial.revision}. Verify the trial arm and the effective
        date. Upload and document dates can differ.
      </p>
      {!r.plans.length && (
        <p className="pr-empty">
          No supported protocol or statistical plan PDFs were listed on this registry version. Check the
          paper’s supplements.
        </p>
      )}
      {r.plans.map((p) => (
        <div key={p.filename} className="passage">
          <h4>
            <FileText size={16} />
            {p.label}
          </h4>
          <small>
            Document {p.date || "undated"} · Uploaded {p.uploaded.slice(0, 10) || "unknown"} ·{" "}
            {p.filename}
          </small>
          <div className="pr-actions">
            {p.saved ? (
              <>
                <button className="outline" onClick={() => setChosen({ filename: p.filename, page: 1 })}>
                  Read {p.saved.pages} pages
                </button>
                <a href={api + "?" + docURL(nct, r.trial.revision, p)} download>
                  <Download size={15} />
                  Saved PDF
                </a>
              </>
            ) : r.trial.revision === current &&
              available.some((x) => x.filename === p.filename && x.saved) ? (
              <button className="action" onClick={configure}>
                Saved · Update comparison
              </button>
            ) : (
              <button
                className="outline"
                disabled={busy}
                onClick={() =>
                  act({ action: "collect", nct, registry: r.trial.revision, filename: p.filename })
                }
              >
                Collect PDF
              </button>
            )}
            <External url={p.url}>Provider PDF</External>
          </div>
          {p.saved && (
            <details>
              <summary>File details</summary>
              <p>
                {p.saved.readable} pages with extracted text · {p.saved.extractor}
              </p>
              <small>PDF SHA-256 · {p.saved.hash}</small>
            </details>
          )}
        </div>
      ))}
      {picked && (
        <Pages
          key={picked.filename}
          plan={picked}
          nct={nct}
          registry={r.trial.revision}
          initial={chosen.page}
        />
      )}
    </article>
  );
}
function Pages({
  plan,
  nct,
  registry,
  initial,
}: {
  plan: Plan;
  nct: string;
  registry: number;
  initial: number;
}) {
  const [pages, setPages] = useState<string[]>([]),
    [error, setError] = useState("");
  const [q, setQ] = useState(""),
    [page, setPage] = useState(initial);
  const anchor = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const c = new AbortController();
    fetchReview<{ hash: string; pages: string[] }>(docURL(nct, registry, plan, "pages"), c.signal)
      .then((data) => {
        if (data.hash !== plan.saved?.hash)
          throw new Error("The document hash differs from the saved evidence.");
        setPages(data.pages);
        anchor.current?.scrollIntoView({ block: "start" });
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(e.message);
      });
    return () => c.abort();
  }, [nct, registry, plan]);
  const matches = pages
    .map((text, i) => ({ text, i: i + 1 }))
    .filter((p) => p.text.toLowerCase().replace(/\s+/g, " ").includes(q.trim().toLowerCase()));
  const index = Math.max(
    0,
    matches.findIndex((m) => m.i === page),
  );
  const target = matches[index];
  return (
    <div className="pr-pages" ref={anchor}>
      <h4>{plan.filename}</h4>
      <div className="between">
        <label className="search">
          <Search size={16} />
          <input
            aria-label="Search PDF pages"
            type="search"
            placeholder="Search PDF pages…"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
          />
        </label>
        <div className="pr-actions">
          <button
            className="iconbtn"
            aria-label="Previous page"
            disabled={!index}
            onClick={() => setPage(matches[index - 1].i)}
          >
            <ChevronLeft size={17} />
          </button>
          {target && (
            <select
              aria-label="PDF page"
              value={target.i}
              onChange={(e) => setPage(Number(e.target.value))}
            >
              {matches.map((m) => (
                <option value={m.i} key={m.i}>
                  Page {m.i}
                </option>
              ))}
            </select>
          )}
          <button
            className="iconbtn"
            aria-label="Next page"
            disabled={index >= matches.length - 1}
            onClick={() => setPage(matches[index + 1].i)}
          >
            <ChevronRight size={17} />
          </button>
        </div>
      </div>
      {error ? (
        <p role="alert" className="problem">
          {error}
        </p>
      ) : !pages.length ? (
        <p role="status">Opening pages…</p>
      ) : !target ? (
        <p>No matching pages.</p>
      ) : (
        <>
          <small>
            {matches.length} of {pages.length} pages · Extracted text, layout may differ.{" "}
            <External url={plan.url + "#page=" + target.i}>Open provider page</External>
          </small>
          <pre tabIndex={0}>{target.text || "No readable text on this page. Check the PDF."}</pre>
        </>
      )}
    </div>
  );
}
