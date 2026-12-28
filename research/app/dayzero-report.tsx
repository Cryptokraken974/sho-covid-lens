"use client";
import { useEffect, useState, memo, type ReactNode } from "react";
import { ArrowDownToLine, ArrowRight, ArrowUpRight, FileText, Printer, Search } from "lucide-react";
import {
  trials,
  daily,
  weekly,
  sensitivity,
  preRollout,
  sections,
  sources,
  source,
  trialRate,
  popRate,
  interval,
  num,
  count,
  downloadEvidence,
  type TrialRow,
  type PopRow,
  type Population,
  type Estimate,
  type Ref,
  type Section,
} from "./dayzero";
import Authors from "./authors-report";
import Causes from "./causes-report";
import Ade from "./ade-report";
import Dcci from "./dcci-report";
import Older from "./older-report";
import Print from "./dayzero-print";
const FullPrint = memo(Print);
const tabs = {
  trials: "Placebo trials",
  daily: "Exact dates",
  weekly: "Prior infection",
  older: "Ages 77–101",
  dcci: "DCCI audit",
  timing: "First 14 days",
  ade: "ADE & safety",
  causes: "Causes of death",
  authors: "Ioannidis & Raoult",
  germany: "Germany",
  revisions: "Other revisions",
  sources: "Methods & data",
};
type Tab = keyof typeof tabs;
type Q = Record<string, string>;
type Nav = { q: Q; set: (patch: Q) => void; go: (tab: Tab, patch?: Q) => void };
function valid(value: string, options: string[], fallback = options[0]) {
  return options.includes(value) ? value : fallback;
}
function keys(obj: Record<string, string>) {
  return Object.keys(obj);
}
function Select({
  label,
  options,
  value,
  change,
  names = {},
}: {
  label: string;
  options: string[];
  value: string;
  change: (k: string) => void;
  names?: Record<string, string>;
}) {
  return (
    <label className="rw-field">
      {label}
      <select aria-label={label} value={value} onChange={(e) => change(e.target.value)}>
        {options.map((k) => (
          <option key={k} value={k}>
            {names[k] ?? k}
          </option>
        ))}
      </select>
    </label>
  );
}
function Intro({ label, title, children }: { label: string; title: string; children?: ReactNode }) {
  return (
    <div className="rw-intro">
      <div className="vx-kicker">{label}</div>
      <h2>{title}</h2>
      {children && <p>{children}</p>}
    </div>
  );
}
function Refs({ refs }: { refs: Ref[] }) {
  return (
    <div className="rw-refs">
      {refs.map((r, i) => (
        <a key={i} href={source(r.id).url} target="_blank" rel="noreferrer">
          <ArrowUpRight size={14} />
          {source(r.id).issuer.split(" · ")[0]} · {r.at}
        </a>
      ))}
    </div>
  );
}
function Table({
  headers,
  children,
  caption,
}: {
  headers: string[];
  children: ReactNode;
  caption: string;
}) {
  return (
    <div className="rw-table" tabIndex={0} role="region" aria-label={caption}>
      <table aria-label={caption}>
        <thead>
          <tr>
            {headers.map((h) => (
              <th key={h} scope="col">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

type Props = { nav: Nav };

const all = "All",
  healthy = "None recorded";
function unique<T>(xs: T[], key: keyof T) {
  return Array.from(new Set(xs.map((x) => String(x[key]))));
}
function pick(nav: Nav, key: string, label: string, options: string[], value: string, names: Q = {}) {
  return (
    <Select
      label={label}
      options={options}
      value={value}
      names={names}
      change={(v) => nav.set({ [key]: v })}
    />
  );
}
function go(nav: Nav, tab: Tab, text: string, params: Q = {}) {
  return (
    <button className="ft-link" onClick={() => nav.go(tab, params)}>
      {text}
      <ArrowRight size={14} />
    </button>
  );
}
function Result({ e }: { e: Estimate }) {
  return (
    <>
      <b>{e.value === null ? (e.low !== null ? "Unbounded" : "—") : num(e.value, 3)}</b>
      <small>{interval(e)}</small>
    </>
  );
}
function numeric(r: number | null) {
  return r === null ? "—" : num(r, 3);
}
function rate(d: number, t: number, week = false) {
  return t ? numeric((d * (week ? 365250 / 7 : 365250)) / t) : "—";
}
function Count({ d, t, n, week = false }: { d: number; t: number; n?: number; week?: boolean }) {
  return (
    <>
      <b>
        {count(d)}
        {n != null && " / " + count(n)}
      </b>
      <small>
        {count(t)} {week ? "person-weeks" : "person-days"}
      </small>
    </>
  );
}
function viz(e: Estimate) {
  const position = (n: number) =>
    Math.min(100, Math.max(0, 50 + (Math.log2(Math.max(0.125, n)) * 100) / 6));
  return (
    <div className="dz-rail" aria-hidden="true">
      {e.low != null && (
        <span style={{ left: position(e.low) + "%", right: 100 - position(e.high ?? 8) + "%" }} />
      )}
      {e.value != null && <i style={{ left: position(e.value) + "%" }} />}
    </div>
  );
}
function Missing() {
  return (
    <p className="rw-note">
      No publishable estimate for this selection. A missing comparison does not imply zero deaths.
    </p>
  );
}
const trialWindows = [
  "Blinded",
  "0",
  "1–6",
  "0–6",
  "7–13",
  "0–13",
  "14–27",
  "0–27",
  "28+",
  "2020",
  "2021",
];
function TrialGrid({ entries, title }: { entries: [string, TrialRow | undefined][]; title: string }) {
  return (
    <Table
      caption={title}
      headers={[
        title,
        "Vaccine deaths / N",
        "Placebo deaths / N",
        "Rates per 1,000 PY",
        "Rate ratio · 95% CI",
      ]}
    >
      {entries.map(([key, r]) => (
        <tr key={key}>
          <th>{key}</th>
          {r ? (
            <>
              <td>
                <Count d={r.vDeaths} t={r.vDays} n={r.vN} />
              </td>
              <td>
                <Count d={r.cDeaths} t={r.cDays} n={r.cN} />
              </td>
              <td>
                {rate(r.vDeaths, r.vDays)} vs {rate(r.cDeaths, r.cDays)}
              </td>
              <td>
                <Result e={trialRate(r)} />
              </td>
            </>
          ) : (
            <td colSpan={4}>Unavailable or fewer than 100 per arm</td>
          )}
        </tr>
      ))}
    </Table>
  );
}
function Trials({ nav }: Props) {
  const { q } = nav;
  const ageList = unique(trials[0].rows, "age");
  const age = valid(q.age, ageList),
    sex = valid(q.sex, [all, "Male", "Female"]),
    prior = valid(q.prior, [all, "Baseline negative", "Baseline positive", "Unknown"]),
    health = valid(q.health, [healthy, all]),
    win = valid(q.window, trialWindows);
  const find = (r: TrialRow) =>
    r.group === "Main" && r.health === health && r.age === age && r.sex === sex && r.prior === prior;
  const pairs = trials.map(
    (c) =>
      [c.product, c.rows.find((r) => find(r) && r.window === win)] as [string, TrialRow | undefined],
  );
  const product = valid(q.product, ["Pfizer", "Moderna"]),
    cohort = trials.find((x) => x.product === product)!;
  return (
    <>
      <div className="cp-controls">
        {pick(nav, "health", "Health screen", [healthy, all], health, {
          [healthy]: "No flagged conditions",
          All: "All participants",
        })}
        {pick(nav, "age", "Age at entry", ageList, age)}
        {pick(nav, "sex", "Sex", [all, "Female", "Male"], sex)}
        {pick(
          nav,
          "prior",
          "Prior infection test",
          [all, "Baseline negative", "Baseline positive", "Unknown"],
          prior,
        )}
        {pick(nav, "window", "Follow-up", trialWindows, win, {
          Blinded: "Full blinded period",
          "2020": "Calendar 2020",
          "2021": "Calendar 2021",
          "0": "Injection day",
        })}
      </div>
      <div className="ft-hero dz-hero">
        <div>
          <div className="vx-kicker">Independent analysis · randomized arms</div>
          <h2>Deaths from the first injection</h2>
          <p>
            {health === healthy
              ? "Both trial screens exclude selected conditions and obesity. Unrecorded illness remains possible."
              : "Includes participants with medical risk factors."}{" "}
            We counted deaths on vaccination and placebo days. Follow-up ends at each trial’s blinded
            cutoff or earlier exit.
          </p>
          <p className="dz-key">
            A ratio of 1 means equal rates. Wide intervals allow substantial benefit or harm.
          </p>
        </div>
        <div className="dz-forest" aria-live="polite">
          <div className="dz-legend">
            <span>Vaccine vs placebo · deaths</span>
            <span>Rate ratio · 95% CI</span>
          </div>
          {pairs.map(([label, r]) => (
            <div key={label} className="dz-line">
              <div>
                <strong>{label}</strong>
                {r ? (
                  <>
                    <span>
                      {r.vDeaths} vs {r.cDeaths}
                    </span>
                    <b>
                      {num(trialRate(r).value, 3)} <small>{interval(trialRate(r))}</small>
                    </b>
                  </>
                ) : (
                  <span>Insufficient data</span>
                )}
              </div>
              {r &&
                (r.vDeaths + r.cDeaths > 0 ? (
                  viz(trialRate(r))
                ) : (
                  <small>No deaths observed in either arm. Ratio undefined.</small>
                ))}
            </div>
          ))}
          <div className="dz-scale">
            <span>⅛</span>
            <span>¼</span>
            <span>½</span>
            <span>1</span>
            <span>2</span>
            <span>4</span>
            <span>8</span>
          </div>
          <small>Log scale · confidence bars clipped at the edges</small>
        </div>
      </div>
      <section className="rw-card">
        <div className="vx-kicker">
          Current selection ·{" "}
          {win === "Blinded" ? "Full blinded period" : win.length === 4 ? win : "Days " + win}
        </div>
        <h3>Deaths, time observed and uncertainty</h3>
        <TrialGrid entries={pairs} title="Trial" />
        <p>
          Each rate is deaths divided by observed person-days, multiplied by 365,250. PY means
          person-years. The ratio uses unrounded rates. An annualised rate over a short window cannot
          predict a full year of deaths.
        </p>
        <div className="cp-actions">
          {go(nav, "timing", "Inspect days 0–13")}
          {go(nav, "weekly", "After a prior infection")}
          {go(nav, "sources", "Check the calculations")}
        </div>
        <div className="ft-note">
          <b>AstraZeneca</b> has no public participant file in this review. Its trial reports how many
          people had no comorbidity. The death totals cover both health groups.{" "}
          {go(nav, "daily", "Explore all three in Czech records")}
        </div>
      </section>
      <section className="rw-card">
        <div className="vx-kicker">Dose one onward · {cohort.period}</div>
        <h3>Follow-up by trial</h3>
        <div className="ft-inline">
          {pick(nav, "product", "Trial vaccine", ["Pfizer", "Moderna"], product)}
        </div>
        <p>{cohort.summary} The age, sex, test and health filters above apply to every window below.</p>
        <TrialGrid
          entries={trialWindows.map((w) => [w, cohort.rows.find((r) => find(r) && w === r.window)])}
          title="Days or calendar year"
        />
        <p>
          Windows overlap. The calendar years are partial. N counts participants under observation during
          each interval. Rows with fewer than 100 participants in either arm are withheld. A baseline
          test can miss an earlier infection.
        </p>
        <details open className="cp-check">
          <summary>Eligibility and follow-up</summary>
          <p>
            {cohort.healthDefinition} {cohort.priorDefinition}
          </p>
          <p>{cohort.method}</p>
          <p>{cohort.limitations}</p>
        </details>
        <details className="cp-check">
          <summary>How alternative eligibility rules affect the totals</summary>
          <p>
            All ages, sexes and prior histories together, full blinded period. The current health filter
            applies. “Trial flags only” omits our added obesity screen.
          </p>
          <TrialGrid
            entries={cohort.rows
              .filter(
                (r) =>
                  r.health === health &&
                  r.age === all &&
                  r.prior === all &&
                  r.sex === all &&
                  r.window === "Blinded",
              )
              .map((r) => [r.group, r])}
            title="Analysis"
          />
        </details>
        <Refs refs={cohort.refs} />
      </section>
      {sections
        .filter((s) => s.id.startsWith("az-"))
        .map((s) => (
          <AuditCard key={s.id} s={s} />
        ))}
    </>
  );
}

const products = ["All three", "Pfizer", "Moderna", "AstraZeneca"];
function CzechTable({
  pairs,
  title,
  week = false,
}: {
  pairs: [string, PopRow | undefined][];
  title: string;
  week?: boolean;
}) {
  return (
    <Table
      caption={title}
      headers={[
        title,
        "Vaccinated deaths",
        "Unvaccinated deaths",
        "Rates per 1,000 PY",
        "Crude ratio",
        "Stratified · 95% CI",
      ]}
    >
      {pairs.map(([label, r]) => (
        <tr key={label}>
          <th>{label}</th>
          {r && r.vTime > 0 ? (
            <>
              <td>
                <Count d={r.vDeaths} t={r.vTime} week={week} />
              </td>
              <td>
                <Count d={r.cDeaths} t={r.cTime} week={week} />
              </td>
              <td>
                {rate(r.vDeaths, r.vTime, week)} vs {rate(r.cDeaths, r.cTime, week)}
              </td>
              <td>{numeric(r.cDeaths ? (r.vDeaths * r.cTime) / (r.vTime * r.cDeaths) : null)}</td>
              <td>
                <Result e={popRate(r)} />
              </td>
            </>
          ) : (
            <td colSpan={5}>Insufficient comparable time</td>
          )}
        </tr>
      ))}
    </Table>
  );
}
function PopulationView({ nav, week = false }: Props & { week?: boolean }) {
  const { q } = nav;
  const design = valid(q.design, ["Previous year", "Four weeks", "Pre-rollout"]);
  const m = week
    ? design === "Previous year"
      ? weekly
      : design === "Four weeks"
        ? sensitivity
        : preRollout
    : daily;
  const ages = unique(m.rows, "age").sort((a, b) =>
    a === all ? -1 : b === all ? 1 : parseInt(a) - parseInt(b),
  );
  const doses = unique(m.rows, "dose"),
    periods = unique(m.rows, "period");
  const dose = valid(q.dose, doses),
    age = valid(q.age, ages),
    sex = valid(q.sex, [all, "Female", "Male"]),
    period = valid(q.period, periods),
    product = valid(q.product, products);
  const windows = unique(
    m.rows.filter((r) => r.dose === dose),
    "window",
  );
  const win = valid(q.window, windows);
  const wanted = { product, age, sex, dose, period, window: win };
  function row(dataset: Population, patch: Partial<PopRow> = {}) {
    const x = { ...wanted, ...patch };
    return dataset.rows.find(
      (r) =>
        r.product === x.product &&
        r.age === x.age &&
        r.sex === x.sex &&
        r.period === x.period &&
        r.window === x.window &&
        r.dose === x.dose,
    );
  }
  const r = row(m),
    estimate = r && popRate(r);
  const grid = (k: keyof PopRow, items: string[]) =>
    items.map((v) => [v, row(m, { [k]: v })] as [string, PopRow | undefined]);
  const unit = week ? "weeks" : "days";
  const group = valid(q.group, ["Vaccine", "Age", "Sex", "Period", "Window"]);
  const tables: Record<string, [string, PopRow | undefined][]> = {
    Vaccine: grid("product", products),
    Age: grid("age", ages),
    Sex: grid("sex", [all, "Female", "Male"]),
    Period: grid("period", periods),
    Window: grid("window", windows),
  };
  return (
    <>
      <Intro
        label={
          week
            ? "Czechia · 2021–23 · first recorded infection"
            : "Czechia · 27 Dec 2020 – 31 Dec 2022 · mixed health"
        }
        title={
          week
            ? "Mortality after prior infection, with a zero comorbidity score"
            : "All-cause deaths from the exact vaccination date"
        }
      >
        {week
          ? "This file only records calendar weeks. Exposure begins with the entire vaccination week. Within-week sequence is unknown. We selected first infections with a Deyo–Charlson score of zero. The score covers selected diagnoses and cannot rule out every condition."
          : "This separate release gives each dose date and the date of death. It has no baseline diagnoses or prior infection field. Each person contributes unvaccinated time until their first injection, then vaccinated time including the injection date."}
      </Intro>
      {week && (
        <div className="cp-caution">
          <strong>Why exclude records without a positive test?</strong>
          <span>
            All {count(m.stats.noRecord)} such rows have a zero comorbidity score. Treating a default
            zero as verified health would misclassify millions of people. Vaccination before entry is
            excluded.
          </span>
        </div>
      )}
      <div className="cp-controls">
        {pick(nav, "product", "Vaccine", products, product)}
        {pick(nav, "age", "Age reached in 2021", ages, age)}
        {pick(nav, "sex", "Sex", [all, "Male", "Female"], sex)}
        {pick(nav, "period", "Calendar period", periods, period)}
        {week
          ? pick(
              nav,
              "design",
              "Prior infection rule",
              ["Previous year", "Four weeks", "Pre-rollout"],
              design,
              {
                "Previous year": "Prior year + 4 weeks",
                "Four weeks": "4 weeks only",
                "Pre-rollout": "Positive before rollout",
              },
            )
          : pick(nav, "dose", "Exposure", doses, dose, { First: "First brand, all follow-up" })}
        {pick(nav, "window", week ? "Weeks since dose" : "Days since dose", windows, win, {
          "0+": week ? "All from week 0" : "All from day 0",
          "0": week ? "Injection week" : "Injection day",
        })}
      </div>
      <div className="dz-panel" aria-live="polite">
        {r && estimate && r.vTime > 0 ? (
          <>
            <div className="dz-large">
              <div className="vx-kicker">Stratified rate ratio</div>
              <strong>{num(estimate.value, 3)}</strong>
              <span>
                {estimate.low != null
                  ? "95% CI " + interval(estimate)
                  : "Too few events for the displayed interval"}
              </span>
              <p>
                {product} · {age === all ? "All ages" : age} · {sex === all ? "Both sexes" : sex} ·{" "}
                {period === all ? "Full period" : period}
              </p>
            </div>
            <div className="dz-bars">
              <div className="dz-legend">Crude deaths per 1,000 person-years</div>
              {["Vaccinated", "Unvaccinated"].map((arm, i) => {
                const deaths = i ? r.cDeaths : r.vDeaths,
                  time = i ? r.cTime : r.vTime;
                const max = Math.max(r.cDeaths / r.cTime, r.vDeaths / r.vTime);
                return (
                  <div key={arm}>
                    <div>
                      <strong>{arm}</strong>
                      <b>{rate(deaths, time, week)}</b>
                    </div>
                    <div className="dz-bar">
                      <i style={{ width: (max ? (100 * deaths) / time / max : 0) + "%" }} />
                    </div>
                    <small>
                      {count(deaths)} deaths / {count(time)} person-{unit}
                    </small>
                  </div>
                );
              })}
            </div>
          </>
        ) : (
          <Missing />
        )}
      </div>
      <p className="rw-note">
        {week
          ? design === "Pre-rollout"
            ? "This adds a restriction to first positive tests before the week of 21 December 2020, using the prior-year entry rule."
            : design === "Previous year"
              ? "Entry starts after the ISO year of first positivity and at least four week numbers later. The index may include care throughout that first year."
              : "Entry starts in the fourth following week. This can select people using diagnoses recorded after vaccination in the same year."
          : dose === "First"
            ? "The first brand defines the vaccinated group throughout later doses."
            : "The most recent dose defines the brand. Follow-up stops just before the next dose."}{" "}
        We compare observed rates within the same{" "}
        {week
          ? "week, sex, five-year birth group and 13-week first infection period"
          : "day, sex and birth year"}
        . Different risks at vaccination can remain.
      </p>
      <section className="rw-card">
        <div className="vx-kicker">
          Matched time · {count(m.stats.cohort)} eligible{" "}
          {week ? "first-infection records" : "population records"}
        </div>
        <h3>Compare one characteristic at a time</h3>
        <div className="ft-inline">{pick(nav, "group", "Compare by", Object.keys(tables), group)}</div>
        <CzechTable
          title={group === "Window" ? unit + " since dose" : group}
          pairs={tables[group]}
          week={week}
        />
        <p>
          Each row varies the selected comparison characteristic and holds the other filters fixed.
          Controls are alive and still unvaccinated. Their time can appear in several comparisons. Adding
          rows would double-count people.
        </p>
        <details className="cp-check">
          <summary>Coverage and precision</summary>
          <p>
            Only strata with time in both arms enter the ratios.{" "}
            {r && (
              <>
                The current selection has {count(r.vExcludedTime)} vaccinated person-{unit} and{" "}
                {count(r.vExcludedDeaths)} deaths outside that overlap.{" "}
              </>
            )}
            Rows with under 100 vaccinated person-{unit} before overlap are withheld. A dash means no
            estimate. Approximate intervals require at least ten observed deaths in each arm.
          </p>
          <p>
            Periods refer to observation time. H1 2021 also includes the short December 2020 start.
            Weekly periods use the Monday of each ISO week. The age labels describe fixed birth cohorts.
            Product comparisons share controls and have different rollout dates.
          </p>
        </details>
        {week && (
          <>
            <h4>How sensitive is this to the entry rule?</h4>
            <CzechTable
              title="Eligibility"
              week
              pairs={[
                ["Prior year + 4 weeks", row(weekly)],
                ["4 weeks only", row(sensitivity)],
                ["Positive before rollout", row(preRollout)],
              ]}
            />
            <p>
              These are different eligible groups. The secondary analysis allows vaccination within the
              calendar year of first infection. The third row restricts prior-year entry to positive
              tests before the week of 21 December 2020. All three require infection before vaccination.
            </p>
          </>
        )}
        <Refs
          refs={
            week
              ? [
                  { id: "cz-week", at: "Weekly records" },
                  { id: "cz-meta", at: "Column definitions" },
                ]
              : [{ id: "cz-day", at: "Veselý release" }]
          }
        />
        <div className="cp-actions">
          {go(nav, "timing", "Count early deaths")}
          {go(nav, "sources", "Inspect exclusions and methods")}
        </div>
      </section>
      {week && (
        <section className="rw-card">
          <div className="vx-kicker">Exploratory check · all three first brands · all periods</div>
          <h3>Why the oldest group needs a second look</h3>
          <p>
            For births in 1920–44 the crude ratio was close to one. Adjusting for calendar week, sex,
            five-year birth group and first infection period changed the estimate materially. Age,
            frailty, eligibility and care access can still differ within those groups.
          </p>
          <CzechTable
            title="Age 77–101 in 2021"
            week
            pairs={(
              [
                ["Prior year", weekly],
                ["4 weeks only", sensitivity],
                ["Positive before rollout", preRollout],
              ] as [string, Population][]
            ).map(([label, p]) => [
              label,
              row(p, { age: "77–101", sex: "All", product: "All three", period: "All", window: "0+" }),
            ])}
          />
          <p>
            This subgroup was examined after inspecting the data. The intervals do not account for the
            number of comparisons. The association varies with time and cannot establish a vaccine
            effect.
          </p>
          <p className="rw-note">
            The follow-up audit found 206 death dates before cohort entry in a second field. Excluding
            these records changes the ratio from 1.53 to 1.38. Also requiring a known test type gives
            1.16 (0.95–1.42).
          </p>
          {go(nav, "older", "Open the age 77–101 investigation")}
          {go(nav, "dcci", "Compare comorbidity scores at 87–101")}
          {go(nav, "weekly", "Inspect the oldest group by period", { age: "77–101", group: "Period" })}
        </section>
      )}
      <section className="rw-card">
        <h3>{week ? "Limits of the weekly death records" : "Why the day-zero result needs scrutiny"}</h3>
        {week ? (
          <>
            <p>
              We use the LPZ death registry week. There are {count(m.stats.missingLPZ)} rows with a COVID
              death field and no LPZ week, and {count(m.stats.differentWeeks)} where those weeks differ.
              These fields cannot establish a change of cause. The file identifies infection episodes. We
              use only first infections, with no attempt to identify or link people across episodes.
            </p>
            <p>
              {count(m.stats.repeatDeaths)} later infection rows carry a death week. Completeness on the
              corresponding first rows cannot be checked. The file contains {count(m.stats.rows)} rows,{" "}
              {count(m.stats.rows - 12580942)} more than the methodology PDF. The compressed mirror
              matches the official header, size and the official prefix obtained. A full official
              checksum was unavailable.
            </p>
          </>
        ) : (
          <p>
            The first-dose day shows an unusually low death rate. Doses may be deferred during acute
            illness. Recipients must also survive to the appointment. A date alone cannot tell us the
            time of injection or death. The comparison does not isolate a causal vaccine effect.
          </p>
        )}
      </section>
    </>
  );
}
function Daily({ nav }: Props) {
  return <PopulationView nav={nav} />;
}
function Weekly({ nav }: Props) {
  return <PopulationView week nav={nav} />;
}

function Timing({ nav }: Props) {
  const product = valid(nav.q.product, products);
  const dose = valid(nav.q.dose, unique(daily.rows, "dose"));
  const rows = daily.rows.filter(
    (r) =>
      r.product === product && r.age === all && r.sex === all && r.period === all && r.dose === dose,
  );
  const get = (w: string) => rows.find((r) => r.window === w);
  const windows = ["0", "1–6", "7–13"];
  const first = get("0–13");
  return (
    <>
      <Intro
        label="Injection date counts as exposed"
        title="Every early death stays on the vaccinated side"
      >
        The Czech exact-date file records {count(daily.stats.diedAnyDose)} deaths on a recorded dose date
        across all products and doses. {count(daily.stats.diedFirstDose)} occurred on first-dose dates.
        Timing does not identify a cause.
      </Intro>
      <section className="rw-card">
        <div className="vx-kicker">Czech population · all included ages · mixed health</div>
        <div className="ft-inline">
          {pick(nav, "product", "Vaccine", products, product)}
          {pick(nav, "dose", "Exposure", unique(daily.rows, "dose"), dose, {
            First: "Follow first brand",
          })}
        </div>
        <div className="cp-three dz-days">
          {windows.map((w) => {
            const x = get(w);
            return (
              <div key={w}>
                <h4>{w === "0" ? "Injection day" : "Days " + w}</h4>
                {x ? (
                  <>
                    <b>{count(x.vDeaths + x.vExcludedDeaths)}</b> deaths
                    <small>{count(x.vTime + x.vExcludedTime)} vaccinated person-days</small>
                  </>
                ) : (
                  <span>Insufficient time</span>
                )}
              </div>
            );
          })}
        </div>
        {first && (
          <p className="rw-note">
            The complete 14-day window contains{" "}
            <strong>
              {count(first.vDeaths + first.vExcludedDeaths)} deaths across{" "}
              {count(first.vTime + first.vExcludedTime)} vaccinated person-days
            </strong>
            . A follow-up rule beginning on day 14 would omit those observations. No deaths have been
            moved into the unvaccinated group.
          </p>
        )}
        <CzechTable title="Since dose" pairs={[...windows, "0–13", "0+"].map((w) => [w, get(w)])} />
        <p>
          Cards count all eligible exposed time. The table retains only time with a same-day, sex and
          birth-year comparison. Days 0–13 are a subtotal, and 0+ spans the full window. Unvaccinated
          denominators change. The latest-dose analysis stops at the next injection.
        </p>
        <Refs refs={[{ id: "cz-day", at: "Dose and death dates" }]} />
      </section>
      <section className="rw-card">
        <h3>Blinded trial arms · no flagged conditions</h3>
        <p>
          These are first-injection cohorts, across all reported prior infection groups. The placebo day
          also counts. The Czech controls above did not receive a placebo.
        </p>
        {trials.map((c) => (
          <TrialGrid
            key={c.id}
            title={c.product}
            entries={windows
              .concat(["0–13", "Blinded"])
              .map((w) => [
                w,
                c.rows.find(
                  (r) =>
                    r.health === healthy &&
                    r.group === "Main" &&
                    r.age === all &&
                    r.prior === all &&
                    r.sex === all &&
                    r.window === w,
                ),
              ])}
          />
        ))}
        {go(nav, "trials", "Change trial filters")}
      </section>
    </>
  );
}
function AuditCard({ s }: { s: Section }) {
  return (
    <section className="rw-card">
      <div className="vx-kicker">
        {s.location} · {s.period}
      </div>
      <h3>{s.title}</h3>
      <p>{s.summary}</p>
      <Table headers={s.columns} caption={s.title}>
        {s.rows.map(([name, ...rest], i) => (
          <tr key={i}>
            <th>{name}</th>
            {rest.map((v, j) => (
              <td key={j}>{typeof v === "number" ? num(v, 9) : (v ?? "—")}</td>
            ))}
          </tr>
        ))}
      </Table>
      <p>{s.method}</p>
      <p className="rw-note">{s.limitations}</p>
      <Refs refs={s.refs} />
    </section>
  );
}
function Germany({ nav }: Props) {
  return (
    <>
      <Intro label="Death records · Germany" title="Were deaths reassigned years later?">
        An official surveillance total can change as reports are added, removed or corrected. A different
        underlying cause on a certificate requires a separate check. National totals cannot show how many
        individual records moved between causes.
      </Intro>
      <div className="cp-three dz-days">
        <div>
          <h4>Surveillance · matched weeks</h4>
          <b>−50</b>
          <small>December 2023 to December 2026</small>
        </div>
        <div>
          <h4>First final vs republished</h4>
          <b>0</b>
          <small>Net change in underlying COVID deaths, 2020–22</small>
        </div>
        <div>
          <h4>Munich · selected autopsies</h4>
          <b>138 → 132</b>
          <small>Assessed as causal, among 182 cases</small>
        </div>
      </div>
      {sections
        .filter((s) => s.id.startsWith("de-"))
        .map((s) => (
          <AuditCard key={s.id} s={s} />
        ))}
      <div className="cp-actions">{go(nav, "revisions", "See other countries")}</div>
    </>
  );
}
function Revisions({ nav }: Props) {
  return (
    <>
      <Intro label="Revisions · four comparisons" title="What changed when the records were reviewed?">
        A relabelled death still counts in all-cause mortality. Late registration, removal of duplicates
        or a change in coverage can change the total. These national and regional figures cannot be
        applied as a correction to vaccine trial results.
      </Intro>
      {sections
        .filter((s) => s.id.startsWith("rev-"))
        .map((s) => (
          <AuditCard key={s.id} s={s} />
        ))}
      <div className="cp-actions">{go(nav, "germany", "Check German releases")}</div>
    </>
  );
}
function Methods({ nav }: Props) {
  const search = nav.q.search || "";
  return (
    <>
      <Intro label="How the calculations work" title="From source records to mortality rates">
        These historical results describe recorded deaths from any cause. They include deaths regardless
        of whether an investigator thought they were related to vaccination. The calculations do not
        identify a mechanism or predict an individual’s risk.
      </Intro>
      <section className="rw-card">
        <h3>Randomized comparisons</h3>
        <p>
          We use assignment among people who received a first injection. People never injected are
          excluded. The comparator received placebo. Follow-up ends on the earliest included death or
          trial-specific exit. The recorded administration day and death day count. Calendar-year rows
          split time at January 1.
        </p>
        <div className="dz-formula">
          Rate ratio = (vaccine deaths ÷ vaccine days) ÷ (placebo deaths ÷ placebo days)
        </div>
        <p>
          Assuming independent Poisson event counts with the observed time denominators, the exact 95%
          interval inverts a binomial test conditional on the total number of deaths. If both groups have
          zero deaths, a ratio is undefined. Intervals describe sampling uncertainty. Sparse subgroups
          and multiple comparisons limit interpretation.
        </p>
        {trials.map((t) => (
          <details className="cp-check" key={t.id}>
            <summary>
              {t.product} · {t.trial} · {t.period}
            </summary>
            <p>
              {t.summary} {t.method}
            </p>
            <p>
              {t.healthDefinition} {t.priorDefinition}
            </p>
            <p>{t.limitations}</p>
            <Refs refs={t.refs} />
          </details>
        ))}
      </section>
      <section className="rw-card">
        <h3>Changing exposure in Czechia</h3>
        <p>
          The two population releases overlap. No identifiers were linked across them. Death dates in the
          daily release end in 2022, even though {count(daily.stats.lateFirst)} first doses fall later.
          Follow-up ends on 31 December 2022. We use residents born by 2016, with known sex and alive at
          entry. We exclude records with later doses but no first date. The source includes population
          counts filled from demographics.
        </p>
        <p>
          The weekly release ends later. We stop at the last full week of 2023, use known sex and births
          from 1920–2014, select first-positive rows with zero DCCI and require survival without prior
          vaccination to entry. The primary rule waits until the next calendar year after the ISO year of
          first positivity and at least four ISO weeks. The second rule only requires four week numbers.
          The data cannot fully establish baseline health.
        </p>
        <Table
          caption="Time reconciliation"
          headers={["Source", "Eligible", "Deaths", "Unvaccinated", "Three brands", "Other brands"]}
        >
          {(
            [
              ["Daily", daily],
              ["Prior year", weekly],
              ["Four weeks", sensitivity],
              ["Before rollout", preRollout],
            ] as [string, Population][]
          ).map(([label, p]) => (
            <tr key={label}>
              <th>{label}</th>
              <td>{count(p.stats.cohort)}</td>
              <td>{count(p.stats.deaths)}</td>
              <td>{count(p.stats.unvaccinatedDeaths)}</td>
              <td>{count(p.stats.threeDeaths)}</td>
              <td>{count(p.stats.otherDeaths)}</td>
            </tr>
          ))}
        </Table>
        <p>
          Counts reconcile before restricting to comparable observations. The main brand classification
          follows the first product. Later doses stay in that group. The separate dose-specific clock
          starts with that dose and stops before the next. Other first brands stay out of both vaccinated
          and unvaccinated time after injection.
        </p>
        <h4>Within each time, sex and birth stratum</h4>
        <p>
          Let V and U be vaccinated and unvaccinated person-time, and A and B be their deaths. Weekly
          strata also include 13-week blocks for the first positive test. Only strata with time in both
          arms contribute.
        </p>
        <div className="dz-formula">
          R = Σ A × U / (V + U) &nbsp; · &nbsp; S = Σ B × V / (V + U)
          <br />
          Mantel–Haenszel rate ratio = R / S
        </div>
        <p>
          The variance of the log ratio is approximated by Σ[(A + B) × U × V / (V + U)²] divided by R ×
          S. We show approximate 95% intervals when both event totals reach ten. They cannot correct for
          frailty, care access, infection history missing from the daily file, eligibility rules or
          unmeasured differences. Ratios from overlapping windows are correlated.
        </p>
        <p>
          Sources and scripts are included in the companion analysis archive. Person-level files stay
          private. All 506,614,933 bytes checked in the first 40% of the Ministry’s weekly file match the
          decompressed mirror, as do the advertised 1,417,858,285-byte size and all 53 field names. The
          methodology PDF lists 16,726 fewer rows. Later repeat infections could explain much of this gap
          under a fixed roster. The full file remains unverified.
        </p>
        <Refs
          refs={[
            { id: "cz-meta", at: "Field definitions" },
            { id: "cz-day", at: "Daily population file" },
            { id: "cz-week", at: "Weekly source" },
          ]}
        />
      </section>
      <section className="rw-card">
        <h3>Source register · {sources.length} entries</h3>
        <div className="ft-inline">
          <label className="rw-field">
            Find a source
            <span className="rw-search">
              <Search size={16} />
              <input
                aria-label="Find a source"
                value={search}
                onChange={(e) => nav.set({ search: e.target.value })}
              />
            </span>
          </label>
        </div>
        {sources
          .filter((s) =>
            (s.title + s.issuer + s.file + s.id).toLowerCase().includes(search.toLowerCase()),
          )
          .map((s) => (
            <details className="cp-check" key={s.id}>
              <summary>
                {s.title} · {s.date}
              </summary>
              <p>
                {s.issuer} · {s.file}
              </p>
              <a href={s.url} target="_blank" rel="noreferrer">
                Open source <ArrowUpRight size={13} />
              </a>
              {s.sha256 && <p>SHA-256 · {s.sha256}</p>}
            </details>
          ))}
      </section>
    </>
  );
}
const views = {
  trials: Trials,
  daily: Daily,
  weekly: Weekly,
  older: Weekly,
  dcci: Weekly,
  timing: Timing,
  ade: Weekly,
  causes: Weekly,
  authors: Weekly,
  germany: Germany,
  revisions: Revisions,
  sources: Methods,
};

function query() {
  return typeof window === "undefined" ? {} : Object.fromEntries(new URLSearchParams(location.search));
}
export default function DayzeroReport({ portable = false }: { portable?: boolean }) {
  const [q, setQ] = useState<Q>(query);
  const tab = valid(q.section, keys(tabs)) as Tab,
    View = views[tab];
  useEffect(() => {
    const read = () => setQ(query());
    window.addEventListener("popstate", read);
    return () => window.removeEventListener("popstate", read);
  }, []);
  function change(section: Tab, p: Q, push: boolean) {
    const next = { ...p, view: "dayzero", section };
    const url = "?" + new URLSearchParams(next);
    if (push) {
      history.pushState(null, "", url);
      window.scrollTo(0, 0);
    } else history.replaceState(null, "", url);
    setQ(next);
  }
  const nav: Nav = {
    q,
    set: (patch) => change(tab, { ...q, ...patch }, false),
    go: (section, p = {}) => change(section, p, true),
  };
  const tabBar = (
    <div className="vx-tabs" role="group" aria-label="All-cause mortality sections">
      {(keys(tabs) as Tab[]).map((k) => (
        <button key={k} aria-pressed={tab === k} onClick={() => nav.go(k)}>
          {tabs[k]}
        </button>
      ))}
    </div>
  );
  if (tab === "authors") return <Authors tabs={tabBar} portable={portable} />;
  if (tab === "causes") return <Causes tabs={tabBar} portable={portable} />;
  if (tab === "ade") return <Ade tabs={tabBar} portable={portable} />;
  if (tab === "dcci") return <Dcci tabs={tabBar} portable={portable} />;
  if (tab === "older") return <Older tabs={tabBar} portable={portable} />;
  return (
    <article className="vx rw ft cp dz">
      <div className="vx-screen">
        <div className="vx-heading">
          <div>
            <div className="vx-kicker">
              Mortality audit <span /> Primary records · 2020–23
            </div>
            <h1>All-cause mortality from day zero</h1>
            <small>
              Pfizer · Moderna · AstraZeneca &nbsp; / &nbsp; {sources.length} sources · Updated 28 Dec
              2026
            </small>
          </div>
          <div className="vx-actions">
            <button onClick={downloadEvidence}>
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
                href="/static/day-zero-mortality.pdf"
                download="Day-zero-mortality.pdf"
              >
                <FileText size={16} />
                Download PDF
              </a>
            )}
          </div>
        </div>
        {tabBar}
        <View nav={nav} />
      </div>
      <FullPrint />
    </article>
  );
}
