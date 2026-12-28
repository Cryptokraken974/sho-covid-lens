"use client";
import { useState, useRef, useEffect } from "react";
import {
  BookOpen,
  Files,
  PanelsTopLeft,
  Download,
  Search,
  SlidersHorizontal,
  X,
  Moon,
  Sun,
  ArrowLeft,
  Bookmark,
  LibraryBig,
  ScanSearch,
  ClipboardList,
  ChartNoAxesCombined,
  ShieldCheck,
  History,
  Microscope,
  HeartPulse,
} from "lucide-react";
import type { Case, Report } from "./contract";
import { statuses, Status, External } from "./common";
import { Library } from "./library";
import { Protocols } from "./protocols";
import { Integrity } from "./integrity-view";
import { Timeline } from "./timeline-view";
import { Synthesis } from "./synthesis-view";
import { Audits } from "./audits";
import Investigation, { type Tab } from "./investigation";

import dynamic from "next/dynamic";
const ClaimsReport = dynamic(() => import("./claims-report"));
const DayzeroReport = dynamic(() => import("./dayzero-report"));
const ComparisonReport = dynamic(() => import("./comparison-report"));
const FatalityReport = dynamic(() => import("./fatality-report"));
const OutcomeReport = dynamic(() => import("./outcome-report"));
const VaccineReport = dynamic(() => import("./vaccine-report"));

const pages = {
  review: ["Review desk", PanelsTopLeft],
  vaccines: ["Vaccines", Microscope],
  fatality: ["Mortality", HeartPulse],
  integrity: ["Integrity", ShieldCheck],
  library: ["Source library", Files],
  audits: ["Audits", ScanSearch],
  protocols: ["Protocols", ClipboardList],
  synthesis: ["Synthesis", ChartNoAxesCombined],
  timeline: ["Timeline", History],
  methods: ["Methods", BookOpen],
} as const;
type Page = keyof typeof pages;
type Route = {
  page: Page;
  outcomes?: boolean;
  claims?: boolean;
  comparison?: boolean;
  dayzero?: boolean;
  id: string;
  tab: Tab;
};

function download(report: Report) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }),
  );
  const link = document.createElement("a");
  link.download = "covid-lens-" + report.input_sha256.slice(0, 10) + ".json";
  link.href = url;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function stored(key: string) {
  try {
    return localStorage.getItem("lens:" + key);
  } catch {
    return null;
  }
}
function save(key: string, value: string) {
  try {
    localStorage.setItem("lens:" + key, value);
  } catch {
    /* Session-only when storage is disabled. */
  }
}

export default function Workspace({ report }: { report: Report }) {
  const { cases } = report;
  const [route, setRoute] = useState<Route>({ page: "review", id: cases[0].id, tab: "Overview" });
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  const [saved, setSaved] = useState<string[]>([]);
  const [dark, setDark] = useState(false);
  const [libraryKey, setLibraryKey] = useState(0);
  const [mobileCase, setMobileCase] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    function readUrl() {
      const url = new URLSearchParams(location.search);
      const page = url.get("view"),
        id = url.get("case"),
        tab = url.get("tab");
      const item = cases.find((c) => c.id === id);
      setRoute({
        dayzero: page === "dayzero",
        comparison: page === "comparison",
        outcomes: page === "outcomes",
        claims: page === "claims",
        page:
          page === "comparison" || page === "dayzero"
            ? "fatality"
            : page === "outcomes" || page === "claims"
              ? "vaccines"
              : page === "methods" ||
                  page === "library" ||
                  page === "audits" ||
                  page === "protocols" ||
                  page === "synthesis" ||
                  page === "integrity" ||
                  page === "timeline" ||
                  page === "fatality" ||
                  page === "vaccines"
                ? page
                : "review",
        id: item?.id ?? cases[0].id,
        tab: tab === "Sources" || tab === "Checks" ? tab : "Overview",
      });
      setFilter("all");
      setQuery("");
      setMobileCase(Boolean(item));
    }
    setDark(stored("theme") === "dark");
    setSaved((stored("saved") ?? "").split(",").filter(Boolean));
    readUrl();
    window.addEventListener("popstate", readUrl);
    return () => window.removeEventListener("popstate", readUrl);
  }, [cases]);

  function navigate(next: Route, detail = true, replace = false) {
    const params = new URLSearchParams();
    if (next.page !== "review") params.set("view", next.page);
    else if (detail) {
      params.set("case", next.id);
      if (next.tab !== "Overview") params.set("tab", next.tab);
    }
    const url = params.size ? "?" + params : location.pathname;
    if (replace) history.replaceState(null, "", url);
    else history.pushState(null, "", url);
    setRoute(next);
    setMobileCase(detail);
  }
  function showPage(page: Page) {
    if (
      page === "library" ||
      page === "audits" ||
      page === "protocols" ||
      page === "synthesis" ||
      page === "integrity" ||
      page === "timeline" ||
      page === "fatality" ||
      page === "vaccines"
    )
      setLibraryKey((key) => key + 1);
    setFilter("all");
    setQuery("");
    navigate({ ...route, page, dayzero: false, comparison: false, outcomes: false }, false);
    window.scrollTo(0, 0);
  }
  const visible = cases.filter((c) => {
    const words = [
      c.study.name,
      c.title,
      c.summary,
      c.study.registry_id,
      c.study.intervention,
      c.comparison.label,
      c.claim.question,
      c.claim.outcome,
      c.rule,
      c.study.population,
      c.study.design,
      ...c.sources.map((s) => s.doi),
    ]
      .join(" ")
      .toLowerCase();
    const needle = query
      .trim()
      .toLowerCase()
      .replace(/\bhcq\b/g, "hydroxychloroquine");
    return (
      (filter === "all" || filter === c.state || (filter === "saved" && saved.includes(c.id))) &&
      words.includes(needle)
    );
  });
  const selected = visible.find((c) => c.id === route.id) ?? visible[0];
  function choose(id: string, tab: Tab = "Overview") {
    if (route.page !== "review" || !visible.some((c) => c.id === id)) {
      setQuery("");
      setFilter("all");
    }
    navigate({ page: "review", id, tab });
    window.scrollTo(0, 0);
  }
  function bookmark(id: string) {
    const value = saved.includes(id) ? saved.filter((s) => s !== id) : [...saved, id];
    setSaved(value);
    save("saved", value.join(","));
    if (filter === "saved" && !value.includes(id)) setMobileCase(false);
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (route.page !== "review" || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
      if (e.key === "Escape" && e.target === input.current) {
        setQuery("");
        input.current?.blur();
        return;
      }
      if (
        e.target instanceof HTMLElement &&
        e.target.closest("input,textarea,select,[contenteditable=true]")
      )
        return;
      if (e.key === "/") {
        e.preventDefault();
        setMobileCase(false);
        requestAnimationFrame(() => input.current?.focus());
      }
      if (e.key === "j" || e.key === "k") {
        const next = visible[visible.indexOf(selected) + (e.key === "j" ? 1 : -1)];
        if (next) choose(next.id);
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  const sourceCount = new Set(cases.flatMap((c) => c.sources.map((d) => d.id))).size;
  return (
    <div className="workspace" data-theme={dark ? "dark" : "light"}>
      <header className="mast">
        <div className="shell bar">
          <button className="brand" onClick={() => showPage("review")} aria-label="COVID Lens home">
            <svg width="37" height="37" viewBox="0 0 42 42" fill="none" aria-hidden="true">
              <circle cx="21" cy="21" r="20" fill="var(--btn)" />
              <g stroke="white" strokeWidth="2">
                <circle cx="17.5" cy="21" r="10.5" />
                <circle cx="24.5" cy="21" r="10.5" />
              </g>
            </svg>
            COVID Lens
          </button>
          <nav aria-label="Primary">
            {(Object.keys(pages) as Page[]).map((key) => {
              const [name, Icon] = pages[key];
              return (
                <button
                  aria-current={route.page === key ? "page" : undefined}
                  key={key}
                  onClick={() => showPage(key)}
                >
                  <Icon size={17} />
                  {name}
                </button>
              );
            })}
          </nav>
          <div className="tools">
            <button
              className="iconbtn"
              aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
              onClick={() => {
                setDark(!dark);
                save("theme", dark ? "light" : "dark");
              }}
            >
              {dark ? <Sun /> : <Moon />}
            </button>
            {route.page === "fatality" ||
            route.page === "vaccines" ||
            route.page === "audits" ||
            route.page === "protocols" ||
            route.page === "integrity" ||
            route.page === "timeline" ||
            route.page === "synthesis" ? null : route.page === "library" ? (
              <a
                className="export"
                href="/api/v1/corpus?download=inventory"
                download
                aria-label="Export collection inventory as JSON"
              >
                <Download size={16} /> <span>Export index</span>
              </a>
            ) : (
              <button
                className="export"
                onClick={() => download(report)}
                aria-label="Export all cases as JSON"
              >
                <Download size={16} /> <span>Export data</span>
              </button>
            )}
          </div>
        </div>
      </header>
      <main className="shell">
        {route.page === "fatality" ? (
          <>
            <div className="rw-phases" role="group" aria-label="Mortality reports">
              <a
                href="?view=fatality"
                aria-current={!route.comparison && !route.dayzero ? "page" : undefined}
              >
                01 <span>Mortality</span>
              </a>
              <a href="?view=comparison" aria-current={route.comparison ? "page" : undefined}>
                02 <span>Vaccine comparison</span>
              </a>
              <a href="?view=dayzero" aria-current={route.dayzero ? "page" : undefined}>
                03 <span>All-cause deaths</span>
              </a>
            </div>
            {route.dayzero ? (
              <DayzeroReport key={libraryKey} />
            ) : route.comparison ? (
              <ComparisonReport key={libraryKey} />
            ) : (
              <FatalityReport key={libraryKey} />
            )}
          </>
        ) : route.page === "vaccines" ? (
          <>
            <div className="rw-phases" role="group" aria-label="Vaccine reports">
              <a
                href="?view=vaccines"
                aria-current={!route.outcomes && !route.claims ? "page" : undefined}
              >
                01 <span>Trial audit</span>
              </a>
              <a href="?view=outcomes" aria-current={route.outcomes ? "page" : undefined}>
                02 <span>Real-world outcomes</span>
              </a>
              <a href="?view=claims" aria-current={route.claims ? "page" : undefined}>
                03 <span>Public statements</span>
              </a>
            </div>
            {route.claims ? (
              <ClaimsReport key={libraryKey} />
            ) : route.outcomes ? (
              <OutcomeReport key={libraryKey} />
            ) : (
              <VaccineReport key={libraryKey} />
            )}
          </>
        ) : route.page === "integrity" ? (
          <Integrity key={libraryKey} report={report} />
        ) : route.page === "timeline" ? (
          <Timeline key={libraryKey} />
        ) : route.page === "synthesis" ? (
          <Synthesis key={libraryKey} />
        ) : route.page === "protocols" ? (
          <Protocols key={libraryKey} report={report} />
        ) : route.page === "audits" ? (
          <Audits key={libraryKey} />
        ) : route.page === "library" ? (
          <Library key={libraryKey} report={report} open={choose} />
        ) : route.page === "methods" ? (
          <Methods report={report} />
        ) : (
          <>
            <div className={"desk " + (mobileCase && selected ? "detail-open" : "")}>
              <aside aria-label="Case queue">
                <div className="listhead">
                  <div className="between">
                    <h1>
                      Audit cases <span aria-live="polite">{visible.length}</span>
                    </h1>
                    <label className={"filter " + (filter !== "all" ? "on" : "")}>
                      <SlidersHorizontal size={16} />
                      {filter === "all"
                        ? "Filter"
                        : filter === "saved"
                          ? "Saved"
                          : statuses[filter as Case["state"]].label}
                      <select
                        value={filter}
                        aria-label="Filter by status"
                        onChange={(e) => setFilter(e.target.value)}
                      >
                        <option value="all">All cases</option>
                        <option value="saved">Saved cases</option>
                        {Object.entries(statuses)
                          .filter(([id]) => cases.some((c) => c.state === id))
                          .map(([id, s]) => (
                            <option key={id} value={id}>
                              {s.label}
                            </option>
                          ))}
                      </select>
                    </label>
                  </div>
                  <label className="search">
                    <Search size={17} />
                    <input
                      aria-label="Search cases"
                      ref={input}
                      placeholder="Search studies, topics, DOI…"
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                    />
                    {query ? (
                      <button aria-label="Clear search" onClick={() => setQuery("")}>
                        <X size={15} />
                      </button>
                    ) : (
                      <kbd>/</kbd>
                    )}
                  </label>
                </div>
                <div className="queue">
                  {visible.map((c) => (
                    <button
                      key={c.id}
                      aria-current={selected?.id === c.id ? "true" : undefined}
                      onClick={() => choose(c.id)}
                      className="case"
                    >
                      <span className="between">
                        <b>
                          {c.study.name}{" "}
                          {saved.includes(c.id) && <Bookmark size={13} fill="currentColor" />}
                        </b>
                        <Status state={c.state} />
                      </span>
                      <span>{c.title}</span>
                    </button>
                  ))}
                  {!visible.length && (
                    <div className="empty">
                      <b>No matching cases</b>
                      <button
                        onClick={() => {
                          setFilter("all");
                          setQuery("");
                        }}
                      >
                        Show all cases
                      </button>
                    </div>
                  )}
                </div>
                <div className="asidefoot">
                  <LibraryBig size={15} /> Benchmark set · {sourceCount} sources
                </div>
              </aside>
              <div className="details">
                {selected ? (
                  <>
                    <button className="back" onClick={() => navigate(route, false)}>
                      <ArrowLeft size={16} /> All cases
                    </button>
                    <Investigation
                      key={selected.id}
                      item={selected}
                      report={report}
                      tab={selected.id === route.id ? route.tab : "Overview"}
                      changeTab={(tab) => navigate({ ...route, id: selected.id, tab }, true, true)}
                      saved={saved.includes(selected.id)}
                      save={() => bookmark(selected.id)}
                      open={choose}
                    />
                  </>
                ) : (
                  <div className="empty panel">
                    <Search size={28} /> Try a different topic or status.
                  </div>
                )}
              </div>
            </div>
          </>
        )}
      </main>
    </div>
  );
}

function Methods({ report }: { report: Report }) {
  return (
    <section className="section">
      <h1>Review methods</h1>
      <p>
        These hand-selected cases test the software against known examples. They cannot establish
        treatment effects or measure how often errors occur.
      </p>
      <div className="panel methods">
        <h2>Historical analysis</h2>
        <p>
          <a href="?view=timeline">Timeline</a> reconstructs a selected question through the end of a
          chosen calendar date. A dated public release qualifies an edition. A data cutoff, issue date or
          local import alone cannot establish that date. Dates shared by multiple events do not establish
          an order within the day.
        </p>
        <p>
          Preprints, announcements, papers and notices have distinct roles. Each study contributes at
          most one paper or preprint at the cutoff. The snapshot retains earlier editions and then-public
          notices. Review later changes separately. Original links may now display a revised edition. The
          sample is incomplete.
        </p>
        <p>
          Regulatory actions, research decisions and clinical recommendations have different scopes.
          Related records provide context. A link does not establish that the institution considered that
          evidence. Retrospective appraisals record a reviewer’s reasons, evidence strength and
          counterargument at one cutoff. They are separate from synthesis ratings.
        </p>
        <h2>Evidence synthesis</h2>
        <p>
          <a href="?view=synthesis">Synthesis</a> groups curated comparisons by question. Only the
          selected current result from each eligible study can contribute. Check differences in controls,
          population, follow-up, and endpoint role before combining studies.
        </p>
        <p>
          Published measures stay on separate scales. The exploratory forest plot uses crude risks from
          observed counts and inverse-variance weights. Intervals use a normal approximation. Random
          effects use the DerSimonian–Laird variance estimate. With very few studies, heterogeneity is
          uncertain and intervals may be too narrow. See the{" "}
          <External url="https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-10">
            Cochrane Handbook
          </External>
          .
        </p>
        <p>
          Changing an analysis saves its inputs and results. A reviewer can record a separate certainty
          judgment and reasons across five domains. The examples are a selected sample, so a complete
          systematic review remains necessary.
        </p>
        <h2>Protocol review</h2>
        <p>
          <a href="?view=integrity&mode=forensics">Forensics</a> compares numerical blocks, reconstructs
          pooled values and looks for similar figure regions. Shared controls and rounding can explain
          some matches. Inspect the sources and coverage before interpreting any result. Local files stay
          in the browser. No screen establishes intent.
        </p>
        <p>
          <a href="?view=integrity">Integrity</a> screens for possible protocol deviations. It checks
          assignment, masking by role, registration and reported outcomes. The questions draw on{" "}
          <a href="https://www.bmj.com/content/389/bmj-2024-081124">CONSORT 2025</a> and{" "}
          <a href="https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-08">
            Cochrane guidance
          </a>
          . A local model can suggest matching passages. Confirm the role, timing, outcome and any
          authorized exception in the original records. An alert cannot establish fraud. Missing text
          leaves a question open.
        </p>
        <p>
          <a href="?view=protocols">Protocols</a> compares specific versions of linked trial
          registrations and reports. The software looks for language about outcome definitions, timing,
          masking, exclusions and analysis sets. Check the original trial arm, amendments and data cutoff
          before interpreting a difference. A later registration alone cannot establish what was
          prespecified.
        </p>
        <p>
          PDF excerpts are keyword matches. Verify the cited page and plan date. Reviewer decisions are
          local, attributed by the name entered, and kept separately from automated findings.
        </p>
        <h2>Numerical audits</h2>
        <p>
          <a href="?view=audits">Audits</a> work on saved article tables. COVID Lens recalculates crude
          percentages from counts and rounds once to the printed precision, with ties rounded up. A
          pinned <External url="https://github.com/dnncha/pubbug">PubBug</External> calculator checks the
          same inputs offline using a half-unit tolerance. The methods can disagree at a rounding
          boundary. Check the original denominator and population before interpreting a flag.
        </p>
        <p>
          P-value checks test the probability range. Confidence interval checks inspect the order of the
          limits and the position of the estimate. Neither reconstructs a statistical model. These checks
          cover recognized cells only. Retractions remain visible for historical inspection.
        </p>
        <h2>How to read a case</h2>
        <p>
          Each case links a question to a specific study comparison. Versions of one report count
          together. A reviewer selected the figures, passages and explanations. The software runs the
          checks below on those inputs.
        </p>
        <p>
          Inspect the source coverage before interpreting a check. A missing value leaves the check
          unassessed. A discrepancy needs human review and cannot establish misconduct.
        </p>
        <p>
          Assess risk of bias for each result using{" "}
          <External url="https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-08">
            RoB 2
          </External>{" "}
          where applicable, and certainty across studies using{" "}
          <External url="https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-14">
            GRADE
          </External>
          . These formal assessments are pending.
        </p>
        <h2>
          Audit rules <small>v{report.ruleset}</small>
        </h2>
        {report.methods.map((m) => (
          <div key={m.id}>
            <h3>{m.name}</h3>
            <p>{m.description}</p>
          </div>
        ))}
        <small>Curated input fingerprint · SHA-256</small>
        <code>{report.input_sha256}</code>
      </div>
    </section>
  );
}
