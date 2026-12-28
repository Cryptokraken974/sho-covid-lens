"use client";
import { useEffect, useState, memo, type ReactNode } from "react";
import { ArrowDownToLine, FileText, Printer } from "lucide-react";
import days from "../data/ade/timing.json";
import cases from "../data/ade/cases.json";
import immunity from "../data/ade/immunity.json";
import organs from "../data/ade/organs.json";
import persistence from "../data/ade/persistence.json";
import context from "../data/ade/context.json";

const panels = [
  "Death timing",
  "ADE & infection",
  "Long COVID",
  "Organs & immunity",
  "mRNA & DNA",
  "Methods",
];
const [brands, doses, ages, sexes] = days.labels;
const [ends, years, , gaps] = cases.labels;
const articles = [...immunity, ...organs, ...persistence, ...context];
const dictionary =
  "https://www.nzip.cz/data/isin-covid/metodicke-popisy/Otevrena-data-NR-26-30-covid-19-prehled-populace-2024-01.pdf";
type Row = (number | null)[];
type Evidence = (typeof articles)[number];
type Query = Record<string, string>;
const num = (v: number | null | undefined, k = 0) =>
  v == null ? "—" : v.toLocaleString("en-US", { minimumFractionDigits: k, maximumFractionDigits: k });
const f = (v: number | null | undefined) => num(v, 2);
const ci = (r: Row, i: number) =>
  r[i] == null
    ? "—"
    : f(r[i]) + (r[i + 1] == null ? " *" : " (" + f(r[i + 1]) + "–" + f(r[i + 2]) + ")");
const interval = (a: number, b: number) => (a === b ? String(a) : a + "–" + b);
const key = (r: Row, n: number) => r.slice(0, n).join("/");
const table = new Map(days.rows.map((r) => [key(r, 6), r as number[]]));
const keep = new Map(days.follow.map((r) => [key(r, 6), r as number[]]));
const severity = new Map(cases.rows.map((r) => [key(r, 4), r as number[]]));
const get = (p = 0, d = 0, a = 0, s = 0, l = 0, h = 13, track = false) =>
  (track ? keep : table).get([p, d, a, s, l, h].join("/"));
const graph = (p: number, d: number, a: number) =>
  Array.from({ length: 28 }, (_, t) => get(p, d, a, 0, t, t));
const sources = Array.from(new Set(articles.flatMap((x) => x.sources.map((s) => s.url))));
const guide =
  "All-cause deaths per million person-days. V and U use the same weights across calendar date, sex and birth year. RR is their rate ratio. A dash means unavailable. * Fewer than ten deaths on one side or no usable interval.";
const caution =
  "Seriously ill people may defer vaccination. A vaccination day contributes less than 24 hours after injection. Same-day records give no order of events. The early ratios cannot measure immediate protection.";
function save() {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify({ days, cases, articles, dictionary })], { type: "application/json" }),
  );
  a.download = "Timing-and-ADE.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export function Grid({ heads, rows }: { heads: string[]; rows: ReactNode[][] }) {
  return (
    <div className="rw-table" tabIndex={0}>
      <table className="fp-table fp-dense">
        <thead>
          <tr>
            {heads.map((h, i) => (
              <th key={i} scope="col">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([h, ...cells], i) => (
            <tr key={i}>
              <th scope="row">{h}</th>
              {cells.map((v, j) => (
                <td key={j}>{v}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function Article({ item }: { item: Evidence }) {
  return (
    <section className="ad-paper">
      <div className="vx-kicker">{item.level}</div>
      <h3>{item.title}</h3>
      <p>
        <strong>{item.answer}</strong>
      </p>
      <p>{item.evidence}</p>
      <p className="ad-limit">{item.limits}</p>
      <div className="ad-links">
        {item.sources.map((x) => (
          <a target="_blank" rel="noreferrer" key={x.url} href={x.url}>
            {x.label} ↗
          </a>
        ))}
      </div>
    </section>
  );
}
export function Card({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rw-card">
      <h3>{title}</h3>
      {children}
    </section>
  );
}
const dayHeads = ["Days", "Deaths", "Person-days", "V rate", "U rate", "RR (95% CI)"];
function line(label: string, r?: Row) {
  return r
    ? [
        label,
        num(Number(r[6]) + Number(r[10])),
        num(Number(r[7]) + Number(r[11])),
        f(r[13]),
        f(r[14]),
        ci(r, 15),
      ]
    : [label, "—", "—", "—", "—", "—"];
}
const spans = [
  [0, 0],
  [1, 6],
  [7, 13],
  [0, 13],
  [14, 27],
  [28, 55],
];
function dayTable(p = 0, d = 0, a = 0, s = 0) {
  return spans.map(([l, h]) => line(interval(l, h), get(p, d, a, s, l, h)));
}
function Switch() {
  return (
    <>
      <p>
        At ages 87–101, we found higher mortality in days 28–55 after dose one among people still on that
        dose. We repeated the calculation from the same first injection date and retained later doses.
      </p>
      <Grid
        heads={["First vaccine", "Deaths¹", "Days¹", "RR¹ (95% CI)", "Deaths²", "Days²", "RR² (95% CI)"]}
        rows={brands.map((name, i) => {
          const r = get(i, 1, 4, 0, 28, 55)!,
            t = get(i, 1, 4, 0, 28, 55, true)!;
          return [name, num(r[6]), num(r[7]), ci(r, 15), num(t[6]), num(t[7]), ci(t, 15)];
        })}
      />
      <p className="fp-small">
        ¹ Stop before dose two. ² Continue through later doses. Days are matched person-days. Both
        analyses compare with people still unvaccinated on the same calendar days. Neither restricts to
        DCCI zero.
      </p>
      <p>
        The first rule removed {num(100 * (1 - 795200 / 3410521), 1)}% of the available time. It can
        leave people who delayed another dose because they were ill. The data do not say why someone
        delayed. The second rule includes time after later doses, so it cannot isolate dose one either.
      </p>
    </>
  );
}
function Bars({
  p = 0,
  d = 0,
  a = 0,
  compact = false,
}: {
  p?: number;
  d?: number;
  a?: number;
  compact?: boolean;
}) {
  const [hover, setHover] = useState(0);
  const points = graph(p, d, a);
  const max = Math.max(1, ...points.map((r) => r?.[12] ?? 0));
  const t = points[hover];
  return (
    <div className="ad-chart">
      <div className="ad-pair">
        <span>Deaths per million person-days</span>
        <strong>Peak {num(max, 1)}</strong>
      </div>
      <div className="ad-plot">
        {points.map((r, i) => {
          const val = r?.[12];
          const name = "Day " + i + " · " + f(val);
          return (
            <button
              key={i}
              type="button"
              aria-label={name}
              title={name}
              onFocus={() => setHover(i)}
              onClick={() => setHover(i)}
              onMouseEnter={() => setHover(i)}
              aria-pressed={!compact && hover === i}
            >
              <i style={{ height: val == null ? "0%" : (100 * val) / max + "%" }} />
            </button>
          );
        })}
      </div>
      <div className="ad-axis">
        {[0, 7, 14, 21, 27].map((i) => (
          <span key={i} style={{ gridColumn: i + 1 }}>
            {i}
          </span>
        ))}
      </div>
      <div className="ad-pair">
        <span>Days since injection</span>
        <span>0–13 in gold</span>
      </div>
      {!compact && (
        <p aria-live="polite">
          Day {hover} ·{" "}
          {t
            ? num(t[6] + t[10]) +
              " deaths over " +
              num(t[7] + t[11]) +
              " days · " +
              f(t[12]) +
              " per million"
            : "No published cell"}
        </p>
      )}
    </div>
  );
}
type Props = { q: Query; set: (x: Query) => void };
function Picks({
  q,
  set,
  groups,
  labels,
  fields,
}: Props & { groups: string[][]; labels: string[]; fields: string[] }) {
  return (
    <div className="cp-controls">
      {groups.map((options, i) => (
        <label className="rw-field" key={fields[i]}>
          {labels[i]}
          <select
            value={options.includes(q[fields[i]]) ? q[fields[i]] : options[0]}
            onChange={(e) => set({ [fields[i]]: e.target.value })}
          >
            {options.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </label>
      ))}
    </div>
  );
}
function Timing({ q, set }: Props) {
  const groups = [brands, doses, ages, sexes];
  const labels = ["Vaccine", "Dose", "Age in 2021", "Sex"];
  const fields = ["manufacturer", "doseNo", "ageBand", "sexBand"];
  const [p, d, a, s] = groups.map((x, i) => Math.max(0, x.indexOf(q[fields[i]])));
  const r = get(p, d, a, s);
  const plot = (a === 0 || a === 4) && !s;
  return (
    <>
      <Picks {...{ q, set, groups, labels, fields }} />
      <section className="dz-panel">
        <div className="dz-large">
          <div className="vx-kicker">All-cause deaths · days 0–13</div>
          <strong>{r ? num(r[6] + r[10]) : "—"}</strong>
          <span>{r ? num(r[7] + r[11]) + " person-days" : "Insufficient exposed time"}</span>
          <p>
            {r
              ? "Matched rate ratio " + ci(r, 15) + " against still-unvaccinated time."
              : "Fewer than 100 person-days or no matching selection."}
          </p>
        </div>
        {plot && r ? (
          <Bars key={[p, d, a].join()} p={p} d={d} a={a} />
        ) : (
          <p>
            Daily curves are available for both sexes combined, for all ages or ages 87–101. Interval
            results for your selection appear below.
          </p>
        )}
      </section>
      <div className="oa-callout">
        <b>What can explain an unusually low day-zero rate?</b>
        <p>{caution}</p>
      </div>
      <Card title="When did deaths occur?">
        <Grid heads={dayHeads} rows={dayTable(p, d, a, s)} />
        <p>{guide}</p>
        <p className="rw-note">
          The 0–13 total includes the first three rows. Time stops before the next dose. All doses
          combines non-overlapping intervals. The current product determines attribution, including
          bivalent formulations. The chart uses crude rates.
        </p>
        <details className="cp-check">
          <summary>Inspect matched denominators</summary>
          <Grid
            heads={[
              "Days",
              "V deaths",
              "V days",
              "U deaths",
              "U days",
              "Unmatched V days",
              "Unmatched V deaths",
            ]}
            rows={spans.map(([l, h]) => {
              const t = get(p, d, a, s, l, h);
              return [interval(l, h), ...[6, 7, 8, 9, 11, 10].map((i) => num(t?.[i]))];
            })}
          />
        </details>
      </Card>
      <Card title="What the first 14 days show across all groups">
        <p>
          We counted 61 deaths on the injection date, 1,602 in days 1–6 and 2,710 in days 7–13 across
          18,157,418 injections. None of the 194 overlapping comparisons with a calculable interval
          showed a higher rate in days 0–13. Four sparse estimates exceeded one, each based on a single
          vaccinated death. Rare specific harms may be invisible in all-cause totals.
        </p>
      </Card>
      <Card title="Why the result changes after dose one · fixed ages 87–101">
        <Switch />
      </Card>
      <div className="ad-papers">
        <Article item={context[2]} />
        <Article item={organs[1]} />
        <Article item={organs[0]} />
        <Article item={context[0]} />
      </div>
    </>
  );
}
function CaseTable({ end = 0, y = 0, p = 0 }: { end?: number; y?: number; p?: number }) {
  return (
    <Grid
      heads={[
        "Dose to test",
        "V events / cases",
        "U events / cases",
        "V per 1,000",
        "U per 1,000",
        "Ratio (95% CI)",
      ]}
      rows={gaps.map((name, g) => {
        const r = severity.get([end, y, p, g].join("/"));
        return r
          ? [
              name,
              num(r[5]) + " / " + num(r[4]),
              num(r[7]) + " / " + num(r[6]),
              f(r[10]),
              f(r[11]),
              ci(r, 12),
            ]
          : [name, "—", "—", "—", "—", "—"];
      })}
    />
  );
}
const caseNote =
  "Same-week doses are shown separately because the test and injection cannot be ordered. The first row pools all earlier weeks. Counts overlap across rows. Rates share weights by test week, age band, sex and test type. * Sparse events.";
const caseLimits =
  "We compare documented events among first recorded positive tests. Testing, exposure, undetected earlier infections, frailty, treatment and selection into the infected group can change both rates. The data contain no measurements of antibody function.";
const meaning =
  "Antibody-dependent enhancement (ADE) would mean antibodies worsened a subsequent infection. That requires an infection and evidence about its mechanism. A death following vaccination alone cannot answer this question.";
const positive =
  "In the combined 2021–23 analysis, the ICU ratio for tests one week after AstraZeneca was 1.03 (0.76–1.39). The same-week death ratio was 1.004 (0.65–1.55). Both intervals include one. Small effects or specific susceptible groups remain possible.";
function CasePanel({ q, set }: Props) {
  const groups = [ends, years, brands],
    fields = ["endpoint", "caseYear", "caseBrand"];
  const [end, y, p] = groups.map((a, i) => Math.max(0, a.indexOf(q[fields[i]])));
  const row = severity.get([end, y, p, 0].join("/"));
  return (
    <>
      <div className="oa-callout">
        <b>What would clinical ADE look like?</b>
        <p>{meaning}</p>
      </div>
      <Card title="Severity after a first recorded infection">
        <Picks {...{ q, set, groups, fields }} labels={["Outcome", "Test year", "Latest vaccine"]} />
        <p>
          We count{" "}
          {end
            ? "all-cause deaths"
            : "first ICU starts with COVID recorded as the primary reason for admission"}{" "}
          in the test week and three following weeks. V indicates a documented dose. U indicates no dose
          by the test week.
        </p>
        <CaseTable end={end} y={y} p={p} />
        <p>{caseNote}</p>
        {row && (
          <p className="rw-note">
            For all earlier weeks, {num(row[8])} vaccinated cases with {num(row[9])} events had no
            matching comparison. Each row requires at least 100 exposed cases before matching.
          </p>
        )}
        <p>{caseLimits}</p>
      </Card>
      <Card title="Did any estimates exceed one?">
        <p>{positive}</p>
      </Card>
      <Article item={immunity[0]} />
    </>
  );
}
function LongTable({ byProduct = false }: { byProduct?: boolean }) {
  return (
    <Grid
      heads={["Product", "Weeks", "At start", "Deaths", "Person-weeks"]}
      rows={cases.longRows
        .filter((r) => (byProduct ? r[0] && r[1] === 0 && r[2] === 12 : !r[0]))
        .map(([p, l, h, , start, d, t]) => [brands[p], interval(l, h), num(start), num(d), num(t)])}
    />
  );
}
function Long() {
  return (
    <>
      <p>
        We found {num(cases.longFlow[0])} first-infection records with a Long COVID claim at least 12
        weeks after positivity. Of these, {num(cases.longFlow[1])} had a later dose by the end of 2023.
        We retained {num(cases.longFlow[2])} whose first subsequent dose was one of the three products
        and whose start allowed 13 calendar weeks before the cutoff.
      </p>
      <LongTable />
      <LongTable byProduct />
      <p>
        The injection week and the following week each had one recorded death. Week zero can include
        pre-injection days. Person-time stops before another dose, after death or at the end of week 12.
        Product rows give totals for weeks 0–12.
      </p>
      <p>
        The code records a claim. It cannot confirm continuing symptoms, severity or complete follow-up.
        The 54 deaths have no comparable untreated group in this calculation. No vaccine-attributable
        death count can be derived.
      </p>
      <p>
        Separately, among {num(cases.longFlow[5])} claims allowing 13 calendar weeks from the claim
        itself, {cases.longFlow[4]} deaths were recorded in those weeks across all vaccination histories.
        This overlapping group uses a different time origin and cannot serve as a control.
      </p>
    </>
  );
}
function Methods() {
  return (
    <>
      <h3>Exact dates · 27 December 2020 to 31 December 2022</h3>
      <p>
        We analyzed {num(days.cohort)} Czech records with known sex, birth by 2016, no recorded earlier
        death and no later dose missing the first. Age is the age reached in 2021. All ages includes
        people older than 101. Dates cover seven dose positions. A person can contribute before and after
        vaccination. Time ends at death or the cutoff.
      </p>
      <p>
        We count all-cause deaths. The day of vaccination counts as day zero. We assign days to the
        latest dose and its manufacturer until the next dose. We include pediatric and updated
        formulations with their manufacturer. This expands the original product codes in the earlier
        report. The later-dose sensitivity retains the first brand. Cells below 100 exposed person-days
        are omitted.
      </p>
      <h3>Weekly records · tests in 2021–23</h3>
      <p>
        We retained first recorded infections from the week of 4 January 2021 through 4 December 2023
        with known sex, birth bands 1920–2014 and a documented PCR or antigen test. Reports with an
        earlier death were excluded. ICU starts and LPZ all-cause death weeks run from the positive week
        through three weeks later. An absent record can mean an unrecorded event. Exposure is fixed at
        testing. Controls can be vaccinated later. We miss ICU starts before the test.
      </p>
      <p>
        The Long COVID analysis separately allows earlier tests and requires a post-test claim and then a
        dose in a strictly later week. Of {num(cases.checks[1])} claims among {num(cases.checks[0])}{" "}
        first infections with known sex and date, {num(cases.checks[2])} preceded the test week and{" "}
        {cases.checks[3]} followed an LPZ death week. Neither chronology qualifies for the post-claim
        calculation. In the full first-infection extract, {num(cases.checks[4])} LPZ death weeks preceded
        the test week and {num(cases.checks[5])} first doses followed an LPZ death week. The records
        alone cannot explain these conflicts.
      </p>
      <h3>Weighting and uncertainty</h3>
      <p>
        Let V and U be person-days or cases and A and B be events. Within strata with both groups, use
        weights VU/(V+U) for both rates. Divide the weighted exposed rate by the weighted comparison
        rate. The nominal 95% intervals use Mantel–Haenszel log variance. They omit repeated comparisons,
        imperfect linkage, residual confounding and correlated contributions.
      </p>
      <p>
        The releases have no common person key. The dated release lacks clinical histories. The weekly
        mirror has 16,726 more rows than documented. We verified its length, schema and 35.7% of official
        CSV bytes. Neither release verifies residence and continuous follow-up. We have no causal
        estimate for the previous DCCI-zero cohort.
      </p>
      <p className="ad-links">
        <a href={days.source.url} target="_blank" rel="noreferrer">
          Dated Czech records ↗
        </a>
        <a href={cases.source.url} target="_blank" rel="noreferrer">
          NZIP weekly release ↗
        </a>
        <a href={dictionary} target="_blank" rel="noreferrer">
          Czech data dictionary ↗
        </a>
      </p>
    </>
  );
}
function PaperGroup({ items }: { items: Evidence[] }) {
  return (
    <div className="ad-papers">
      {items.map((x) => (
        <Article item={x} key={x.title} />
      ))}
    </div>
  );
}
const immune = [immunity[1], immunity[4], immunity[2]];
const rare = [organs[1], organs[0], context[0]];
const material = [persistence[0], persistence[1], context[1]];
const dna = persistence.slice(2);
const query = () =>
  typeof window === "undefined" ? {} : Object.fromEntries(new URLSearchParams(location.search));
export default function Ade({ tabs, portable = false }: { tabs?: ReactNode; portable?: boolean }) {
  const [q, setQ] = useState<Query>(query);
  useEffect(() => {
    const read = () => setQ(query());
    window.addEventListener("popstate", read);
    return () => window.removeEventListener("popstate", read);
  }, []);
  function set(change: Query) {
    const next = { ...q, ...change };
    setQ(next);
    try {
      history.replaceState(null, "", "?" + new URLSearchParams(next));
    } catch {}
  }
  const view = Math.max(0, panels.indexOf(q.topic));
  return (
    <article className="vx rw ft cp dz oa ad">
      <div className="vx-screen">
        <div className="vx-heading">
          <div>
            <div className="vx-kicker">
              Safety investigation <span /> 28 Dec 2026
            </div>
            <h1>Deaths after vaccination &amp; ADE</h1>
            <small>
              Pfizer · Moderna · AstraZeneca &nbsp; / &nbsp; Two Czech datasets · {sources.length}{" "}
              research and regulatory links
            </small>
          </div>
          <div className="vx-actions">
            <button onClick={save}>
              <ArrowDownToLine size={16} />
              Evidence JSON
            </button>
            {portable ? (
              <button onClick={() => window.print()}>
                <Printer size={16} />
                Print report
              </button>
            ) : (
              <a className="vx-pdf" href="/static/timing-and-ade.pdf" download="Timing-and-ADE.pdf">
                <FileText size={16} />
                Download PDF
              </a>
            )}
          </div>
        </div>
        {tabs}
        {!portable && (
          <p className="cp-authors">
            <a href="?view=claims">
              Public statements · Check the original promises against the evidence →
            </a>
          </p>
        )}
        <div className="oa-nav" role="group" aria-label="Safety investigation">
          {panels.map((label, i) => (
            <button key={i} aria-pressed={i === view} onClick={() => set({ topic: label })}>
              {label}
            </button>
          ))}
        </div>
        {view === 0 ? (
          <Timing {...{ q, set }} />
        ) : view === 1 ? (
          <CasePanel {...{ q, set }} />
        ) : view === 2 ? (
          <>
            <Card title="First vaccination after a recorded Long COVID claim">
              <Long />
            </Card>
            <PaperGroup items={[immunity[3], immunity[4]]} />
          </>
        ) : view === 3 ? (
          <PaperGroup items={[...organs, ...immune, context[0], context[2]]} />
        ) : view === 4 ? (
          <PaperGroup items={[...material, context[2], ...dna]} />
        ) : (
          <>
            <Card title="Methods & sources">
              <Methods />
            </Card>
            <p>
              Targeted review. Open each evidence card’s cited papers for the full methods and population
              definitions.
            </p>
          </>
        )}
      </div>
      <Print />
    </article>
  );
}

function Sheet({
  n,
  title,
  lead,
  children,
}: {
  n: number;
  title: string;
  lead: string;
  children: ReactNode;
}) {
  return (
    <section className="fp-sheet">
      <div className="fp-banner">
        <b>COVID Lens</b>
        <span>Safety investigation</span>
        <strong>28 Dec 2026</strong>
      </div>
      {n === 1 ? <h1>{title}</h1> : <h2>{title}</h2>}
      <p className="fp-intro">{lead}</p>
      {children}
      <div className="fp-foot">
        <div>
          <a href={days.source.url}>Exact dates</a>
          <a href={cases.source.url}>Weekly release</a>
          <a href={dictionary}>Field definitions</a>
        </div>
        <b>{String(n).padStart(2, "0")} / 12</b>
      </div>
    </section>
  );
}
const Print = memo(function Print() {
  return (
    <div className="vx-print ft-print dz-print ad-print">
      <Sheet
        n={1}
        title="Deaths after vaccination & ADE"
        lead="The Czech data show no general increase in all-cause mortality immediately after vaccination. Cause-specific studies document rare fatal complications. These findings can coexist."
      >
        <h3>When were deaths recorded?</h3>
        <p>
          Across 18,157,418 Pfizer, Moderna and AstraZeneca doses through 2022, we counted 61 deaths on
          the recorded injection date and 4,373 in days 0–13, including day zero. These counts include
          deaths from every cause. The chart shows crude rates by day after the latest dose.
        </p>
        <Bars compact />
        <Grid heads={dayHeads} rows={dayTable()} />
        <p className="fp-small">
          {guide} Deaths and days include all exposed time. V and U denote vaccinated and
          still-unvaccinated time. The 0–13 row combines the preceding three intervals.
        </p>
        <div className="fp-note">
          <b>Why the very low initial rate needs caution</b>
          <p>{caution}</p>
        </div>
        <h3>Could antibodies make a later infection worse?</h3>
        <p>
          {meaning} In matched first infections, we found fewer recorded ICU starts and deaths following
          an earlier dose. This cannot exclude rare enhancement or measure antibody activity.
        </p>
        <p className="fp-small">
          Pages 2–5 cover dose timing, selection, severity and Long COVID. Pages 6–11 review immune
          function, organs, vaccine material and cancer. Page 12 gives the methods. The evidence review
          is targeted and does not establish individual causation.
        </p>
      </Sheet>
      <Sheet
        n={2}
        title="The first fourteen days"
        lead="Every injection day is included. No one contributes unvaccinated time after a first dose. The exact-date file cannot distinguish causes of death or identify people with DCCI zero."
      >
        <h3>Days 0–13 by product and dose</h3>
        <Grid
          heads={["Product · dose", ...dayHeads.slice(1)]}
          rows={brands.flatMap((p, i) =>
            [0, 1, 2, 3, 4, 5]
              .filter((d) => get(i, d))
              .map((d) => line(p + " · " + (d ? doses[d] : "all"), get(i, d))),
          )}
        />
        <p className="fp-small">
          {guide} We omit rows with fewer than 100 exposed person-days. Rows for all doses overlap the
          corresponding numbered rows. The comparison group can recur. Doses 5–7 are combined.
        </p>
        <h3>Ages 87–101 · all three products and all doses</h3>
        <Grid heads={dayHeads} rows={dayTable(0, 0, 4)} />
        <p className="fp-small">
          Age reached in 2021. Updated formulations are included. These estimates cannot rank products.
          Calendar timing, age, prior health, eligibility and dosing schedules vary by vaccine.
        </p>
      </Sheet>
      <Sheet
        n={3}
        title="What changes after a second dose?"
        lead="A higher rate among people still on dose one requires a check of who remained in that group."
      >
        <Switch />
        <h3>Ages 87–101 · death rates by first-dose follow-up rule</h3>
        <Grid
          heads={["Days", "Rule", ...dayHeads.slice(1)]}
          rows={[
            [0, 13],
            [14, 27],
            [28, 55],
          ].flatMap(([l, h]) =>
            [false, true].map((track) => [
              interval(l, h),
              ...line(track ? "Continue" : "Stop", get(0, 1, 4, 0, l, h, track)),
            ]),
          )}
        />
        <p className="fp-small">{guide}</p>
        <div className="fp-note">
          <b>The largest differences occurred with the shorter time on dose one</b>
          <p>
            Pfizer’s ratio changed from 2.70 to 0.53 and Moderna’s from 2.63 to 0.67. AstraZeneca’s
            changed from 0.58 to 0.59. Dose spacing varies. These changes do not quantify harm caused or
            avoided by another dose.
          </p>
        </div>
        <h3>How many comparisons went the other way?</h3>
        <p>
          Across 194 overlapping product, dose, age and sex selections with an interval for days 0–13,
          none had a point estimate above one. Four additional rows were above one with just one
          vaccinated death each. These comparisons are exploratory, share cases and do not rule out
          specific injuries.
        </p>
        <p>
          All-cause death is a broad outcome. Fatal clotting or myocarditis events can be too rare to
          change the overall pattern. Individual clinical review and cause-specific studies address a
          different question.
        </p>
      </Sheet>
      <Sheet
        n={4}
        title="Severity after a positive test"
        lead="Vaccine-associated enhanced disease would raise concern if prior vaccination predicted more severe illness after infection. The Czech file can screen clinical patterns but has no direct measure of ADE."
      >
        <h3>First ICU start · COVID as primary reason for admission</h3>
        <CaseTable />
        <h3>All-cause death after the positive test</h3>
        <CaseTable end={1} />
        <p className="fp-small">
          V indicates vaccination by the positive week. U indicates no dose then. We count the test week
          and three more weeks. {caseNote}
        </p>
        <h3>Any earlier week · by most recent product</h3>
        <Grid
          heads={[
            "Product",
            "ICU V / 1,000",
            "ICU U / 1,000",
            "ICU ratio (95% CI)",
            "Death ratio (95% CI)",
          ]}
          rows={brands.map((name, p) => {
            const a = severity.get([0, 0, p, 0].join("/"))!,
              b = severity.get([1, 0, p, 0].join("/"))!;
            return [name, f(a[10]), f(a[11]), ci(a, 12), ci(b, 12)];
          })}
        />
        <p>{positive}</p>
        <div className="fp-note">
          <b>Limits on inference</b>
          <p>{caseLimits}</p>
        </div>
      </Sheet>
      <Sheet
        n={5}
        title="Vaccination after a Long COVID claim"
        lead="This analysis begins at a recorded dose after a claim. It cannot determine whether a person still had symptoms at vaccination."
      >
        <Long />
        <Article item={immunity[3]} />
      </Sheet>
      <Sheet
        n={6}
        title="Immediate allergy or enhanced disease?"
        lead="An allergic reaction can start on the injection day. Antibody-dependent enhancement requires a subsequent infection. They have different mechanisms and require different evidence."
      >
        <PaperGroup items={[context[2], immunity[0]]} />
        <div className="fp-note">
          <b>What the 61 same-day deaths tell us</b>
          <p>
            There were 19 on dose one, 25 on dose two, 10 on dose three and 7 on dose four. The dated
            file lacks an hour of death, clinical findings and a cause of death. It cannot identify
            anaphylaxis, myocarditis or ADE in any of these records.
          </p>
        </div>
      </Sheet>
      <Sheet
        n={7}
        title="Antibodies and T-cell memory"
        lead="Laboratory findings and observed illness answer different questions. A measurable immune change can be important even when its long-term clinical meaning is uncertain."
      >
        <PaperGroup items={immune} />
      </Sheet>
      <Sheet
        n={8}
        title="Heart, blood and fatal events"
        lead="The clearest evidence for serious harm comes from specific diagnoses, detailed clinical review and population comparisons. The absolute risks depend on age, sex, product and dose."
      >
        <PaperGroup items={rare} />
      </Sheet>
      <Sheet
        n={9}
        title="Nerves, brain, placenta and kidneys"
        lead="The strength of a signal depends on the outcome, the exposed population and whether another study reproduced it."
      >
        <PaperGroup items={organs.slice(2)} />
      </Sheet>
      <Sheet
        n={10}
        title="How long can vaccine material persist?"
        lead="Finding a sequence, an intact RNA molecule, a lipid or an antigen gives different information. None alone establishes continuing biological activity or organ damage."
      >
        <PaperGroup items={material} />
      </Sheet>
      <Sheet
        n={11}
        title="SV40, residual DNA and cancer"
        lead="The Pfizer manufacturing template includes a regulatory sequence derived from simian virus 40. DNA fragments, gene expression, integration and disease each require separate evidence."
      >
        <PaperGroup items={dna} />
        <div className="fp-note">
          <b>Reading the audit</b>
          <p>
            The dose-timing and severity analyses are observational. The two public releases cannot
            establish residence or continuous medical observation. The data and methods are available
            from the dashboard.
          </p>
        </div>
      </Sheet>
      <Sheet
        n={12}
        title="How we counted events"
        lead="The two Czech extracts supply different kinds of evidence. We analyzed them independently and did not attempt to link a person across releases."
      >
        <Methods />
      </Sheet>
    </div>
  );
});
