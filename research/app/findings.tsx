"use client";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  CircleDashed,
  Search,
  Table2,
} from "lucide-react";
import type { AuditReport, Check } from "./audit";
import { auditURL, rawLink } from "./client";
import { External, num } from "./common";

const states = {
  review: { title: "Needs review", icon: CircleAlert },
  unassessed: { title: "Unassessed", icon: CircleDashed },
  matched: { title: "Consistent", icon: CheckCircle2 },
};
const rules = { percentage: "Percentage", interval: "Confidence interval", p_value: "P-value" };
const groups = ["all", "review", "unassessed", "matched"] as const;
const pageSize = 20;
function Status({ state }: { state: Check["state"] }) {
  const { title, icon: Icon } = states[state];
  return (
    <span className={"result-state " + state}>
      <Icon size={15} />
      {title}
    </span>
  );
}
function shown(c: Check, value: string | null) {
  return value === null ? "—" : value + (c.rule === "percentage" && (c.computed || c.proof) ? "%" : "");
}
function sourceLink(report: AuditReport, uid: string, cell: number) {
  const check = report.checks[cell - 1];
  return (
    "?" +
    new URLSearchParams({
      view: "library",
      source: report.source.id,
      v: String(report.source.revision),
      table: String(check.table),
      row: String(check.row),
      column: String(check.column),
      run: uid,
      cell: String(cell),
    })
  );
}
type Props = { report: AuditReport; uid: string; initial: number; retracted: boolean };
export function Findings({ report, uid, initial, retracted }: Props) {
  const { checks, summary: s, source } = report;
  const [filter, setFilter] = useState<(typeof groups)[number]>("all");
  const [rule, setRule] = useState("");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(initial);
  const linkedCell = useRef(initial);
  const detail = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const priority = { review: 0, unassessed: 1, matched: 2 };
  const items = checks
    .map((c, i) => ({ c, cell: i + 1 }))
    .filter(
      ({ c }) =>
        (filter === "all" || filter === c.state) &&
        (!rule || rule === c.rule) &&
        [c.row_label, c.column_label, c.raw, report.tables[c.table - 1].label, rules[c.rule]]
          .join(" ")
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
    )
    .sort((a, b) => priority[a.c.state] - priority[b.c.state]);
  const index = Math.max(
    0,
    items.findIndex((i) => i.cell === selected),
  );
  const active = items[index];
  const currentPage = Math.floor(index / pageSize);
  const pages = Math.ceil(items.length / pageSize);
  function reset() {
    setSelected(0);
  }
  function choose(cell: number) {
    setSelected(cell);
    if (matchMedia("(max-width: 780px)").matches) {
      requestAnimationFrame(() => {
        detail.current?.focus({ preventScroll: true });
        detail.current?.scrollIntoView({ block: "start" });
      });
    }
  }
  useEffect(() => {
    if (active) history.replaceState(null, "", auditURL(source.id, source.revision, uid, active.cell));
  }, [active?.cell, source.id, source.revision, uid]);
  useEffect(() => {
    if (!linkedCell.current) return;
    const selectedButton = list.current?.querySelector<HTMLButtonElement>(
      ".cell-item[aria-pressed=true]",
    );
    if (selectedButton?.parentElement) {
      const container = selectedButton.parentElement;
      container.scrollTop +=
        selectedButton.getBoundingClientRect().top - container.getBoundingClientRect().top;
    }
    if (matchMedia("(max-width: 780px)").matches) detail.current?.scrollIntoView({ block: "start" });
  }, []);
  const pageItems = items.slice(currentPage * pageSize, (currentPage + 1) * pageSize);
  return (
    <>
      {s.limited && (
        <p className="caution">
          Partial run. The limit of 2,000 checks was reached. Later cells remain unassessed.
        </p>
      )}
      {s.inconclusive > 0 && (
        <p className="caution">
          PubBug could not finish {s.inconclusive} of {s.replays} replays. The local results remain
          available.
        </p>
      )}
      {!!report.warnings.length && (
        <details className="caution">
          <summary>Extraction notes ({report.warnings.length})</summary>
          {report.warnings.map((w, i) => (
            <p key={i}>{w}</p>
          ))}
        </details>
      )}
      <div className="audit-filter">
        <div className="filters">
          {groups.map((f) => (
            <button
              key={f}
              onClick={() => {
                setFilter(f);
                reset();
              }}
              aria-pressed={filter === f}
            >
              {f === "all" ? "All checks" : states[f].title}{" "}
              <span>{num(f === "all" ? checks.length : s[f])}</span>
            </button>
          ))}
        </div>
        <select
          aria-label="Filter by calculation"
          value={rule}
          onChange={(e) => {
            setRule(e.target.value);
            reset();
          }}
        >
          <option value="">All calculations</option>
          {Object.entries(rules).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </div>
      {!checks.length ? (
        <p className="panel empty">
          No supported cells were recognized in this version. All other calculations remain unassessed.
        </p>
      ) : (
        <div className="finding-grid">
          <div className="panel finding-list" ref={list} tabIndex={-1}>
            <div className="finding-search">
              <label className="search">
                <Search size={16} />
                <input
                  aria-label="Search checks"
                  type="search"
                  value={query}
                  placeholder="Find a row, column or value…"
                  onChange={(e) => {
                    setQuery(e.target.value);
                    reset();
                  }}
                />
              </label>
            </div>
            <div className="cell-list" key={currentPage + "-" + rule + filter + query}>
              {pageItems.map(({ c, cell }) => {
                const Icon = states[c.state].icon;
                return (
                  <button
                    key={cell}
                    className="cell-item"
                    aria-pressed={active?.cell === cell}
                    onClick={() => choose(cell)}
                  >
                    <span className={"result-state " + c.state}>
                      <Icon aria-label={states[c.state].title} size={16} />
                    </span>
                    <span>
                      <b>{c.row_label}</b>
                      <small>
                        {report.tables[c.table - 1].label} · R{c.row} C{c.column} · {rules[c.rule]}
                      </small>
                    </span>
                    <strong>{shown(c, c.reported)}</strong>
                  </button>
                );
              })}
              {!items.length && <p className="empty">No matching cells.</p>}
            </div>
            {pages > 1 && (
              <div className="between cell-pager">
                <button
                  className="iconbtn"
                  aria-label="Previous checks"
                  disabled={!currentPage}
                  onClick={() => setSelected(items[(currentPage - 1) * pageSize].cell)}
                >
                  <ChevronLeft />
                </button>
                <small>
                  {currentPage * pageSize + 1}–{currentPage * pageSize + pageItems.length} of{" "}
                  {num(items.length)}
                </small>
                <button
                  className="iconbtn"
                  aria-label="Next checks"
                  disabled={currentPage === pages - 1}
                  onClick={() => setSelected(items[(currentPage + 1) * pageSize].cell)}
                >
                  <ChevronRight />
                </button>
              </div>
            )}
          </div>
          {active ? (
            <div ref={detail} className="panel evidence" tabIndex={-1}>
              <button className="action back-list" onClick={() => list.current?.focus()}>
                <ChevronLeft size={14} />
                Back to checks
              </button>
              <small className="mobile-source">
                PMID {source.id} · v{source.revision}
                {retracted && <span className="flag retracted">Retracted</span>}
              </small>
              <Evidence key={active.cell} report={report} uid={uid} cell={active.cell} />
            </div>
          ) : (
            <div className="panel empty">
              <button
                className="action"
                onClick={() => {
                  setFilter("all");
                  setRule("");
                  setQuery("");
                  reset();
                }}
              >
                Clear filters
              </button>
            </div>
          )}
        </div>
      )}
      <details className="run-trace panel">
        <summary>Run details and original files</summary>
        <p>
          Rule version {s.version} · Extractor {report.extractor} · {report.tables.length} tables ·{" "}
          {s.replays} PubBug calculations requested
        </p>
        <p>
          Coverage is limited to recognized cells. P-values are checked for range and confidence limits
          for order and point placement. Statistical models are not rerun.
        </p>
        <p>
          Source fingerprint <code>{source.fingerprint}</code>
        </p>
        <p>
          Run SHA-256 <code>{uid}</code>
        </p>
        <p>
          PubBug{" "}
          <External url={"https://github.com/dnncha/pubbug/tree/" + s.pubbug_revision}>
            {s.pubbug_revision.slice(0, 10)}
          </External>{" "}
          · Calculator and bridge SHA-256 <code>{report.pubbug_sha256}</code>
        </p>
        {report.assets.map((a) => (
          <p key={a.kind}>
            <a download href={rawLink(source.id, source.revision, a.kind)}>
              Download {a.kind}
            </a>{" "}
            · SHA-256 <code>{a.hash}</code>
          </p>
        ))}
      </details>
    </>
  );
}

function Evidence({ report, uid, cell }: { report: AuditReport; uid: string; cell: number }) {
  const c = report.checks[cell - 1],
    table = report.tables[c.table - 1],
    p = c.pubbug;
  const failed = p && (p.inconclusive || p.error);
  const percent = c.rule === "percentage";
  const places = c.reported?.split(".")[1]?.length ?? 0;
  return (
    <>
      <div className="between">
        <Status state={c.state} />
        <small>{rules[c.rule]}</small>
      </div>
      <h2>{c.row_label}</h2>
      <p>{c.column_label}</p>
      <div className="calculation">
        <div>
          <small>Reported</small>
          <strong>{shown(c, c.reported)}</strong>
        </div>
        <div>
          <small>
            {percent ? "Recalculated" : c.rule === "interval" ? "Interval check" : "Valid range"}
          </small>
          <strong>{shown(c, c.computed)}</strong>
        </div>
      </div>
      {c.proof && (
        <div className="equation">
          <b>
            {num(c.proof.inputs[0])} ÷ {num(c.proof.inputs[1])} × 100
          </b>
          <small>
            Half up · {places} decimal {places === 1 ? "place" : "places"}
          </small>
        </div>
      )}
      <p className={c.state === "review" ? "caution" : "explanation"}>{c.reason}</p>
      {p && (
        <div className="pubbug">
          <div className="between">
            <h3>PubBug replay</h3>
            <span className={failed || p.mismatch ? "amber" : ""}>
              {failed ? "Inconclusive" : p.mismatch ? "Outside tolerance" : "Within tolerance"}
            </span>
          </div>
          {failed ? (
            <p>{p.error || "The second calculation was inconclusive."}</p>
          ) : (
            <>
              <p>
                {p.formula} ≈ {p.result}%
              </p>
              <small>Same counts, with a tolerance of half the last reported unit.</small>
            </>
          )}
        </div>
      )}
      <div className="cell-source">
        <div className="between">
          <h3>
            <Table2 size={16} /> {table.label} · Row {c.row} · Column {c.column}
          </h3>
          <a className="action" href={sourceLink(report, uid, cell)}>
            View cell <ArrowUpRight size={15} />
          </a>
        </div>
        <dl>
          <div>
            <dt>
              R{c.row} C{c.column}
            </dt>
            <dd>{c.raw}</dd>
          </div>
          {c.context.map(({ row, column, text }) => (
            <div key={row + "-" + column}>
              <dt>
                R{row} C{column}
              </dt>
              <dd>{text}</dd>
            </div>
          ))}
        </dl>
        <details>
          <summary>Caption and footnotes</summary>
          <p>{table.caption || "No caption extracted."}</p>
          <small>{table.locator}</small>
        </details>
      </div>
    </>
  );
}
