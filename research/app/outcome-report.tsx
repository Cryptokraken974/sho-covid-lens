"use client";
import { memo, useEffect, useState, type ReactNode } from "react";
import {
  ArrowDownToLine,
  ArrowRight,
  ArrowUpRight,
  ChevronDown,
  FileText,
  Printer,
  Search,
  Scale,
  BookOpen,
} from "lucide-react";
import {
  index,
  ons,
  audit,
  estimates,
  findings,
  byFinding,
  byId,
  focus,
  labels,
  name,
  fmt,
  value,
  interval,
  percent,
  monthName,
  eng,
  products,
  weeks,
  sources,
  report,
  titleDate,
  crude,
  getSeries,
  original,
  onsRefs,
  type Ref,
  type Estimate,
  type Finding,
  type Product,
} from "./outcomes";

const tabs = {
  overview: "Overview",
  trials: "Trials & rollout",
  safety: "Safety",
  mortality: "Mortality",
  findings: "Findings",
  estimates: "Estimates",
  sources: "Methods & sources",
};
type Tab = keyof typeof tabs;
type Params = Record<string, string>;
type Nav = { q: Params; go: (tab: Tab, params?: Params) => void; set: (patch: Params) => void };
const outcomes = [...new Set(estimates.map((e) => e.outcome))];
const studies = [...new Set(estimates.map((e) => e.study))];
const defaultMonth = "2022-11";
const tone = ["green", "blue", "amber"];
const axis = ["#168a7b", "#577fdc", "#cd8130"];
function saveData() {
  const url = URL.createObjectURL(new Blob([JSON.stringify(report)], { type: "application/json" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = "covid-lens-outcomes.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
function Refs({ refs }: { refs: Ref[] }) {
  return (
    <div className="rw-refs">
      {refs.map(({ id, at, page }, i) => {
        const s = sources[id];
        return (
          <a
            key={i}
            href={s.url + (page && s.file.endsWith(".pdf") ? "#page=" + page : "")}
            target="_blank"
            rel="noreferrer"
          >
            <ArrowUpRight size={14} />
            <span>
              {s.file.startsWith("ons") ? s.file : s.issuer} · {at}
              {page ? " · PDF " + page : ""}
            </span>
          </a>
        );
      })}
    </div>
  );
}
function Select({
  label,
  options,
  current,
  change,
}: {
  label: string;
  options: Record<string, string>;
  current: string;
  change: (v: string) => void;
}) {
  return (
    <label className="rw-field">
      {label}
      <select aria-label={label} value={current} onChange={(e) => change(e.target.value)}>
        {Object.entries(options).map(([v, n]) => (
          <option key={v} value={v}>
            {n}
          </option>
        ))}
      </select>
    </label>
  );
}
const choices = (values: string[]) => Object.fromEntries(values.map((v) => [v, v]));
function Intro({ label, title, children }: { label: string; title: string; children?: ReactNode }) {
  return (
    <div className="rw-intro">
      <div className="vx-kicker">{label}</div>
      <h2>{title}</h2>
      {children && <p>{children}</p>}
    </div>
  );
}
function Stats({ e }: { e: Estimate }) {
  return (
    <span className="rw-stat">
      <b>{value(e)}</b>
      <small>{interval(e)}</small>
    </span>
  );
}
function Evidence({ e }: { e: Estimate }) {
  return (
    <div className="rw-evidence">
      <p>
        <b>
          {e.study} · {e.location}
        </b>{" "}
        · {e.period} · {e.variant}
      </p>
      <p>
        <b>Population</b> {e.population}. {e.design}
      </p>
      <p>
        <b>Comparison</b> {e.comparator}
      </p>
      <p>
        <b>Prior infection</b> {e.prior}
      </p>
      <p>
        <b>Model</b> {e.adjustment}
      </p>
      <p>
        <b>Limit</b> {e.limitations}
      </p>
      <Refs refs={e.refs} />
    </div>
  );
}
function Rows({ rows }: { rows: Estimate[] }) {
  return (
    <div className="rw-rows">
      {rows.map((e) => (
        <details key={e.id}>
          <summary>
            <span>
              <b>
                {name(e)} · {e.dose}
              </b>
              <small>
                {e.study} · {e.location}
              </small>
            </span>
            <span>
              {e.outcome} · {e.measure}
              <small>
                {e.variant} · {e.population} · {e.window}
              </small>
            </span>
            <Stats e={e} />
            <ChevronDown size={16} />
          </summary>
          <Evidence e={e} />
        </details>
      ))}
    </div>
  );
}
function Estimates({ q, set }: Nav) {
  const matches = estimates.filter(
    (e) =>
      (!q.product || e.products.includes(q.product)) &&
      (!q.study || q.study === e.study) &&
      (!q.outcome || q.outcome === e.outcome) &&
      (!q.id || e.id === q.id) &&
      (!q.search ||
        q.search
          .toLowerCase()
          .trim()
          .split(/\s+/)
          .every((t) =>
            [
              name(e),
              e.dose,
              e.population,
              e.period,
              e.study,
              e.outcome,
              e.location,
              e.variant,
              e.prior,
              e.window,
              e.design,
              e.measure,
              e.id,
            ]
              .join(" ")
              .toLowerCase()
              .includes(t),
          )),
  );
  return (
    <section className="rw-card">
      <Intro label="Evidence explorer" title="Study estimates">
        Open a row to inspect the design, comparator and exact table. Intervals are 95% confidence
        intervals. VE is estimated effectiveness, IRR is an incidence rate ratio and excess denotes
        additional events per million.
      </Intro>
      <div className="rw-filters">
        <label className="rw-field">
          Search evidence
          <span className="rw-search">
            <Search size={16} />
            <input
              type="search"
              value={q.search || ""}
              placeholder="BA.2, age, country…"
              onChange={(e) => set({ search: e.target.value, id: "" })}
            />
          </span>
        </label>
        <Select
          label="Exposure"
          current={q.product || ""}
          options={{ "": "All exposures", ...labels }}
          change={(product) => set({ product, id: "" })}
        />
        <Select
          label="Outcome"
          current={q.outcome || ""}
          options={{ "": "All outcomes", ...choices(outcomes) }}
          change={(outcome) => set({ outcome, id: "" })}
        />
        <Select
          label="Study"
          current={q.study || ""}
          options={{ "": "All studies", ...choices(studies) }}
          change={(study) => set({ study, id: "" })}
        />
      </div>
      <div className="rw-between">
        <b aria-live="polite">
          {matches.length} of {estimates.length} estimates
        </b>
        <button
          className="rw-link"
          onClick={() => set({ outcome: "", search: "", product: "", study: "", id: "" })}
        >
          Clear filters
        </button>
      </div>
      {matches.length ? <Rows rows={matches} /> : <p>No estimate matches all selected filters.</p>}
    </section>
  );
}
function FindingText({ f }: { f: Finding }) {
  return (
    <>
      <p className="rw-lede">{f.summary}</p>
      <p>{f.evidence}</p>
      <p>{f.interpretation}</p>
      <p className="rw-note">{f.limitations}</p>
      <Refs refs={f.refs} />
    </>
  );
}
const topic = (id: string) =>
  id.startsWith("ons-")
    ? "Mortality"
    : id.startsWith("severe-")
      ? "Severe outcomes"
      : id.startsWith("safety-")
        ? "Safety"
        : "Infection & symptoms";
function Findings({ q, set, go }: Nav) {
  const filtered = firstFindings.filter((f) => !q.topic || q.topic === topic(f.id));
  const f = filtered.find((f) => f.id === q.id) ?? filtered[0] ?? findings[0];
  return (
    <div className="rw-split">
      <section className="rw-card rw-list">
        <Select
          label="Review findings"
          options={{
            "": "All " + findings.length + " findings",
            ...choices([...new Set(findings.map((f) => topic(f.id)))]),
          }}
          current={q.topic || ""}
          change={(topic) => set({ topic, id: "" })}
        />
        <div>
          {filtered.map((item) => (
            <button key={item.id} aria-pressed={f.id === item.id} onClick={() => set({ id: item.id })}>
              <small>{topic(item.id)}</small>
              {item.title}
            </button>
          ))}
        </div>
      </section>
      <section className="rw-card" aria-live="polite">
        <Intro label={topic(f.id)} title={f.title} />
        <FindingText f={f} />
        {f.month ? (
          <button
            className="rw-link"
            onClick={() => go("mortality", { month: f.month!, cause: f.cause! })}
          >
            Inspect the monthly data <ArrowRight size={15} />
          </button>
        ) : (
          <>
            <h3>Related estimates · 95% CI</h3>
            <Rows rows={f.estimateIds.map((k) => byId[k])} />
          </>
        )}
      </section>
    </div>
  );
}
const firstFindings = [
  ...focus.map((k) => byFinding[k]),
  ...findings.filter((f) => !focus.includes(f.id)),
];
function LinkTo({ go, id, label }: { go: Nav["go"]; id: string; label?: string }) {
  return (
    <button className="rw-link" onClick={() => go("findings", { id })}>
      {label ?? byFinding[id].title}
      <ArrowRight size={15} />
    </button>
  );
}

type Line = { label: string; values: (number | null)[]; unreliable?: boolean[]; color: number };
function Chart({
  lines,
  dates,
  units,
  selected,
  pick,
  limit,
}: {
  lines: Line[];
  dates: string[];
  units: string;
  selected?: number;
  pick?: (i: number) => void;
  limit?: number;
}) {
  const all = lines.flatMap((l) => l.values).filter((x): x is number => x !== null);
  const max = limit ?? Math.max(1, ...all),
    step = 10 ** Math.floor(Math.log10(max / 4)),
    top = limit ?? Math.ceil(max / (step * 4)) * step * 4;
  const min = Math.min(0, ...all),
    floor = min < 0 ? Math.floor(min / 10) * 10 : 0;
  const x = (i: number) => 4 + (92 * i) / (dates.length - 1),
    y = (v: number) => (100 * (top - v)) / (top - floor);
  const ticks = Array.from({ length: 5 }, (_, i) => (i * top) / 4);
  return (
    <div className="rw-chart" role="group" aria-label={units}>
      <div className="rw-legend">
        {lines.map((l) => (
          <span key={l.label}>
            <i style={{ background: axis[l.color] }} />
            {l.label}
          </span>
        ))}
      </div>
      <div className="rw-plot">
        {ticks.map((v) => (
          <div key={v} className="rw-grid" style={{ top: y(v) + "%" }}>
            <span>
              {fmt(v)}
              {units === "%" ? "%" : ""}
            </span>
          </div>
        ))}
        {selected !== undefined && <div className="rw-selector" style={{ left: x(selected) + "%" }} />}
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          {lines.map((l) => (
            <path
              key={l.label}
              d={l.values
                .map((v, i) =>
                  v === null
                    ? ""
                    : (i === 0 || l.values[i - 1] === null ? "M" : "L") + x(i) + " " + y(v),
                )
                .join(" ")}
              fill="none"
              stroke={axis[l.color]}
              strokeWidth="2.6"
              vectorEffect="non-scaling-stroke"
              strokeDasharray={l.color === 2 ? "6 4" : undefined}
            />
          ))}
        </svg>
        {lines.map((l) =>
          l.values.map((v, i) =>
            v !== null ? (
              <span
                key={l.label + i}
                className={"rw-dot" + (selected === i ? " rw-picked" : "")}
                style={{
                  top: y(v) + "%",
                  left: x(i) + "%",
                  borderColor: axis[l.color],
                  background: l.unreliable?.[i] ? "var(--paper)" : axis[l.color],
                }}
              />
            ) : null,
          ),
        )}
        {dates.map((d, i) => (
          <div
            key={d}
            style={{ left: x(i) + "%", width: Math.min(8, 92 / (dates.length - 1)) + "%" }}
            className="rw-zone"
            data-edge={i < dates.length / 2 ? "left" : "right"}
          >
            {(dates.length < 9 || i % 5 === 0) && <span>{d}</span>}
            {pick && (
              <button
                aria-label={"Show " + d + (units === "%" ? " weeks" : "")}
                aria-pressed={selected === i}
                onClick={() => pick(i)}
              >
                <span>
                  {d}
                  {lines.map((l) => (
                    <small key={l.label}>
                      {l.label} ·{" "}
                      {l.values[i] === null ? "—" : fmt(l.values[i]!) + (units === "%" ? "%" : "")}
                    </small>
                  ))}
                </span>
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
function Waning({ v, interactive = false }: { v: string; interactive?: boolean }) {
  const [selected, pick] = useState<number>();
  const rows = products.map((p) => weeks.map((t) => eng(p, v, t)));
  return (
    <>
      <Chart
        limit={100}
        selected={selected}
        pick={interactive ? pick : undefined}
        units="%"
        dates={["2–4", "5–9", "10–14", "15–19", "20–24", "≥25"]}
        lines={rows.map((r, i) => ({
          label: labels[products[i]],
          color: i,
          values: r.map((e) => e.value),
        }))}
      />
      <small>
        Weeks after dose two · England · Andrews et al. · {v === "delta" ? "Delta" : "Omicron"} ·
        symptomatic disease
      </small>
      {selected !== undefined && (
        <p className="rw-choice">
          {rows[0][selected].window} ·{" "}
          {rows.map((r, i) => labels[products[i]] + " " + value(r[selected])).join(" · ")}
        </p>
      )}
    </>
  );
}
function Overview({ go }: Nav) {
  return (
    <>
      <section className="rw-hero">
        <div>
          <div className="vx-kicker">What changed after rollout?</div>
          <h2>Protection depended on the outcome and the timing.</h2>
          <p>
            The original case counts reproduce all three trial estimates. In England, protection against
            symptomatic Omicron declined after two doses. In an earlier French cohort aged 50 and over,
            all three vaccines were associated with fewer COVID-19 admissions.
          </p>
          <button onClick={() => go("trials")}>
            Compare the three vaccines <ArrowRight size={16} />
          </button>
        </div>
        <div className="rw-card">
          <h3>Symptomatic Omicron · estimated effectiveness</h3>
          <Waning v="omicron" interactive />
        </div>
      </section>
      <div className="rw-gridcards">
        {[
          [
            "Mortality audit",
            `${audit.booster.originalLower} → ${audit.booster.lower}`,
            "Months with lower COVID-19 mortality after dose three than in unvaccinated people, before and after the ONS correction.",
            "mortality",
          ],
          [
            "Myocarditis",
            `${byId["safety-en-m-m2"].value} vs ${byId["safety-en-m-before"].value}`,
            "Excess events per million males aged 13–39 after Moderna dose two vs a positive test before vaccination.",
            "safety",
          ],
          [
            "French cohort",
            fmt(index.france.az.gap[2]),
            "More matched pairs in the AstraZeneca admission totals than in the published age breakdown.",
            "findings",
          ],
        ].map(([area, num, text, tab], i) => (
          <button
            key={area}
            className={"rw-card rw-feature " + tone[i]}
            onClick={() => go(tab as Tab, i === 2 ? { id: "severe-fr-age-gap" } : {})}
          >
            <span className="vx-kicker">
              {area}
              <ArrowUpRight size={17} />
            </span>
            <strong>{num}</strong>
            <span>{text}</span>
          </button>
        ))}
      </div>
      <section className="rw-card">
        <Intro label="Audit priorities" title="Claims worth checking">
          The evidence identifies reporting problems and safety signals. It does not establish fabricated
          data or deliberate deception by a manufacturer.
        </Intro>
        <div className="rw-priorities">
          {focus.map((id) => (
            <LinkTo key={id} id={id} go={go} />
          ))}
        </div>
      </section>
    </>
  );
}

function Matrix({ heads, rows }: { heads: string[]; rows: ReactNode[][] }) {
  return (
    <div className="rw-table" tabIndex={0}>
      <table>
        <thead>
          <tr>
            {heads.map((s, i) => (
              <th key={i}>{s}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((v, j) =>
                j ? (
                  <td key={j}>{v}</td>
                ) : (
                  <th key={j} scope="row">
                    {v}
                  </th>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function TrialTable() {
  return (
    <>
      <Matrix
        heads={["Dose two", "2020 trials", "Delta · 2–4 wk", "Omicron · 2–4 wk", "Omicron · ≥25 wk"]}
        rows={index.trials.map((t) => [
          labels[t.product],
          <span key="trial" className="rw-stat">
            <b>{percent(t.calc.reported)}</b>
            <small>
              {t.low} to {t.high}
            </small>
          </span>,
          ...[
            eng(t.product, "delta", 2),
            eng(t.product, "omicron", 2),
            eng(t.product, "omicron", 25),
          ].map((e) => <Stats key={e.id} e={e} />),
        ])}
      />
      <p>
        Each column compares vaccinated people with its own control group. The trials used different
        follow-up periods and definitions. The England study compared symptomatic PCR testers aged 18+ in
        November 2021 – January 2022. These percentages do not measure transmission, death or individual
        immunity.
      </p>
      <small>
        95% confidence intervals except Pfizer trial (95% credible interval) and Oxford trial (95.8% CI).
        A negative estimate indicates higher fitted odds, with possible confounding.
      </small>
      <Refs refs={[{ id: "effectiveness-andrews", at: "Table 3, dose two · pp. 10–11", page: 10 }]} />
    </>
  );
}
function TrialDetail({ product, portable }: { product: Product; portable: boolean }) {
  const t = index.trials.find((t) => t.product === product)!;
  const {
    cases: [v, c],
    base: [a, b],
  } = t.calc;
  return (
    <div className="rw-trial">
      <h3>
        {labels[product]} · {t.window}
      </h3>
      <p>
        {fmt(v)} cases over {fmt(a)} vs {fmt(c)} over {fmt(b)}{" "}
        {product === "az" ? "person-days" : "person-years"}, vaccinated first. The crude rate calculation
        gives <b>{(100 * (1 - v / a / (c / b))).toFixed(2)}%</b>. The reported estimate was{" "}
        {t.calc.reported}% ({t.level} {t.low} to {t.high}).
      </p>
      <p>{t.warningText}</p>
      {!portable && (
        <div className="rw-refs">
          <a href={"?view=vaccines&entry=" + t.id}>
            Phase 1 calculation <ArrowRight size={14} />
          </a>
          <a href={"?view=vaccines&entry=" + t.warning}>
            Safety record <ArrowRight size={14} />
          </a>
        </div>
      )}
      <Refs refs={[t.refs[0], ...t.safetyRefs.filter((r) => r.id !== "az-ema-tts" || r.page === 104)]} />
    </div>
  );
}
function French() {
  return (
    <>
      <Intro label="France · adults ≥50" title="Hospital admissions and deaths in hospital">
        From 14 days after dose two, through 20 August 2021. Vaccinated group first, then matched
        controls. Counts per 100,000 enrolled below are crude proportions during observed follow-up.
        Adjusted effectiveness uses time-to-event models.
      </Intro>
      <Matrix
        heads={[
          "First product",
          "Outcome",
          "Per group",
          "Events",
          "Per 100,000",
          "Adjusted VE · 95% CI",
        ]}
        rows={products.flatMap((p) =>
          (["admit", "death"] as const).map((k) => {
            const [v, c, n] = index.france[p][k];
            return [
              labels[p],
              k === "admit" ? "Admission" : "Death in hospital",
              fmt(n),
              fmt(v) + " vs " + fmt(c),
              fmt((v * 1e5) / n) + " vs " + fmt((c * 1e5) / n),
              <Stats key={k} e={byId["severe-fr-" + k + "-" + p]} />,
            ];
          }),
        )}
      />
      <p>
        COVID-19 admissions include primary or secondary diagnosis. Deaths are COVID-19 deaths in
        hospital. Median follow-up was about 43 to 64 days, depending on product. Matched observation
        stopped if controls were vaccinated. Different follow-up times and risk profiles preclude product
        ranking.
      </p>
      <p className="rw-note">
        An estimated 71–80% reduction in admissions during the first week after dose one suggests that
        who was well enough to receive a vaccine mattered. Residual selection could inflate later
        estimates.
      </p>
      <Refs
        refs={[
          { id: "severe-fr", at: "Tables 2 and 3", page: 8 },
          { id: "severe-fr-supp", at: "Table 7 · age groups", page: 17 },
        ]}
      />
    </>
  );
}
function Trials({ q, go, set, portable }: Nav & { portable: boolean }) {
  const product = products.find((p) => p === q.product) ?? "pfizer";
  const v = q.variant === "delta" ? "delta" : "omicron";
  return (
    <>
      <section className="rw-card">
        <Intro
          label="Randomized trials and later observational data"
          title="Symptomatic COVID-19 after two doses"
        >
          The same outcome can change with the variant, prior immunity and the time elapsed since
          vaccination. Read across each row as separate study estimates.
        </Intro>
        <TrialTable />
        <div className="rw-filters">
          <Select
            label="Trial record"
            current={product}
            change={(product) => set({ product })}
            options={Object.fromEntries(products.map((p) => [p, labels[p]]))}
          />
        </div>
        <TrialDetail product={product} portable={portable} />
      </section>
      <section className="rw-card">
        <div className="rw-between">
          <Intro label="England · symptomatic illness" title="How protection changed over time" />
          <Select
            label="Variant"
            options={{ omicron: "Omicron", delta: "Delta" }}
            current={v}
            change={(variant) => set({ variant })}
          />
        </div>
        <Waning v={v} interactive />
        <Matrix
          heads={["Weeks", ...products.map((p) => labels[p])]}
          rows={weeks.map((t) => [
            eng("pfizer", v, t).window,
            ...products.map((p) => <Stats key={p} e={eng(p, v, t)} />),
          ])}
        />
        <p>
          Point estimates and 95% confidence intervals. The groups at different times since vaccination
          can differ in age, calendar date, testing behavior and prior infection. The estimates describe
          the original vaccine schedules.
        </p>
        <LinkTo go={go} id="effectiveness-boosters" />
        <LinkTo go={go} id="effectiveness-delta-rows" />
      </section>
      <section className="rw-card">
        <Intro label="Qatar · symptomatic BA.2" title="What difference did prior infection make?">
          Relative to unvaccinated people without recorded previous infection. The two analyses share a
          registry and use separate matched groups. Exposure timing differs, especially between dose two
          and three.
        </Intro>
        <Matrix
          heads={["Analysis", "Prior only", "Two doses", "Two + prior", "Three doses", "Three + prior"]}
          rows={products
            .slice(0, 2)
            .map((p) => [
              labels[p],
              ...["0-prior", "2", "2-prior", "3", "3-prior"].map((k) => (
                <Stats key={k} e={byId["effectiveness-qa-" + p + "-" + k]} />
              )),
            ])}
        />
        <LinkTo go={go} id="effectiveness-hybrid" />
        <LinkTo go={go} id="pcr-endpoints" />
        <LinkTo go={go} id="effectiveness-moderna-model" />
      </section>
      <section className="rw-card">
        <French />
        <LinkTo go={go} id="severe-fr-age-gap" />
        <LinkTo go={go} id="severe-uk-severity" />
      </section>
    </>
  );
}
function SafetyFigure() {
  const ids = ["safety-en-m-p2", "safety-en-m-m2", "safety-en-m-a2", "safety-en-m-before"];
  return (
    <>
      <Intro label="England · males aged 13–39" title="Myocarditis in the 28 days after exposure">
        Estimated excess hospital admissions or deaths per million people on days 1–28. Each exposure is
        compared with baseline time within the same people. Lines show 95% confidence intervals.
      </Intro>
      <div className="rw-bars">
        {ids.map((k, i) => {
          const e = byId[k];
          return (
            <div key={k}>
              <span>{i === 3 ? "Positive test before vaccination" : name(e) + " · dose 2"}</span>
              <div className="rw-track">
                <span style={{ width: e.value + "%", background: i === 3 ? axis[2] : axis[0] }} />
                <i style={{ left: e.low + "%", width: e.high! - e.low! + "%" }} />
              </div>
              <Stats e={e} />
            </div>
          );
        })}
      </div>
      <p>
        For males aged 13–39, the Moderna dose-two estimate exceeded the pre-vaccination positive-test
        estimate. For females of the same age the estimates were 7 and 8. Among everyone aged 13 and over
        they were 34 and 35. The absolute estimates differ across populations.
      </p>
      <p className="rw-note">
        The test group consists of people who later received a vaccine. Testing can miss infections.
        These comparisons describe one outcome per exposure and omit the likelihood of infection, other
        harms and benefits, and repeated exposures.
      </p>
      <Refs
        refs={byId[ids[0]].refs
          .slice(1)
          .concat([{ id: "safety-patone-t4", at: "Table 4 · age and sex strata" }])}
      />
    </>
  );
}
function Clots() {
  return (
    <>
      <Intro label="England · age ≥16 · days 8–28" title="Clotting and low platelets">
        Estimated excess admissions or deaths per million after a first AstraZeneca dose or a positive
        test. Both use within-person baseline time, with 95% confidence intervals.
      </Intro>
      <Matrix
        heads={["Outcome", "AstraZeneca · dose 1", "Positive test"]}
        rows={["plt", "vte", "cvst"].map((k) => [
          byId["safety-" + k + "-a-ex"].outcome,
          ...["a", "i"].map((p) => <Stats key={p} e={byId["safety-" + k + "-" + p + "-ex"]} />),
        ])}
      />
      <p>
        Separate platelet and clot diagnoses cannot establish thrombosis with thrombocytopenia syndrome
        (TTS). Cerebral venous sinus thrombosis overlaps the broader clot category. Do not add these
        outcomes. The analysis omits days 0–7 and has no Moderna arm.
      </p>
      <Refs
        refs={[
          { id: "safety-cox-suppl", at: "Table 8 · excess per 10 million divided by ten", page: 37 },
          { id: "az-ema-tts", at: "Regulatory assessment of TTS", page: 104 },
        ]}
      />
    </>
  );
}
function Safety({ go }: Nav) {
  return (
    <>
      <section className="rw-card">
        <SafetyFigure />
        <LinkTo go={go} id="safety-age-sex" />
        <LinkTo go={go} id="safety-replication" />
      </section>
      <section className="rw-card">
        <Clots />
        <LinkTo go={go} id="safety-thrombosis" />
        <LinkTo go={go} id="safety-sensitivity" />
      </section>
      <section className="rw-card">
        <Intro label="Sensitivity analysis" title="The Pfizer stroke estimate depends on the baseline">
          {byFinding["safety-sensitivity"].evidence}
        </Intro>
        <Rows rows={byFinding["safety-sensitivity"].estimateIds.map((k) => byId[k])} />
      </section>
    </>
  );
}

const ageBands = ["All", "18-39", "40-49", "50-59", "60-69", "70-79", "80-89", "90+"];
const sexes = ["Both", "Female", "Male"];
const causeLabels: Record<string, string> = {
  covid: "Involving COVID-19",
  all: "All causes",
  other: "Other causes",
};
function mortalityParams(q: Params) {
  const age = ageBands.includes(q.age) ? q.age : "All",
    sex = sexes.includes(q.sex) ? q.sex : "Both";
  const valid = (c: string, d: string) => !!getSeries(sex, age, c, d);
  const cause = valid(q.cause, "none") ? q.cause : "covid";
  const dose = q.dose !== "none" && valid(cause, q.dose) ? q.dose : "3plus";
  const month = ons.months.includes(q.month) ? q.month : defaultMonth;
  return { age, sex, cause, dose, month };
}
function Mortality({ go, q, set }: Nav) {
  const { age, sex, cause, dose, month } = mortalityParams(q);
  const change = (patch: Params) => set(mortalityParams({ ...q, ...patch }));
  const table = 1 + Number(age !== "All") + 2 * Number(sex !== "Both");
  const target = getSeries(sex, age, cause, dose),
    baseline = getSeries(sex, age, cause, "none");
  const i = ons.months.indexOf(month),
    r = target[i],
    b = baseline[i],
    old = original(r);
  const changed = target.some((x) => x[3] !== original(x)[3]);
  const label = (n: number | null) => (n === null ? "—" : fmt(n));
  const row = (s: string, c: typeof r) => [
    s,
    typeof c[1] === "number" ? fmt(c[1]) : c[1],
    fmt(c[2]),
    label(crude(c)),
    label(c[3]) + (c[6] ? " *" : ""),
    c[3] === null ? "—" : label(c[4]) + " to " + label(c[5]),
    c[0],
  ];
  const measured = target.filter((x, j) => x[3] !== null && baseline[j][3] !== null);
  const lower = target.filter(
    (x, j) => x[3] !== null && baseline[j][3] !== null && x[3] < baseline[j][3]!,
  ).length;
  const series = (a: typeof target, label: string, color: number): Line => ({
    values: a.map((x) => x[3]),
    unreliable: a.map((x) => !!x[6]),
    label,
    color,
  });
  const doses: Record<string, string> = ons.doses;
  const options = Object.fromEntries(
    Object.entries(doses).filter(([d]) => d !== "none" && getSeries(sex, age, cause, d)),
  );
  const filtered = Object.fromEntries(
    Object.entries(causeLabels).filter(([c]) => getSeries(sex, age, c, "none")),
  );
  const available = measured.length > 0;
  return (
    <>
      <section className="rw-card rw-mortality">
        <Intro label="England · April 2021 – May 2023" title="Deaths by vaccination status">
          Age-standardised deaths per 100,000 person-years. These are monthly rates expressed on an
          annual scale. The ONS data combine brands and cannot measure individual vaccine effectiveness.
        </Intro>
        <div className="rw-filters">
          <Select
            label="Cause of death"
            options={filtered}
            current={cause}
            change={(cause) => change({ cause })}
          />
          <Select
            label="Age group"
            options={{ ...choices(ageBands), All: "All · 10+" }}
            current={age}
            change={(age) => change({ age })}
          />
          <Select label="Sex" options={choices(sexes)} current={sex} change={(sex) => change({ sex })} />
          <Select
            label="Vaccination status"
            options={options}
            current={dose}
            change={(dose) => change({ dose })}
          />
        </div>
        <div className="rw-between">
          <b>
            {available
              ? `Lower than unvaccinated in ${lower} of ${measured.length} comparable months`
              : "No comparable monthly rates"}
          </b>
          <button
            className="rw-link"
            onClick={() =>
              set({ age: "All", sex: "Both", cause: "covid", dose: "3plus", month: defaultMonth })
            }
          >
            Reset comparison
          </button>
        </div>
        <Chart
          dates={ons.months.map(monthName)}
          selected={i}
          units="Age-standardised mortality per 100,000 person-years"
          pick={(j) => change({ month: ons.months[j] })}
          lines={[
            series(baseline, "Unvaccinated", 1),
            series(target, "Selected · corrected", 0),
            ...(changed ? [series(target.map(original), "Selected · original", 2)] : []),
          ]}
        />
        <small>
          Gaps indicate unavailable rates. Open dots indicate unreliable rates. The count above includes
          flagged estimates. Choose a month to inspect both files.
        </small>
        <div className="rw-between">
          <Select
            label="Inspect month"
            current={month}
            options={Object.fromEntries(ons.months.map((m) => [m, monthName(m)]))}
            change={(month) => change({ month })}
          />
          <small>
            ONS Table {table} · {doses[dose]} · {causeLabels[cause]}
          </small>
        </div>
        <div aria-live="polite">
          <Matrix
            heads={[
              "Status",
              "Deaths",
              "Person-years",
              "Crude rate",
              "Age-standardised",
              "95% CI",
              "Row",
            ]}
            rows={[
              row("Unvaccinated", b),
              row("Selected · corrected", r),
              row("Selected · original", old),
            ]}
          />
          <p className="rw-note">
            {r[7]
              ? `For ${monthName(month)} the selected group’s person-time changed from ${fmt(old[2])} to ${fmt(r[2])} person-years. Its reported death count stayed the same.`
              : "This selected row did not change across releases."}{" "}
            {r[6] || b[6] || old[6] ? "* ONS marks this estimate as unreliable. " : ""}
            {r[3] === null || b[3] === null ? "A dash marks an unavailable result. " : ""}Crude rate =
            deaths ÷ displayed person-years × 100,000. The age-standardised rate uses a reference
            population. Its interval does not apply to the crude rate.
          </p>
        </div>
        <small>
          Some ages and statuses have fewer published breakdowns. ONS combines later second-dose groups
          in age bands, omits ever-vaccinated there and omits other causes when both age band and sex are
          selected. Unavailable selections reset to a published category.
        </small>
        <Refs
          refs={[
            { id: "ons.xlsx", at: "Table " + table + ", rows " + b[0] + " and " + r[0] },
            { id: "ons-v1.xlsx", at: "Original Table " + table + ", row " + old[0] },
            ...onsRefs.slice(0, 1),
          ]}
        />
      </section>
      <section className="rw-card">
        <Correction />
        <div className="rw-priorities">
          {findings
            .filter((f) => f.month)
            .map((f) => (
              <LinkTo key={f.id} id={f.id} go={go} />
            ))}
        </div>
      </section>
      <section className="rw-card">
        <MethodsONS />
      </section>
    </>
  );
}
function Correction() {
  const months = audit.booster.exceptions;
  return (
    <>
      <Intro label="ONS revision · 29 August 2023" title="Three exceptions to the monthly claim">
        The third-dose group (≥21 days) had lower COVID-19 mortality than unvaccinated people in 20 of 20
        assessable months in the original file. After the correction it was 17 of 20. The published
        wording still says every month.
      </Intro>
      <Matrix
        heads={["Month", "Original third dose", "Corrected third dose", "Unvaccinated"]}
        rows={months.map((m) => {
          const i = ons.months.indexOf(m),
            r = getSeries("Both", "All", "covid", "3plus")[i],
            b = getSeries("Both", "All", "covid", "none")[i];
          return [
            monthName(m),
            ...[original(r), r, b].map((x, j) => (
              <span key={j} className="rw-stat">
                <b>{x[3]}</b>
                <small>
                  {x[4]} to {x[5]}
                </small>
              </span>
            )),
          ];
        })}
      />
      <p>
        Age-standardised rates per 100,000 person-years, with 95% confidence intervals. Only November has
        non-overlapping intervals. This checks the published third-dose category. Later doses are
        separate. A pooled rate would require the underlying age-specific data.
      </p>
      <Refs refs={onsRefs} />
    </>
  );
}
function MethodsONS() {
  return (
    <>
      <Intro label="Population audit" title="Whose deaths count?">
        The 2021 Census cohort linked to NHS records covered about 92% of England. Follow-up began on 1
        April 2021 for people alive then. Deaths through 31 May 2023 were registered by 10 July 2023.
        Registration lag affects recent months.
      </Intro>
      <p>
        <b>Record changes.</b> ONS describes 103,142 people with duplicate or inconsistent dose histories
        among those excluded. It added 1,484 vaccination entries for linked people whose records arrived
        after death. These are record-linkage decisions. The tables cannot tell us how they affected a
        specific brand.
      </p>
      <p>
        <b>Definitions.</b> COVID-19 means U07.1 or U07.2 anywhere on the death certificate. People
        contribute time to successive dose groups. ONS uses the 2013 European Standard Population. Ages
        are taken at the start of each month. Table 5 includes registrations outside the linked cohort
        and was excluded because its counts lack matching exposure time.
      </p>
      <p>
        <b>Version checks.</b> Matched {fmt(audit.rows)} rows across Tables 1–4 by month, age, sex,
        status and cause. Person-time changed on {fmt(audit.exposureChanged)} rows, published rates on{" "}
        {fmt(audit.rateChanged)}, death counts on {audit.deathsChanged}. These rows overlap and must
        never be treated as independent cohorts.
      </p>
      <p>
        <b>Reconciliation.</b> All {audit.deathTotals} total death checks and {audit.doseTotals}{" "}
        ever-vaccinated sums in Table 1 agree. Rounding left at most {audit.maxPersonYearsGap}{" "}
        person-years’ difference. In the revised tables {fmt(audit.unavailable)} rates are unavailable
        and {fmt(audit.unreliable)} flagged unreliable. We preserve suppressed counts as printed and
        never divide by zero.
      </p>
      <p>
        <b>Limits.</b> Frailty, deferral during illness, eligibility for boosters, infection history,
        deprivation and changing group sizes can alter rates after age adjustment. Counts, crude rates
        and age-standardised rates answer different questions. We reproduce the published standardised
        rates and calculate crude rates independently.
      </p>
      <Refs refs={[{ id: "ons.xlsx", at: "Notes and Tables 1–4" }, ...onsRefs]} />
    </>
  );
}

function Methods() {
  return (
    <>
      <Intro label="Methods & scope" title="How to read this review">
        This is a targeted historical comparison of original primary series and early boosters. The ten
        observational studies use data from 2020–22. England’s mortality series runs through May 2023.
        Results cannot be extrapolated to later variants, formulations or current personal
        recommendations.
      </Intro>
      <p>
        <b>Selection.</b> We chose studies with accessible primary tables, timing, named vaccines or a
        specified infection comparison. The review includes some manufacturer-funded evidence and is not
        an exhaustive systematic review. The collection does not cover every outcome, country, age,
        long-term effect or current formulation. No individual patient records were used in this phase.
      </p>
      <p>
        <b>Methods.</b> We transcribed point estimates and intervals, checked table consistency and
        linked rows to their sources. The crude trial check is 100 × (1 − vaccine event rate ÷ control
        rate). Adjusted effectiveness uses 100 × (1 − an odds or hazard ratio), depending on the study.
        An IRR of one indicates equal rates. An excess of zero indicates no additional events relative to
        the study baseline. Intervals quantify sampling uncertainty under each model, without capturing
        all bias.
      </p>
      <p>
        <b>Independent calculations.</b> We recomputed trial rate ratios, French crude event proportions
        and subgroup totals, compared both ONS workbooks and recalculated person-time checks.
        Study-specific adjusted models and ONS age standardisation are published estimates. We lack the
        records to independently refit them. The estimates are linked observations, not independent
        votes. English and Qatari populations recur across studies.
      </p>
      <p>
        <b>Comparability.</b> Test-negative designs condition on seeking a test. Registry cohorts depend
        on matching, coding and censoring. Within-person analyses control fixed characteristics but
        remain vulnerable to timing effects. Infection, symptomatic illness, admission and death are
        distinct endpoints. Infection and vaccination can occur in the same person. Excess events per
        positive test cannot be subtracted from events per vaccine dose to calculate net benefit.
      </p>
      <p>
        <b>Integrity.</b> A discrepancy identifies a question for the source owner. Reporting omissions,
        revisions and sensitivity to modeling are different from fabrication. Establishing deliberate
        deception would require further evidence such as dated code, source records and the adjudication
        trail.
      </p>
    </>
  );
}
function SourceList() {
  return (
    <>
      <h3>Source inventory · {index.sources.length} files</h3>
      <p>
        Links lead to public sources. Fingerprints identify the archived copies, including supplements
        and both ONS releases. Seven records carry over from the trial audit.
      </p>
      {index.sources.map((s) => (
        <div key={s.id} className="rw-source">
          <a target="_blank" rel="noreferrer" href={s.url}>
            {s.title} <ArrowUpRight size={14} />
          </a>
          <small>
            {s.issuer} · {s.date} · {s.file} · {fmt(s.bytes)} bytes
          </small>
          <code>SHA-256 {s.sha256}</code>
        </div>
      ))}
    </>
  );
}
const PrintReport = memo(function PrintReport() {
  return (
    <div className="vx-print rw-print">
      <div className="vx-kicker">COVID Lens · Phase 2 · {titleDate}</div>
      <h1>Real-world vaccine outcomes</h1>
      <p className="rw-lede">Pfizer / BioNTech, Moderna and AstraZeneca · Original schedules</p>
      <h2>What did the rollout show?</h2>
      <p>
        The trial counts reproduce the symptomatic efficacy estimates within rounding. In England, the
        observed protection against symptomatic Omicron declined over time. In France, adults aged 50 and
        over had fewer COVID-19 admissions and in-hospital deaths after two doses than matched controls
        during an earlier period.
      </p>
      <Waning v="omicron" />
      <h3>Safety signals vary by subgroup</h3>
      <p>
        For males aged 13–39, England’s estimated excess myocarditis admissions or deaths per million
        were 97 after Moderna dose two and 16 after a positive test before vaccination. This contrast
        does not measure overall benefit or harm.
      </p>
      <h3>The published record needs clarification</h3>
      <p>
        Three monthly exceptions emerged after ONS corrected person-time. A French age table omits a
        breakdown for 29,584 AstraZeneca pairs. A Pfizer first-dose comparison has conflicting case
        counts. The records do not establish fabrication or intent.
      </p>
      <p className="rw-note">
        {report.counts.studies} observational studies · {estimates.length} estimates · {fmt(audit.rows)}{" "}
        mortality rows · {findings.length} findings. The appendix contains the estimates and their
        sources. The interactive report includes both releases of the monthly tables.
      </p>
      <section className="vx-chapter">
        <Intro label="01 · Trials and rollout" title="Symptomatic COVID-19 after two doses" />
        <TrialTable />
        {products.map((product) => (
          <TrialDetail key={product} product={product} portable />
        ))}
      </section>
      <section className="vx-chapter">
        <French />
        <h3>Age breakdown check</h3>
        <Matrix
          heads={["Product", "All pairs", "Pairs by age", "Gap", "Unallocated events"]}
          rows={products.map((p) => {
            const s = index.france[p];
            return [
              labels[p],
              fmt(s.admit[2]),
              fmt(s.ageSum[2]),
              fmt(s.gap[2]),
              s.gap[0] + " vs " + s.gap[1],
            ];
          })}
        />
        <p>The missing breakdown cannot establish an exclusion from the overall analysis.</p>
      </section>
      <section className="vx-chapter">
        <SafetyFigure />
        <Clots />
      </section>
      <section className="vx-chapter">
        <Correction />
        <MethodsONS />
      </section>
      <section className="vx-chapter">
        <Methods />
      </section>
      <section className="vx-chapter">
        <div className="vx-kicker">Evidence review · {findings.length} findings</div>
        {firstFindings.map((f, i) => (
          <div key={f.id} className="rw-print-finding">
            <h2>
              {i + 1}. {f.title}
            </h2>
            <FindingText f={f} />
          </div>
        ))}
      </section>
      <section className="vx-chapter">
        <Intro label="Appendix A" title="Study estimates">
          All intervals are 95% confidence intervals. VE denotes effectiveness, IRR denotes an incidence
          rate ratio. Each row retains the original study population and exposure window.
        </Intro>
        {estimates.map((e, i) => (
          <div key={e.id} className="rw-print-row">
            <h3>
              {i + 1}. {name(e)} · {e.outcome} · {e.dose} · {e.window}
            </h3>
            <b>
              {e.measure} {value(e)} ({interval(e)})
            </b>
            <Evidence e={e} />
          </div>
        ))}
      </section>
      <section className="vx-chapter">
        <div className="vx-kicker">Appendix B</div>
        <SourceList />
      </section>
    </div>
  );
});
function read() {
  return Object.fromEntries(new URLSearchParams(location.search));
}
export default function OutcomeReport({ portable = false }: { portable?: boolean }) {
  const [q, setQ] = useState<Params>({});
  useEffect(() => {
    const update = () => setQ(read());
    update();
    window.addEventListener("popstate", update);
    return () => window.removeEventListener("popstate", update);
  }, []);
  const tab = Object.hasOwn(tabs, q.section) ? (q.section as Tab) : "overview";
  function change(section: Tab, params: Params, push: boolean) {
    const next = { ...params, view: "outcomes", section };
    const query = new URLSearchParams(Object.entries(next).filter(([, v]) => !!v));
    const target = "?" + query;
    if (push) history.pushState(null, "", target);
    else history.replaceState(null, "", target);
    setQ(next);
    if (push) window.scrollTo(0, 0);
  }
  const nav: Nav = {
    q,
    go: (s, p = {}) => change(s, p, true),
    set: (p) => change(tab, { ...q, ...p }, false),
  };
  return (
    <div className="vx rw">
      <div className="vx-screen">
        <div className="vx-heading">
          <div>
            <div className="vx-kicker">
              Population evidence <span />
              {titleDate}
            </div>
            <h1>Real-world vaccine outcomes</h1>
            <small>
              {report.counts.studies} studies · {estimates.length} estimates · {fmt(audit.rows)}{" "}
              mortality rows · {findings.length} findings
            </small>
          </div>
          <div className="vx-actions">
            <button onClick={saveData}>
              <ArrowDownToLine size={16} />
              Evidence JSON
            </button>
            {portable ? (
              <button onClick={() => window.print()}>
                <Printer size={16} />
                Print full report
              </button>
            ) : (
              <a
                className="vx-pdf"
                href="/static/real-world-outcomes.pdf"
                download="Real-world-outcomes.pdf"
              >
                <FileText size={16} />
                Download PDF
              </a>
            )}
          </div>
        </div>
        <div className="vx-tabs" role="group" aria-label="Population evidence sections">
          {(Object.keys(tabs) as Tab[]).map((k) => (
            <button key={k} aria-pressed={tab === k} onClick={() => nav.go(k)}>
              {tabs[k]}
            </button>
          ))}
        </div>
        {tab === "overview" ? (
          <Overview {...nav} />
        ) : tab === "trials" ? (
          <Trials {...nav} portable={portable} />
        ) : tab === "mortality" ? (
          <Mortality {...nav} />
        ) : tab === "safety" ? (
          <Safety {...nav} />
        ) : tab === "findings" ? (
          <Findings {...nav} />
        ) : tab === "estimates" ? (
          <Estimates {...nav} />
        ) : (
          <>
            <section className="rw-card">
              <Methods />
            </section>
            <section className="rw-card">
              <MethodsONS />
            </section>
            <section className="rw-card">
              <SourceList />
            </section>
          </>
        )}
        <div className="rw-footer">
          <Scale size={17} />
          Historical evidence through May 2023 · Original schedules · No pooled benefit–risk score
          <button onClick={() => nav.go("sources")}>
            <BookOpen size={15} />
            Review methods
          </button>
        </div>
      </div>
      <PrintReport />
    </div>
  );
}
