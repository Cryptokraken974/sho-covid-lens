"use client";
import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  BookOpen,
  Check,
  ChevronLeft,
  ChevronRight,
  LibraryBig,
  LoaderCircle,
  Plus,
  Search,
  X,
} from "lucide-react";
import { displayDate, External, human, num } from "./common";
import { corpus } from "./client";
import type { Report } from "./contract";
import type { Citation, Summary, SearchPage } from "./corpus";
import type { Tab } from "./investigation";
import { Reader } from "./reader";
import { labels, Terms, Flags, Coverage } from "./source-ui";

type Props = { report: Report; open: (id: string, tab: Tab) => void };
const choices = ["all", "full_text", "abstract", "metadata", "registry"] as const;
type Filter = (typeof choices)[number];
const presets = [
  "hydroxychloroquine COVID-19 mortality",
  "ivermectin ACTIV-6",
  "COVID-19 vaccine adverse events",
];
function info(c: Citation | Summary) {
  return [c.venue, c.published.slice(0, 4), c.id.startsWith("NCT") ? c.id : "PMID " + c.id]
    .filter(Boolean)
    .join("  ·  ");
}
function getReader() {
  const params = new URLSearchParams(location.search);
  return { id: params.get("source") ?? "", revision: Number(params.get("v")) || undefined };
}

export function Library({ report, open }: Props) {
  const [route, setRoute] = useState({ id: "", revision: undefined as number | undefined });
  const [saved, setSaved] = useState<Summary[]>([]);
  const [listError, setListError] = useState("");
  const [loading, setLoading] = useState(true);
  const [stamp, setStamp] = useState(0);
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const [batch, setBatch] = useState(1);
  const [tab, setTab] = useState<"local" | "bench" | "discover">("local");
  const [lookup, setLookup] = useState("");
  const [found, setFound] = useState<SearchPage>();
  const [lastQuery, setLastQuery] = useState("");
  const [page, setPage] = useState(1);
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const scroll = useRef(0);
  const searchTop = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const sync = () => setRoute(getReader());
    sync();
    window.addEventListener("popstate", sync);
    return () => window.removeEventListener("popstate", sync);
  }, []);
  useEffect(() => {
    const ctl = new AbortController();
    setListError("");
    corpus
      .list(ctl.signal)
      .then((result) => setSaved(result.items))
      .catch((e) => {
        if (!ctl.signal.aborted) setListError(e.message);
      })
      .finally(() => {
        if (!ctl.signal.aborted) setLoading(false);
      });
    return () => ctl.abort();
  }, [stamp]);
  function show(id = "", revision?: number) {
    if (!route.id && id) scroll.current = window.scrollY;
    const p = new URLSearchParams({ view: "library" });
    if (id) p.set("source", id);
    if (revision) p.set("v", String(revision));
    history.pushState(null, "", "?" + p);
    setRoute({ id, revision });
    requestAnimationFrame(() => window.scrollTo(0, id ? 0 : scroll.current));
  }
  function change(which: typeof tab) {
    setTab(which);
    setQ("");
    setBatch(1);
    setFilter("all");
    setError("");
  }
  async function discover(term: string, n = 1) {
    if (pending || !term.trim()) return;
    setPending("search");
    setError("");
    setLookup(term);
    try {
      const result = await corpus.search(term, n);
      setFound(result);
      setPage(n);
      setLastQuery(term);
      searchTop.current?.scrollIntoView({ block: "start" });
    } catch (e) {
      setError((e as Error).message);
      setFound(undefined);
    } finally {
      setPending("");
    }
  }
  async function add(id: string) {
    setPending(id);
    setError("");
    try {
      const { item } = await corpus.collect(id);
      // Avoid retaining raw text and tables while browsing a queue of many imports.
      setSaved((prev) => [item.history[0], ...prev.filter((s) => s.id !== id)]);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setPending("");
    }
  }
  if (route.id)
    return (
      <Reader
        key={route.id + "/" + (route.revision ?? "latest")}
        id={route.id}
        revision={route.revision}
        report={report}
        open={open}
        show={show}
        updated={() => setStamp((n) => n + 1)}
        saved={saved}
        back={() => show()}
      />
    );
  const all = report.cases.flatMap((c) => c.sources.map((s) => ({ c, s })));
  const matches = (values: string[]) =>
    values
      .join(" ")
      .toLowerCase()
      .includes(
        q
          .trim()
          .toLowerCase()
          .replace(/\bhcq\b/g, "hydroxychloroquine"),
      );
  const entries = all.filter(({ c, s }) =>
    matches([s.title, s.venue, s.doi ?? "", s.status, s.kind, c.study.name]),
  );
  const papers = saved.filter((s) =>
    matches([s.title, s.venue, s.doi, s.authors, s.id, s.pmcid, s.status, s.published]),
  );
  const filtered = papers.filter((s) => filter === "all" || s.coverage === filter);
  return (
    <section className="section collection">
      <div className="between library-head">
        <div>
          <h1>Source library</h1>
          <p>Collect publications and trial records, then inspect the evidence behind each version.</p>
        </div>
        <button className="export" onClick={() => change(tab === "discover" ? "local" : "discover")}>
          {tab === "discover" ? (
            <>
              <ChevronLeft size={17} />
              Collection
            </>
          ) : (
            <>
              <Plus size={17} />
              Find research
            </>
          )}
        </button>
      </div>
      {tab === "discover" ? (
        <div ref={searchTop} className="discovery">
          <div className="panel find">
            <h2>Search PubMed or look up a trial</h2>
            <p>
              Enter a topic, title, DOI, PMID, PMCID or NCT number. Queries go to the corresponding
              public provider.
            </p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                discover(lookup);
              }}
            >
              <label className="search">
                <Search size={18} />
                <input
                  autoFocus
                  type="search"
                  aria-label="Research query"
                  value={lookup}
                  maxLength={500}
                  placeholder="e.g. COVID-19 treatment trials"
                  onChange={(e) => setLookup(e.target.value)}
                />
              </label>
              <button className="export" disabled={!!pending || !lookup.trim()}>
                {pending === "search" ? "Searching…" : "Search"}
              </button>
            </form>
            <div className="examples">
              {presets.map((p) => (
                <button key={p} disabled={!!pending} onClick={() => discover(p)}>
                  {p}
                </button>
              ))}
            </div>
          </div>
          {error && (
            <p className="problem" role="alert">
              {error}
            </p>
          )}
          {found && (
            <>
              <div className="between results-heading">
                <b>
                  {num(found.total)} {found.total === 1 ? "match" : "matches"} for “{lastQuery}”
                </b>
                <small aria-live="polite">Page {page}</small>
              </div>
              <div className="panel hits">
                {found.items.map((c) => {
                  const active = saved.some((s) => s.id === c.id);
                  return (
                    <div className="hit" key={c.id}>
                      <div>
                        <small>
                          {info(c)} <Flags value={c.status} />
                        </small>
                        <h3>
                          <External url={c.url}>{c.title || "Untitled record"}</External>
                        </h3>
                        {c.authors && <div className="author">{c.authors}</div>}
                        {c.abstract && (
                          <details>
                            <summary>
                              {c.status === "registry" ? "Study summary" : "Preview abstract"}
                            </summary>
                            <p>{c.abstract}</p>
                          </details>
                        )}
                      </div>
                      {active ? (
                        <button className="action" onClick={() => show(c.id)}>
                          <Check size={16} />
                          Open saved
                        </button>
                      ) : (
                        <button className="outline" disabled={!!pending} onClick={() => add(c.id)}>
                          {pending === c.id ? (
                            <>
                              <LoaderCircle className="spin" size={16} />
                              Saving…
                            </>
                          ) : (
                            <>
                              <Plus size={16} />
                              Import
                            </>
                          )}
                        </button>
                      )}
                    </div>
                  );
                })}
                {!found.items.length && (
                  <p className="empty">
                    No importable records on this page. Try another identifier or search.
                  </p>
                )}
              </div>
              {(page > 1 || found.total > 10) && (
                <div className="between pager">
                  <button
                    className="action"
                    disabled={page === 1 || !!pending}
                    onClick={() => discover(lastQuery, page - 1)}
                  >
                    <ChevronLeft size={16} />
                    Previous
                  </button>
                  <button
                    className="action"
                    disabled={page * 10 >= Math.min(found.total, 10000) || !!pending}
                    onClick={() => discover(lastQuery, page + 1)}
                  >
                    Next <ChevronRight size={16} />
                  </button>
                </div>
              )}
            </>
          )}
          <Terms />
        </div>
      ) : (
        <>
          <div className="tabs library-tabs">
            <button aria-pressed={tab === "local"} onClick={() => change("local")}>
              <LibraryBig size={16} />
              Collected <span>{saved.length}</span>
            </button>
            <button aria-pressed={tab === "bench"} onClick={() => change("bench")}>
              <BookOpen size={16} />
              Benchmark sources <span>{all.length}</span>
            </button>
          </div>
          <div className="tools-row">
            <label className="search">
              <Search size={17} />
              <input
                type="search"
                aria-label="Find a source"
                placeholder="Search title, author or identifier…"
                value={q}
                onChange={(e) => {
                  setQ(e.target.value);
                  setBatch(1);
                }}
              />
            </label>
            {tab === "local" && (
              <div className="filters" role="group" aria-label="Coverage">
                {choices.map((f) => (
                  <button
                    key={f}
                    onClick={() => {
                      setFilter(f);
                      setBatch(1);
                    }}
                    aria-pressed={filter === f}
                  >
                    {f === "all" ? "All" : labels[f]}{" "}
                    <span>
                      {f === "all" ? papers.length : papers.filter((s) => s.coverage === f).length}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
          {tab === "local" ? (
            <>
              {listError ? (
                <p className="problem" role="alert">
                  {listError}{" "}
                  <button className="action" onClick={() => setStamp((i) => i + 1)}>
                    Retry
                  </button>
                </p>
              ) : loading ? (
                <div role="status" className="empty">
                  Loading collection…
                </div>
              ) : !saved.length ? (
                <div className="panel empty">
                  <LibraryBig size={30} />
                  <h3>Your local collection is empty</h3>
                  <button className="action" onClick={() => change("discover")}>
                    Find your first paper <ArrowRight size={16} />
                  </button>
                </div>
              ) : (
                <div className="panel rows">
                  {!filtered.length ? (
                    <div className="empty">
                      No collected records match.
                      <button onClick={() => change("local")}>
                        <X size={14} />
                        Clear filters
                      </button>
                    </div>
                  ) : (
                    <>
                      <div className="row columns">
                        <span>Source</span>
                        <span>Coverage</span>
                        <span>Saved version</span>
                      </div>
                      {filtered.slice(0, batch * 25).map((s) => (
                        <button key={s.id} className="row" onClick={() => show(s.id)}>
                          <span className="citation">
                            <small>
                              {info(s)} <Flags value={s.status} />
                            </small>
                            <strong>{s.title || "Untitled record"}</strong>
                          </span>
                          <span>
                            <Coverage item={s} />
                            {s.table_count > 0 && (
                              <small>
                                {s.table_count} {s.table_count === 1 ? "table" : "tables"}
                              </small>
                            )}
                          </span>
                          <span className="rev">
                            <b>v{s.revision}</b>
                            <small>{displayDate(s.captured)}</small>
                          </span>
                          <ChevronRight size={17} />
                        </button>
                      ))}
                      {filtered.length > batch * 25 && (
                        <button className="action more" onClick={() => setBatch(batch + 1)}>
                          Show more
                        </button>
                      )}
                    </>
                  )}
                </div>
              )}
              <Terms />
            </>
          ) : (
            <>
              <p className="benchmark-info">
                Curated references from the six audit cases. Dates reflect the source version or online
                publication.
              </p>
              <div className="panel library">
                {entries.map(({ s, c }) => (
                  <div key={s.id + c.id}>
                    <div>
                      <small>
                        {c.study.name} · {s.venue} · {displayDate(s.published_on)}
                      </small>
                      <h3>
                        <External url={s.url}>{s.title}</External>
                      </h3>
                      <span className="meta">
                        {human(s.kind)} · {human(s.status)} · {human(s.coverage)}
                      </span>
                    </div>
                    <button className="action" onClick={() => open(c.id, "Sources")}>
                      View case <ChevronRight size={15} />
                    </button>
                  </div>
                ))}
                {!entries.length && <div>No sources match this search.</div>}
              </div>
            </>
          )}
        </>
      )}
    </section>
  );
}
