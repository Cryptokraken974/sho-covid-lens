"use client";
import { memo, useEffect, useRef, useState, type ReactNode } from "react";
import {
  ArrowDownToLine,
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  FileText,
  Printer,
  Search,
  RotateCcw,
  Link2,
} from "lucide-react";
import west from "../data/claims/west.json";
import east from "../data/claims/east.json";
import ukau from "../data/claims/ukau.json";
import frde from "../data/claims/frde.json";
import europe from "../data/claims/europe.json";
import usmedia from "../data/claims/usmedia.json";
import benchmarks from "../data/claims/benchmarks.json";

type Claim = {
  id: string;
  who: string;
  role: string;
  country: string;
  date: string;
  kind: string;
  topic: string;
  comparison: string;
  claim: string;
  quote: string;
  source: string;
  where: string;
  then: string;
  later: string;
  evidence: string;
  more?: string;
  verdict: string;
  why: string;
  update?: string;
  updateUrl?: string;
};
type Benchmark = (typeof benchmarks)[number];
const definitions: Record<string, string> = {
  Contradicted:
    "A documented counterexample or a direct numerical mismatch defeats the statement as worded.",
  Overstated:
    "The wording claims more certainty, broader coverage or a stronger effect than the evidence supports.",
  Revised:
    "An official update, correction or change in the evidence materially changed the original account.",
  Unresolved: "The available evidence cannot settle the specific claim, meaning or timing.",
  Qualified: "The statement holds within its scope or explicitly acknowledges the relevant uncertainty.",
};
const verdicts = Object.keys(definitions);
const featured = [
  "us-biden-infection",
  "fr-castex-contact",
  "us-maddow-chain",
  "jp-nhk-bereaved",
  "uk-bourla-children",
  "de-lauterbach-safety",
  "au-skerritt-infection",
  "kr-yonhap-breakthrough",
  "fr-macron-delta",
  "uk-jones-hospital",
  "us-trump-owens",
  "it-draghi-pass",
  "us-cdc-days",
  "us-gladstone-stop",
  "uk-az-interim",
  "us-pfizer-severe",
  "us-moderna-severe",
  "eu-pfizer-small",
  "uk-ons-third",
  "uk-ons-fourth",
  "fr-veran-symptoms",
];
const priority = (c: Claim) =>
  featured.includes(c.id) ? featured.indexOf(c.id) : 100 + verdicts.indexOf(c.verdict);
const records: Claim[] = [...west, ...east, ...frde, ...ukau, ...europe, ...usmedia].sort(
  (a, b) => priority(a) - priority(b) || a.date.localeCompare(b.date) || a.id.localeCompare(b.id),
);
const keys = ["country", "topic", "kind", "verdict"] as const;
const fieldNames = ["Location", "Topic", "Speaker type", "Assessment"];
const values = (key: (typeof keys)[number]) =>
  key === "verdict" ? verdicts : Array.from(new Set(records.map((r) => r[key]))).sort();
const places = values("country").sort(
  (a, b) =>
    records.filter((r) => r.country === b).length - records.filter((r) => r.country === a).length,
);
const spotlights: [string, string, string][] = [
  [
    "fr-veran-symptoms",
    "96% or 83%?",
    "The headline counted partly vaccinated patients with those who had never received a dose.",
  ],
  [
    "au-skerritt-infection",
    "Any infection or symptomatic illness?",
    "The announcement used the efficacy figure for illness to describe all infections.",
  ],
  [
    "uk-ons-third",
    "Did the lower rate hold every month?",
    "After England’s correction the comparison held in 17 of 20 months. The bulletin still said all months.",
  ],
  [
    "us-maddow-chain",
    "Did transmission stop with every recipient?",
    "The cited study measured infection. Later household studies documented onward spread.",
  ],
  [
    "uk-jones-hospital",
    "Who was in the 90%?",
    "A specialist life-support figure was extended to all hospitalized patients. ITV clarified the denominator.",
  ],
  [
    "uk-az-interim",
    "Why did 79% become 76%?",
    "The trial monitoring board questioned an interim announcement. The company released a newer estimate three days later.",
  ],
  [
    "jp-nhk-bereaved",
    "How did the editing change the story?",
    "A broadcasting ethics inquiry documented a misleading impression about three families. It did not determine what caused the deaths.",
  ],
  [
    "uk-bourla-children",
    "Had the UK settled the balance for children?",
    "A UK industry appeal board upheld specific code breaches over the impression given in a BBC interview.",
  ],
  [
    "de-lauterbach-safety",
    "Almost free of side effects?",
    "Routine reactions and rare serious events were already documented when the minister made the comment.",
  ],
  [
    "kr-yonhap-breakthrough",
    "Only mild cases or no symptoms?",
    "The same report also recorded 15 severe or critical cases and two deaths.",
  ],
  [
    "us-pfizer-severe",
    "Why do 100% and 95.3% both appear?",
    "The same press release used two definitions of severe disease and identified both.",
  ],
  [
    "us-gladstone-stop",
    "When do cells stop making spike?",
    "Finding RNA or antigen weeks later is a different measurement from timing new protein synthesis.",
  ],
];
const charts: Record<string, { title: string; rows: [string, number][]; note: string }> = {
  "fr-veran-symptoms": {
    title: "Reported symptomatic cases · 28 June – 4 July 2021",
    rows: [
      ["No dose", 83],
      ["Started, not fully classified", 13],
      ["Fully vaccinated", 4],
    ],
    note: "83 + 13 = 96% without a complete course. The 13% includes recent doses. These are shares of cases, not estimates of effectiveness.",
  },
  "au-skerritt-infection": {
    title: "Moderna · blinded trial efficacy",
    rows: [
      ["Symptomatic COVID", 93.2],
      ["Any infection", 82],
      ["Asymptomatic infection", 63],
    ],
    note: "The estimates use different endpoints and must not be added. The trial counted any infection from 14 days after dose two.",
  },
  "us-pfizer-severe": {
    title: "One announcement · two severe disease definitions",
    rows: [
      ["CDC · 0 vs 32 cases", 100],
      ["FDA · 1 vs 21 cases", 95.3],
    ],
    note: "Vaccine versus placebo cases. Pfizer and BioNTech disclosed both analyses on 1 April 2021.",
  },
  "uk-az-interim": {
    title: "AstraZeneca · symptomatic COVID efficacy",
    rows: [
      ["22 March · interim", 79],
      ["25 March · primary", 76],
      ["Published analysis", 74],
    ],
    note: "Estimates changed as adjudication progressed. The key question is which results had been validated when the interim figures were released.",
  },
  "us-walensky-virus": {
    title: "CDC frontline worker study · infection prevention",
    rows: [
      ["Fully immunized", 90],
      ["Partially immunized", 80],
    ],
    note: "The published analysis defined each category using 14-day thresholds. These estimates concern infection and cannot identify day-zero safety.",
  },
  "us-moderna-severe": {
    title: "Moderna · severe COVID efficacy",
    rows: [
      ["Initial · 0 vs 30 cases", 100],
      ["Later · 2 vs 106 cases", 98.2],
    ],
    note: "Vaccine versus placebo. A zero count at an early cutoff is compatible with later breakthrough cases.",
  },
};
function Chart({ id }: { id: string }) {
  const c = charts[id];
  if (!c) return null;
  return (
    <section className="cl-chart">
      <h3>{c.title}</h3>
      {c.rows.map(([label, value]) => (
        <div key={label}>
          <span>{label}</span>
          <div>
            <div style={{ width: value + "%" }} />
          </div>
          <b>{value}%</b>
        </div>
      ))}
      <p>{c.note}</p>
    </section>
  );
}
function Highlights({ choose }: { choose: (id: string) => void }) {
  return (
    <>
      <p className="cl-note">
        These cases have a checkable discrepancy, a documented ruling or a number whose meaning depends
        on its definition. Open each record for the speaker’s wording, context and evidence.
      </p>
      <div className="cl-grid">
        {spotlights.map(([id, title, blurb]) => {
          const r = records.find((c) => c.id === id)!;
          return (
            <button key={id} className="cl-card cl-highlight" onClick={() => choose(id)}>
              <span>
                {r.country} · {date(r.date)}
              </span>
              <b>{title}</b>
              <span>{blurb}</span>
              <span className="cl-h-foot">
                <span>{r.who} →</span>
                <Badge name={r.verdict} />
              </span>
            </button>
          );
        })}
      </div>
    </>
  );
}

const views = [
  "Statements",
  "Follow-ups & rulings",
  "By country",
  "Our findings",
  "Method",
  "Key checks",
];
const date = (v: string) =>
  new Date(v + "T00:00:00Z").toLocaleDateString("en-GB", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  });
const totals = (rows: Claim[], v: string) => rows.filter((r) => r.verdict === v).length;
const limits =
  "This is a selected review of public statements. A false statement alone cannot establish that its author knew it was false. Counts describe this sample only.";
const timing =
  "Each study retains its own start date. A fully vaccinated category often begins 14 days after a dose. We never reassign that interval to a vaccine safety comparison. See the day-zero trial recount for all-cause mortality.";
const sourceNote =
  "Quotation marks identify short excerpts in the source language. The English account summarizes the surrounding context. Some statements survive in secondary reports, archived extracts or official investigations. The source note identifies the record used.";
const follow =
  "Includes corrections, clarifications, industry code or broadcasting decisions and later official updates. A change in the evidence is not an admission of error.";
const bench = (r: Claim) => benchmarks.find((b) => b.id === r.comparison)!;
const fold = (s: string) =>
  s
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[’‘]/g, "'")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
const index = new Map(
  records.map((c) => [
    c.id,
    fold(
      [
        c.who,
        c.role,
        c.country,
        c.kind,
        c.quote,
        c.claim,
        c.where,
        c.date,
        c.then,
        c.later,
        c.update,
        c.topic,
        c.why,
        c.verdict,
      ].join(" "),
    ),
  ]),
);
function download() {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(
      [
        JSON.stringify(
          {
            limits,
            timing,
            sourceNote,
            definitions,
            charts,
            spotlights,
            follow,
            statements: records,
            benchmarks,
          },
          null,
          2,
        ),
      ],
      { type: "application/json" },
    ),
  );
  a.download = "Public-statements.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1200);
}
function External({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a target="_blank" rel="noreferrer" href={href}>
      {children} <ArrowUpRight size={13} aria-hidden="true" />
    </a>
  );
}
function Badge({ name }: { name: string }) {
  return (
    <span className="cl-badge" data-grade={name}>
      {name}
    </span>
  );
}
function Links({ r }: { r: Claim }) {
  return (
    <div className="cl-links">
      <External href={r.source}>Statement record</External>
      <External href={r.evidence}>Evidence</External>
      {r.more && <External href={r.more}>Further source</External>}
      {r.updateUrl && <External href={r.updateUrl}>Follow-up</External>}
    </div>
  );
}
function Measure({ b, portable }: { b: Benchmark; portable: boolean }) {
  return (
    <section className="cl-measure">
      <span>{b.title}</span>
      <b>{b.metric}</b>
      <p>{b.detail}</p>
      <small>{b.calculation}</small>
      <div className="cl-links">
        <External href={b.source}>Study or record</External>
        {!portable && <a href={b.route}>Open analysis →</a>}
      </div>
    </section>
  );
}
function Review({ r, portable }: { r: Claim; portable: boolean }) {
  return (
    <>
      <div className="cl-hero">
        <div className="cl-eye">
          {r.topic} <i /> {r.country} <i /> {date(r.date)}
        </div>
        <h2>{r.quote ? "“" + r.quote + "”" : r.claim}</h2>
        <div className="cl-by">
          <b>{r.who}</b>
          <span>{r.role}</span>
        </div>
      </div>
      <div className="cl-read">
        {r.quote && <p>{r.claim}</p>}
        <div className="cl-at">
          <External href={r.source}>{r.quote ? "Source of excerpt" : "Source of summary"}</External>{" "}
          {r.where}
        </div>
        <div className="cl-decision">
          <Badge name={r.verdict} />
          <strong>{r.why}</strong>
        </div>
        <div className="cl-compare">
          <section>
            <h3>Evidence at the time</h3>
            <p>{r.then}</p>
          </section>
          <section>
            <h3>What further checks show</h3>
            <p>{r.later}</p>
          </section>
        </div>
        {r.update && (
          <div className="cl-action">
            <h3>Follow-up on record</h3>
            <p>{r.update}</p>
          </div>
        )}
        {r.id === "uk-ons-third" && (
          <div className="cl-chart">
            <h3>Table 1 · deaths involving COVID per 100,000 person-years</h3>
            <div className="cl-rates">
              <table>
                <thead>
                  <tr>
                    {["2022", "Dose 3 original", "Dose 3 corrected", "Unvaccinated"].map((v) => (
                      <th key={v}>{v}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {[
                    ["Sep", "11.0", "49.9", "45.7"],
                    ["Oct", "19.5", "131.5", "123.8"],
                    ["Nov", "10.0", "100.0", "64.6"],
                  ].map(([m, ...v]) => (
                    <tr key={m}>
                      <th>{m}</th>
                      {v.map((n, i) => (
                        <td key={i}>{n}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p>
              Age-standardised monthly rates. Dose three starts on day 21. Dose four is counted
              separately.
            </p>
          </div>
        )}
        <Chart id={r.id} />
        <Links r={r} />
        <h3 className="cl-sub">Related COVID Lens finding</h3>
        <p className="cl-note">
          Check the population, outcome and dates before comparing. The finding below provides context
          and may cover a different setting.
        </p>
        <Measure b={bench(r)} portable={portable} />
      </div>
    </>
  );
}
type Q = Record<string, string>;
function Breakdowns({ choose }: { choose: (patch: Q) => void }) {
  return (
    <section className="cl-card">
      <h2>Coverage by country and institution</h2>
      <p>{limits} Select a number to see its source records.</p>
      <div className="rw-table" tabIndex={0}>
        <table>
          <thead>
            <tr>
              {["Location", "All", ...verdicts, "Follow-ups"].map((k) => (
                <th key={k}>{k}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {places.map((country) => {
              const data = records.filter((r) => r.country === country);
              return (
                <tr key={country}>
                  <th>
                    <button onClick={() => choose({ country })}>{country}</button>
                  </th>
                  {["", ...verdicts, "updates"].map((v) => {
                    const n =
                      v === "updates"
                        ? data.filter((r) => r.update).length
                        : v
                          ? totals(data, v)
                          : data.length;
                    return (
                      <td key={v}>
                        {n ? (
                          <button
                            aria-label={[country, v || "all", n].join(" ")}
                            onClick={() =>
                              choose(
                                v === "updates" ? { country, panel: views[1] } : { country, verdict: v },
                              )
                            }
                          >
                            {n}
                          </button>
                        ) : (
                          "—"
                        )}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
function Method() {
  return (
    <div className="cl-card">
      <h2>How to read this review</h2>
      <p>{limits}</p>
      <p>
        We chose public statements with a date, an identifiable speaker or publisher and a checkable
        assertion. The selection emphasizes widely circulated guarantees, numerical claims, vaccine
        manufacturers and documented corrections. It also includes carefully qualified statements. We did
        not rank people by their intent or reach.
      </p>
      <p>{sourceNote}</p>
      {verdicts.map((v) => (
        <div key={v} className="cl-definition">
          <Badge name={v} />
          <span>{definitions[v]}</span>
        </div>
      ))}
      <h3>What counts as a correction?</h3>
      <p>
        {follow} The assessment describes the original claim in context. A revised figure can still have
        been reasonable at the original cutoff.
      </p>
      <h3>Timing and denominators</h3>
      <p>
        {timing} Hospital admissions, occupied beds, intensive care and specialist life support count
        different populations. A death after an injection does not by itself establish the cause. The
        same applies to a positive test before death.
      </p>
      <h3>Limits of the comparison</h3>
      <p>
        We separate prevention of a positive test from prevention of symptoms, transmission, severe
        illness and death. RNA, retained antigen and new protein production require different
        measurements. Our related findings are contextual comparisons. Their dates, variants, products
        and populations may differ from the original claim.
      </p>
      <p>
        Country means the setting of the statement or the issuing organization. EU institutions are
        listed separately. Government includes former officeholders. Multiple claims from one appearance
        can be checked separately. Sources in other languages are summarized in English.
      </p>
    </div>
  );
}
const read = (): Q =>
  typeof window === "undefined" ? {} : Object.fromEntries(new URLSearchParams(location.search));
export default function ClaimsReport({ portable = false }: { portable?: boolean }) {
  const [q, setQ] = useState<Q>(read);
  const [copied, copy] = useState("");
  const list = useRef<HTMLDivElement>(null),
    detail = useRef<HTMLElement>(null);
  useEffect(() => {
    const back = () => setQ(read());
    window.addEventListener("popstate", back);
    return () => window.removeEventListener("popstate", back);
  }, []);
  const panel = Math.max(0, views.indexOf(q.panel));
  const terms = fold(q.q || "").split(/\s+/);
  const scope = records.filter(
    (r) =>
      (panel !== 1 || r.update) &&
      keys.slice(0, 3).every((k) => !q[k] || r[k] === q[k]) &&
      terms.every((t) => index.get(r.id)!.includes(t)),
  );
  const matches = scope.filter((r) => !q.verdict || r.verdict === q.verdict);
  const pos = Math.max(
    0,
    matches.findIndex((r) => r.id === q.item),
  );
  const active = matches[pos];
  function change(patch: Q, reset = false, push = false) {
    const next: Q = { ...(reset ? {} : q), ...patch, view: "claims" };
    for (const k of Object.keys(next)) if (!next[k]) delete next[k];
    const href = "?" + new URLSearchParams(next);
    try {
      if (push) history.pushState(null, "", href);
      else history.replaceState(null, "", href);
    } catch {}
    setQ(next);
    copy("");
    if (!patch.item && list.current) list.current.scrollTop = 0;
  }
  useEffect(() => {
    const box = list.current,
      btn = box?.querySelector<HTMLButtonElement>('[aria-pressed="true"]');
    if (!box || !btn) return;
    const rect = box.getBoundingClientRect(),
      selected = btn.getBoundingClientRect();
    if (selected.top < rect.top || selected.bottom > rect.bottom)
      box.scrollTop += selected.top - rect.top;
    if (selected.left < rect.left || selected.right > rect.right)
      box.scrollLeft += selected.left - rect.left;
  }, [active?.id, panel, q.q, q.country, q.verdict, q.topic, q.kind]);
  function select(r: Claim) {
    change({ item: r.id }, false, true);
    requestAnimationFrame(() => {
      if (detail.current && (innerWidth < 831 || detail.current.getBoundingClientRect().top < 0))
        detail.current.scrollIntoView({ block: "start" });
    });
  }
  const clear = () => change({ panel: views[panel] }, true);
  async function share() {
    const url = new URL(location.href);
    url.search = new URLSearchParams({ view: "claims", item: active.id }).toString();
    try {
      await navigator.clipboard.writeText(url.href);
      copy("Copied");
    } catch {
      copy("Use address bar");
      change({ item: active.id }, true);
      copy("Use address bar");
    }
  }
  return (
    <article className="vx rw ft dz cl">
      <div className="vx-screen">
        <div className="vx-heading">
          <div>
            <div className="vx-kicker">
              COVID-19 vaccine audit <span /> 28 Dec 2026
            </div>
            <h1>Public statements</h1>
            <small>
              {records.length} statements · {places.length - 1} countries + EU institutions ·{" "}
              {records.filter((r) => r.update).length} documented follow-ups
            </small>
          </div>
          <div className="vx-actions">
            <button onClick={download}>
              <ArrowDownToLine size={16} /> Evidence JSON
            </button>
            {portable ? (
              <button onClick={() => window.print()}>
                <Printer size={16} /> Print report
              </button>
            ) : (
              <a
                className="vx-pdf"
                href="/static/public-statements.pdf"
                download="Public-statements.pdf"
              >
                <FileText size={16} /> Download PDF
              </a>
            )}
          </div>
        </div>
        <div className="vx-tabs" role="group" aria-label="Statement views">
          {[0, 5, 1, 2, 3, 4].map((i) => (
            <button
              key={i}
              aria-pressed={i === panel}
              onClick={() => change({ panel: views[i] }, true, true)}
            >
              {views[i]}
            </button>
          ))}
        </div>
        {panel === 5 ? (
          <Highlights
            choose={(id) => {
              change({ item: id }, true, true);
              window.scrollTo(0, 0);
            }}
          />
        ) : panel === 2 ? (
          <Breakdowns choose={(patch) => change(patch, true, true)} />
        ) : panel === 3 ? (
          <>
            <p className="cl-note">{timing}</p>
            <div className="cl-grid">
              {benchmarks.map((b) => (
                <Measure key={b.id} b={b} portable={portable} />
              ))}
            </div>
          </>
        ) : panel === 4 ? (
          <Method />
        ) : (
          <>
            {panel === 1 && <p className="cl-note">{follow}</p>}
            <div className="cl-filters">
              <label>
                <span>Find a statement</span>
                <div>
                  <Search size={16} />
                  <input
                    aria-label="Search statements"
                    placeholder="Name, phrase or vaccine"
                    type="search"
                    value={q.q || ""}
                    onChange={(e) => change({ q: e.target.value, item: "" })}
                  />
                </div>
              </label>
              {keys.map((k, i) => (
                <label key={k}>
                  <span>{fieldNames[i]}</span>
                  <select
                    aria-label={fieldNames[i]}
                    value={q[k] || ""}
                    onChange={(e) => change({ [k]: e.target.value, item: "" })}
                  >
                    <option value="">All</option>
                    {values(k).map((x) => (
                      <option key={x} value={x}>
                        {x}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
              <button onClick={clear}>
                <RotateCcw size={14} /> Reset
              </button>
            </div>
            <div className="cl-counts" role="group" aria-label="Assessment totals">
              {verdicts.map((v) => (
                <button
                  key={v}
                  title={definitions[v]}
                  aria-pressed={q.verdict === v}
                  onClick={() => change({ verdict: q.verdict === v ? "" : v, item: "" })}
                >
                  <span data-grade={v} />
                  {v} <b>{totals(scope, v)} </b>
                </button>
              ))}
            </div>
            {!active ? (
              <div className="cl-card">
                <h2>No matching statements</h2>
                <p>Try a different spelling, location or assessment.</p>
                <button className="cl-reset" onClick={clear}>
                  Clear filters
                </button>
              </div>
            ) : (
              <div className="cl-work">
                <section className="cl-queue">
                  <div className="cl-cap">
                    <b>
                      {matches.length} {matches.length === 1 ? "statement" : "statements"}
                    </b>
                    <span>Selected cases first</span>
                  </div>
                  <div className="cl-list" ref={list}>
                    {matches.map((r) => (
                      <button key={r.id} aria-pressed={active.id === r.id} onClick={() => select(r)}>
                        <span>
                          <i data-grade={r.verdict} />
                          {r.country}
                          <time>{date(r.date)}</time>
                        </span>
                        <b>{r.who}</b>
                        <small>
                          {r.topic} · {r.verdict}
                        </small>
                      </button>
                    ))}
                  </div>
                </section>
                <section className="cl-detail" aria-label="Selected statement" ref={detail}>
                  <div className="cl-cap">
                    <span aria-live="polite">
                      Record {pos + 1} of {matches.length}
                    </span>
                    <div>
                      {!portable && (
                        <button onClick={share}>
                          <Link2 size={15} />
                          {copied || "Copy link"}
                        </button>
                      )}
                      <button
                        aria-label="Previous statement"
                        disabled={!pos}
                        onClick={() => select(matches[pos - 1])}
                      >
                        <ChevronLeft size={17} />
                      </button>
                      <button
                        aria-label="Next statement"
                        disabled={pos === matches.length - 1}
                        onClick={() => select(matches[pos + 1])}
                      >
                        <ChevronRight size={17} />
                      </button>
                    </div>
                  </div>
                  <Review r={active} portable={portable} />
                </section>
              </div>
            )}
            <p className="cl-note">{limits}</p>
          </>
        )}
      </div>
      <Print />
    </article>
  );
}
function PrintRecord({ r }: { r: Claim }) {
  return (
    <div className="cl-entry">
      <div className="cl-top">
        <span>
          {date(r.date)} · {r.topic} · {r.kind}
        </span>
        <Badge name={r.verdict} />
      </div>
      <h3>
        {r.who} <span> / {r.role}</span>
      </h3>
      {r.quote && <blockquote>“{r.quote}”</blockquote>}
      <p>{r.claim}</p>
      <p>
        <b>At the time</b> {r.then}
      </p>
      <p>
        <b>Further checks</b> {r.later}
      </p>
      <p className="cl-why">
        <b>Assessment</b> {r.why}
      </p>
      {r.update && (
        <p>
          <b>Follow-up</b> {r.update}
        </p>
      )}
      <small>{r.where}</small>
      <Links r={r} />
      <small>
        Related finding · {bench(r).title} · p. {4 + Math.floor(benchmarks.indexOf(bench(r)) / 5)}
      </small>
    </div>
  );
}
const Print = memo(function Print() {
  const sheets = places.flatMap((country) => {
    const rows = records.filter((r) => r.country === country);
    return Array.from({ length: Math.ceil(rows.length / 2) }, (_, i) => ({
      country,
      rows: rows.slice(i * 2, i * 2 + 2),
    }));
  });
  const first = 3 + Math.ceil(benchmarks.length / 5);
  function page(i: number, title: string, children: ReactNode) {
    return (
      <section className="fp-sheet" key={i}>
        <div className="fp-banner">
          <b>COVID Lens</b>
          <span>Public statements · COVID-19 vaccines</span>
          <strong>28 Dec 2026</strong>
        </div>
        {i === 1 ? <h1>{title}</h1> : <h2>{title}</h2>}
        {children}
        <div className="fp-foot">
          <div>Public statements · Evidence and context</div>
          <b>
            {i} / {sheets.length + first}
          </b>
        </div>
      </section>
    );
  }
  return (
    <div className="vx-print ft-print dz-print cl-print">
      {page(
        1,
        "Public statements",
        <>
          <p className="fp-intro">
            {records.length} claims across {places.length - 1} countries and EU institutions. We compared
            the wording with evidence available at the time, then checked later studies, corrections and
            rulings.
          </p>
          <div className="cl-cover">
            {verdicts.map((v) => (
              <div key={v}>
                <b>{totals(records, v)}</b>
                {v}
              </div>
            ))}
          </div>
          <p>{limits}</p>
          <h3>Where to look</h3>
          <p>
            Pages 2–3 highlight twelve checks. Pages 4–{first} give supporting COVID Lens comparisons.
            They provide context and do not always cover the same population or period. Use the linked
            sources under each statement for its specific assessment.
          </p>
          <div className="cl-contents">
            {places.map((c) => (
              <div key={c}>
                <b>{c}</b>
                <span>
                  {records.filter((r) => r.country === c).length} entries &nbsp; · &nbsp; p.{" "}
                  {first + 1 + sheets.findIndex((s) => s.country === c)}
                </span>
              </div>
            ))}
          </div>
          <h3>How to read the assessment</h3>
          {verdicts.map((v) => (
            <p key={v}>
              <b>{v}</b> {definitions[v]}
            </p>
          ))}
          <p>{sourceNote}</p>
          <p>{follow}</p>
          <p>{timing}</p>
        </>,
      )}
      {[0, 1].map((n) =>
        page(
          n + 2,
          n === 0 ? "Checking the numbers" : "Context and corrections",
          <>
            {spotlights.slice(6 * n, 6 * n + 6).map(([id, title, blurb]) => {
              const r = records.find((c) => c.id === id)!;
              return (
                <section key={id} className="cl-digest">
                  <div className="cl-top">
                    <span>
                      {r.who} · {r.country} · p.{" "}
                      {first + 1 + sheets.findIndex((s) => s.rows.includes(r))}
                    </span>
                    <Badge name={r.verdict} />
                  </div>
                  <h3>{title}</h3>
                  <p>{blurb}</p>
                  {charts[id] && (
                    <p>
                      <b>{charts[id].rows.map(([t, v]) => t + " " + v + "%").join("  /  ")}</b>
                    </p>
                  )}
                </section>
              );
            })}
          </>,
        ),
      )}
      {Array.from({ length: first - 3 }, (_, i) =>
        page(
          i + 4,
          "Evidence from COVID Lens",
          <div className="cl-facts">
            {benchmarks.slice(i * 5, i * 5 + 5).map((b) => (
              <Measure key={b.id} b={b} portable />
            ))}
          </div>,
        ),
      )}
      {sheets.map((s, i) =>
        page(
          i + first + 1,
          s.country,
          <>
            {s.rows.map((r) => (
              <PrintRecord r={r} key={r.id} />
            ))}
          </>,
        ),
      )}
    </div>
  );
});
