"use client";
import { useEffect, useState } from "react";
import { ArrowLeft, ChevronRight, Clock3, Download, RefreshCw, Search, Files } from "lucide-react";
import { External, human, displayDate, num } from "./common";
import { Coverage, Flags, Terms } from "./source-ui";
import { auditURL, corpus, rawLink } from "./client";
import type { DocumentRecord, Summary } from "./corpus";
import type { Report } from "./contract";
import type { Tab } from "./investigation";

type Props = {
  id: string;
  revision?: number;
  report: Report;
  saved: Summary[];
  open: (id: string, tab: Tab) => void;
  show: (id: string, revision?: number) => void;
  back: () => void;
  updated: () => void;
};
type Section = "Text" | "Tables" | "Sources" | "History";
const stamp = (time: string) => new Date(time).toISOString().slice(0, 19).replace("T", " ") + " UTC";

export function Reader({ id, revision, saved, show, back, open, updated, report }: Props) {
  const [doc, setDoc] = useState<DocumentRecord>();
  const [tab, setTab] = useState<Section>(() =>
    new URLSearchParams(location.search).has("table") ? "Tables" : "Text",
  );
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setDoc(undefined);
    setError("");
    setMessage("");
    corpus
      .read(id, revision, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setDoc(result);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, [id, revision, retry]);

  const [pending, setPending] = useState("");
  const [importError, setImportError] = useState("");
  async function addLink(key: string) {
    setPending(key);
    setImportError("");
    try {
      await corpus.collect(key);
      updated();
    } catch (e) {
      setImportError("PMID " + key + " · " + (e as Error).message);
    } finally {
      setPending("");
    }
  }

  async function refresh() {
    setError("");
    setMessage("");
    setBusy(true);
    try {
      const result = await corpus.collect(id);
      updated();
      // Keep explicitly selected versions pinned, even when a refresh finds a newer one.
      setDoc((current) =>
        current && revision && revision !== result.item.revision
          ? { ...current, history: result.item.history }
          : result.item,
      );
      setMessage(
        result.changed
          ? "A new source version was saved."
          : "Checked just now. No change in source content.",
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const claims = report.cases.filter(
    (c) =>
      c.study.registry_id === id ||
      (doc?.doi && c.sources.some((s) => s.doi?.toLowerCase() === doc.doi.toLowerCase())),
  );
  const registry = doc?.coverage === "registry";
  const tabs: Section[] = ["Text", "Tables", "Sources", "History"];
  return (
    <section className="section reader">
      <div className="between crumb">
        <button className="action" onClick={back}>
          <ArrowLeft size={16} />
          Back to library
        </button>
        {doc && (
          <button className="outline" disabled={busy || !!pending} onClick={refresh}>
            <RefreshCw className={busy ? "spin" : ""} size={15} />
            {busy ? "Checking…" : "Check for updates"}
          </button>
        )}
      </div>
      {error && (
        <div role="alert" className="problem">
          {error}{" "}
          {!doc && (
            <button className="action" onClick={() => setRetry(retry + 1)}>
              Retry
            </button>
          )}
        </div>
      )}
      {message && (
        <div className="saved-msg" role="status">
          {message}
        </div>
      )}
      {!doc && !error && <p role="status">Opening the saved record…</p>}
      {doc && (
        <article className="panel document">
          <div className="doc-head">
            <div className="row-info">
              <Coverage item={doc} />
              <Flags value={doc.status} />
              <small>
                {doc.venue} · {registry ? "First posted " : ""}
                {doc.published || "Date unavailable"}
              </small>
            </div>
            <h1>{doc.title || "Untitled record"}</h1>
            {doc.authors.length < 190 ? (
              <p>{doc.authors}</p>
            ) : (
              <details>
                <summary>{doc.authors.split(",").slice(0, 3).join(", ")} and more</summary>
                <p>{doc.authors}</p>
              </details>
            )}
            <div className="row-info external-row">
              <External url={doc.url}>{registry ? id : "PMID " + id}</External>
              {doc.pmcid && (
                <External url={"https://pmc.ncbi.nlm.nih.gov/articles/" + doc.pmcid + "/"}>
                  {doc.pmcid}
                </External>
              )}
              {doc.doi && <External url={"https://doi.org/" + doc.doi}>DOI {doc.doi}</External>}
              {registry && <External url={doc.url + "?tab=history"}>Official history</External>}
              {(registry ||
                claims.some((c) => c.study.registry_id) ||
                /\bNCT[0-9]{8}\b/i.test(doc.abstract)) && (
                <a className="action" href={"?view=protocols&" + (registry ? "nct=" : "pmid=") + id}>
                  Protocol reviews <ChevronRight size={14} />
                </a>
              )}
              {!!doc.tables.length && (
                <a className="action" href={auditURL(id, doc.revision)}>
                  Numerical audit <ChevronRight size={14} />
                </a>
              )}
              {claims.map((c) => (
                <button className="action" key={c.id} onClick={() => open(c.id, "Sources")}>
                  {c.study.name} case <ChevronRight size={14} />
                </button>
              ))}
            </div>
            {doc.status === "retracted" && (
              <p className="problem">
                Retracted publication. Retained for historical review and excluded from current primary
                synthesis.
              </p>
            )}
            {doc.status === "updated" && (
              <p className="caution">
                PubMed links an update or correction. The indexed abstract may reflect an earlier
                version.{" "}
                <button className="action" onClick={() => setTab("Sources")}>
                  Inspect linked notices
                </button>
              </p>
            )}
            {doc.revision !== doc.history[0].revision && (
              <p className="caution">
                Viewing saved version {doc.revision} of {doc.history[0].revision}.{" "}
                {doc.history[0].status === "retracted" && "The latest citation is marked retracted. "}
                <button className="action" onClick={() => show(id)}>
                  Open latest
                </button>
              </p>
            )}
            <div className="recorded">
              <Clock3 size={14} /> Local v{doc.revision} · Saved {displayDate(doc.captured)} · Last
              checked {displayDate(doc.checked)}
            </div>
          </div>
          <div className="tabs" role="group" aria-label="Record sections">
            {tabs.map((t) => (
              <button key={t} aria-pressed={tab === t} onClick={() => setTab(t)}>
                {t}
                {t === "Tables" && <span>{doc.table_count}</span>}
                {t === "History" && <span>{doc.history.length}</span>}
              </button>
            ))}
          </div>
          <div className="doc-body">
            {tab === "Text" && <TextView doc={doc} />}
            {tab === "Tables" && <Tables doc={doc} />}
            {tab === "Sources" && (
              <>
                <h2>Original files</h2>
                <p>
                  These are the provider responses saved with this version. Each download is checked
                  against its SHA-256 digest.
                </p>
                {doc.assets.map((a) => (
                  <div className="asset" key={a.kind}>
                    <div className="between">
                      <b>
                        <Files size={16} />{" "}
                        {a.kind === "registry"
                          ? "Registry JSON"
                          : a.kind === "citation"
                            ? "PubMed XML"
                            : "PMC article XML"}
                      </b>
                      <a className="action" download href={rawLink(doc.id, doc.revision, a.kind)}>
                        <Download size={15} />
                        Download
                      </a>
                    </div>
                    <small>
                      <External url={a.url}>Provider endpoint</External> · {num(a.bytes)} bytes
                    </small>
                    <code>{a.hash}</code>
                  </div>
                ))}
                <h2>Coverage</h2>
                <p>
                  Extractor v{doc.extractor} · {doc.section_count} text blocks · {doc.table_count} tables
                  · {doc.supplements.length} file references
                </p>
                {doc.warnings.map((w) => (
                  <p key={w} className="warning-line">
                    {w}
                  </p>
                ))}
                {doc.supplements.length > 0 && (
                  <>
                    <h3>Referenced files · not downloaded</h3>
                    <ul>
                      {doc.supplements.map((s, i) => (
                        <li key={i}>{s}</li>
                      ))}
                    </ul>
                  </>
                )}
                {doc.related.length > 0 && (
                  <>
                    <h2>Linked publications</h2>
                    <p>
                      These links come from the provider. A reference alone does not establish a shared
                      cohort.
                    </p>
                    {importError && (
                      <p role="alert" className="problem">
                        {importError}
                      </p>
                    )}
                    {doc.related.map((r, i) => (
                      <div className="between related" key={i}>
                        <span>
                          <External url={"https://pubmed.ncbi.nlm.nih.gov/" + r.id + "/"}>
                            PMID {r.id}
                          </External>{" "}
                          · {r.relation.replace(/([a-z])([A-Z])/g, "$1 $2")}
                        </span>
                        {saved.some((s) => s.id === r.id) ? (
                          <button className="action" onClick={() => show(r.id)}>
                            Open saved <ChevronRight size={14} />
                          </button>
                        ) : (
                          <button
                            className="action"
                            disabled={busy || !!pending}
                            onClick={() => addLink(r.id)}
                          >
                            {pending === r.id ? "Saving…" : "Import record"}
                          </button>
                        )}
                      </div>
                    ))}
                  </>
                )}
                {doc.license && (
                  <>
                    <h2>Article license</h2>
                    <p>{doc.license}</p>
                  </>
                )}
              </>
            )}
            {tab === "History" && (
              <>
                <h2>Saved versions</h2>
                <p>
                  Local captures start at first import. Earlier publisher or registry versions may exist.
                  Unchanged checks retain the same version.
                </p>
                {doc.history.length > 1 && (
                  <Changes key={doc.revision + "/" + doc.history[0].revision} doc={doc} />
                )}
                {doc.history.map((v, i) => (
                  <section key={v.revision} className="asset">
                    <div className="between">
                      <b>
                        v{v.revision} · {displayDate(v.captured)} {i === 0 ? " · Latest" : ""}
                      </b>
                      {doc.revision === v.revision ? (
                        <small>Viewing</small>
                      ) : (
                        <button className="action" onClick={() => show(id, v.revision)}>
                          Open version <ChevronRight size={15} />
                        </button>
                      )}
                    </div>
                    <p>{v.title}</p>
                    <small>
                      {human(v.coverage)} · {human(v.status)} · {v.section_count} text blocks ·{" "}
                      {v.table_count} tables
                    </small>
                    <small>
                      Saved {stamp(v.captured)} · Last checked {stamp(v.checked)}
                    </small>
                    <code>{v.fingerprint}</code>
                  </section>
                ))}
              </>
            )}
          </div>
        </article>
      )}
      <Terms />
    </section>
  );
}
function TextView({ doc }: { doc: DocumentRecord }) {
  const [term, setTerm] = useState("");
  const registry = doc.coverage === "registry";
  const content = [
    ...(doc.abstract
      ? [
          {
            heading: registry ? "Study summary" : "PubMed abstract",
            locator: registry
              ? "protocolSection.descriptionModule.briefSummary"
              : "MedlineCitation/Article/Abstract",
            text: doc.abstract,
          },
        ]
      : []),
    ...(doc.article_abstract && doc.article_abstract !== doc.abstract
      ? [
          {
            heading: "Article abstract",
            locator: "front/article-meta/abstract",
            text: doc.article_abstract,
          },
        ]
      : []),
    ...doc.sections,
  ];
  const shown = content.filter((s) =>
    (s.heading + " " + s.text).toLowerCase().includes(term.trim().toLowerCase()),
  );
  return (
    <>
      {doc.coverage !== "full_text" && (
        <p className="caution">
          {registry
            ? "Only selected fields from the current registration are shown."
            : doc.warnings.join(" ")}{" "}
          {doc.coverage === "metadata"
            ? "Only citation metadata is available."
            : doc.coverage === "abstract"
              ? "Only the indexed abstract is available."
              : ""}
        </p>
      )}
      {content.length > 0 && (
        <>
          <div className="between section-search">
            <h2>{registry ? "Study record" : "Extracted text"}</h2>
            <label className="search">
              <Search size={16} />
              <input
                type="search"
                placeholder="Filter sections…"
                aria-label="Filter sections"
                value={term}
                onChange={(e) => setTerm(e.target.value)}
              />
            </label>
          </div>
          {!shown.length && <p>No sections match this search.</p>}
          {shown.map((s, i) => (
            <details className="block" key={s.locator + term} open={term.trim() ? true : i === 0}>
              <summary>
                {s.heading}
                <small>{s.locator}</small>
              </summary>
              <p>{s.text}</p>
            </details>
          ))}
        </>
      )}
    </>
  );
}
function Tables({ doc }: { doc: DocumentRecord }) {
  const params = new URLSearchParams(location.search);
  const t = Number(params.get("table")),
    r = Number(params.get("row")),
    c = Number(params.get("column"));
  const pinned =
    doc.revision === Number(params.get("v")) && doc.tables[t - 1]?.rows[r - 1]?.[c - 1] !== undefined;
  const run = params.get("run"),
    cell = Number(params.get("cell"));
  useEffect(() => {
    if (pinned)
      document.getElementById("audited-cell")?.scrollIntoView({ block: "center", inline: "center" });
  }, [pinned, t, r, c]);
  return (
    <>
      <div className="between table-title">
        <h2>Extracted tables</h2>
        {doc.tables.length > 0 && (
          <a className="action" href={auditURL(doc.id, doc.revision)}>
            Numerical audit <ChevronRight size={14} />
          </a>
        )}
      </div>
      {!doc.tables.length ? (
        <p>
          No tables were extracted from the available material. Check the original document for tables
          and supplements.
        </p>
      ) : (
        <>
          <p>
            Review the source layout before using these values. Table locators reference the saved
            article XML.
          </p>
          {doc.warnings
            .filter((w) => /cell|table|column/i.test(w))
            .map((w) => (
              <p className="caution" key={w}>
                {w}
              </p>
            ))}
          {doc.tables.map((table, index) => (
            <section className="extracted" key={table.locator}>
              <h3>{table.label}</h3>
              <small>{table.locator}</small>
              <p>{table.caption}</p>
              {pinned && index + 1 === t && (
                <div className="between source-focus">
                  <span>
                    Row {r} · Column {c} · v{doc.revision}
                  </span>
                  {run && cell > 0 && (
                    <a href={auditURL(doc.id, doc.revision, run, cell)}>Return to finding</a>
                  )}
                </div>
              )}
              <div className="tablebox" role="region" aria-label={table.label} tabIndex={0}>
                <table>
                  <tbody>
                    {table.rows.map((row, i) => (
                      <tr key={i}>
                        {row.map((cell, j) => (
                          <td
                            key={j}
                            id={
                              pinned && t === index + 1 && r === i + 1 && c === j + 1
                                ? "audited-cell"
                                : undefined
                            }
                          >
                            {cell}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ))}
        </>
      )}
    </>
  );
}

// Compare like-for-like fields and locators only. A moved section may appear as removed and added.
function Changes({ doc }: { doc: DocumentRecord }) {
  const [changes, setChanges] = useState<string[]>();
  const [state, setState] = useState("");
  const other = doc.revision === 1 ? doc.history[0].revision : doc.revision - 1;
  async function compare() {
    setState("Comparing…");
    try {
      const version = await corpus.read(doc.id, other);
      const fields = [
        "title",
        "abstract",
        "article_abstract",
        "authors",
        "doi",
        "pmcid",
        "venue",
        "published",
        "status",
        "coverage",
        "related",
        "supplements",
        "license",
        "warnings",
        "extractor",
      ] as const;
      const differences = fields
        .filter((key) => JSON.stringify(doc[key]) !== JSON.stringify(version[key]))
        .map(human);
      for (const name of ["sections", "tables"] as const) {
        const map = new Map(version[name].map((b) => [b.locator, b] as const));
        for (const block of doc[name]) {
          const before = map.get(block.locator);
          if (JSON.stringify(block) !== JSON.stringify(before))
            differences.push(("label" in block ? block.label : block.heading) + " · " + block.locator);
          map.delete(block.locator);
        }
        for (const block of map.values())
          differences.push(("label" in block ? block.label : block.heading) + " · " + block.locator);
      }
      setChanges(differences);
      setState("");
    } catch (e) {
      setState((e as Error).message);
    }
  }
  return (
    <div className="diff">
      <button className="action" disabled={state === "Comparing…"} onClick={compare}>
        Compare v{Math.min(doc.revision, other)} and v{Math.max(doc.revision, other)}
      </button>
      {state && <small role="status">{state}</small>}
      {changes && (
        <>
          <p>
            {changes.length
              ? "Changed fields or locations"
              : "No changes to the compared fields. The provider file may have changed elsewhere."}
          </p>
          <ul>
            {changes.map((label, i) => (
              <li key={i}>{label}</li>
            ))}
          </ul>
          <small>
            Changes in layout or extraction can move sections. Inspect the saved files to verify
            differences.
          </small>
        </>
      )}
    </div>
  );
}
