"use client";
import { useEffect, useState, memo, type ReactNode } from "react";
import { ArrowDownToLine, ArrowRight, ArrowUpRight, FileText, Printer, Search } from "lucide-react";
import {
  series,
  sources,
  findings,
  total,
  source,
  refUrl,
  lookup,
  fmt,
  count,
  num,
  interval,
  downloadEvidence,
  archive,
  type Ref,
  type Row,
  type Series,
} from "./comparison";
import Print from "./comparison-print";

const FullPrint = memo(Print);
const sections = {
  compare: "Compare",
  early: "First 14 days",
  harms: "Adverse events",
  mortality: "Mortality",
  korea: "South Korea",
  immunity: "Immunity & ADE",
  studies: "Cleveland & IFR",
  data: "Evidence",
};
type Tab = keyof typeof sections;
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
        <a key={i} href={refUrl(r)} target="_blank" rel="noreferrer">
          <ArrowUpRight size={14} />
          {source(r.id).issuer.split(" · ")[0]} · {r.at}
          {r.page && " · PDF p. " + r.page}
        </a>
      ))}
    </div>
  );
}
function Context({ s, nav, open = false }: { s: Series; nav?: Nav; open?: boolean }) {
  return (
    <div className="ft-context">
      <details open={open}>
        <summary>How this was measured · {s.study}</summary>
        <dl>
          {[
            ["Population", s.population],
            ["Endpoint", s.outcome],
            ["Denominator", s.denominator],
            ["Method", s.method],
            ["Limitations", s.limitations],
          ].map(([k, v]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      </details>
      <Refs refs={s.refs} />
      {nav && (
        <button className="ft-link" onClick={() => nav.go("data", { series: s.id })}>
          Inspect all {s.rows.length} rows <ArrowRight size={15} />
        </button>
      )}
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
const brands = ["Pfizer", "Moderna", "AstraZeneca"];
const priorOptions = ["Both histories", "No known infection", "Previous infection"];
function distinct(rows: Row[], k: keyof Row) {
  return Array.from(new Set(rows.map((r) => String(r[k]))));
}
function measure(r: Row, s: Series) {
  return (
    <>
      <b>{fmt(r, s)}</b>
      {r.high != null && <small>{interval(r, s)}</small>}
    </>
  );
}
function Pair({ r }: { r: Row }) {
  const counts = (a?: number | null, b?: number | null) =>
    count(a ?? null) + (b != null ? " / " + count(b) : "");
  return (
    <>
      {counts(r.events, r.base)}
      {r.controlEvents != null && <small>vs {counts(r.controlEvents, r.controlBase)}</small>}
    </>
  );
}
function Jump({
  nav,
  tab,
  children,
  params = {},
}: Props & { tab: Tab; children: ReactNode; params?: Q }) {
  return (
    <button className="ft-link" onClick={() => nav.go(tab, params)}>
      {children}
      <ArrowRight size={15} />
    </button>
  );
}
function Note({ children }: { children: ReactNode }) {
  return <div className="ft-note">{children}</div>;
}
function Check({ id, nav, open = false }: Props & { id: string; open?: boolean }) {
  const f = findings.find((i) => i.id === id)!;
  return (
    <details className="cp-check" open={open}>
      <summary>{f.title}</summary>
      <p>
        <strong>{f.summary}</strong> {f.evidence}
      </p>
      <p>
        {f.interpretation} {f.limitations}
      </p>
      <Refs refs={f.refs} />
      <div className="cp-actions">
        {f.seriesIds.map((k) => (
          <Jump key={k} nav={nav} tab="data" params={{ series: k }}>
            {lookup(k).title}
          </Jump>
        ))}
      </div>
    </details>
  );
}
type Field = "product" | "dose" | "group" | "window" | "age" | "sex" | "prior" | "health";
const labels: Record<Field, string> = {
  product: "Exposure",
  dose: "Dose",
  group: "Group",
  window: "Window",
  age: "Age",
  sex: "Sex",
  prior: "Prior infection",
  health: "Conditions",
};
function Grid({
  s,
  rows = s.rows,
  fields,
  full = false,
}: {
  s: Series;
  rows?: Row[];
  fields: Field[];
  full?: boolean;
}) {
  const events = rows.some((r) => r.events != null || r.base != null);
  const range = s.interval === "Not reported" ? "" : s.interval;
  return rows.length === 0 ? (
    <Note>No matching rows. Missing estimates remain unknown.</Note>
  ) : (
    <Table
      caption={s.title}
      headers={[
        ...fields.map((k) => labels[k]),
        ...(events
          ? [rows.some((r) => r.controlEvents != null) ? "Events / base vs control" : "Events / base"]
          : []),
        s.measure + (range ? " · " + range : ""),
        ...(full ? ["Location & notes"] : []),
      ]}
    >
      {rows.map((r, i) => (
        <tr key={i}>
          {fields.map((k, j) =>
            j === 0 ? (
              <th scope="row" key={k}>
                {r[k] || "—"}
              </th>
            ) : (
              <td key={k}>{r[k] || "—"}</td>
            ),
          )}
          {events && (
            <td>
              <Pair r={r} />
            </td>
          )}
          <td>{measure(r, s)}</td>
          {full && (
            <td className="cp-loc">
              {r.at}
              <small>{r.note}</small>
            </td>
          )}
        </tr>
      ))}
    </Table>
  );
}
function Panel({
  id,
  nav,
  fields,
  rows,
  children,
  title,
  controls,
}: Props & {
  id: string;
  fields: Field[];
  rows?: Row[];
  children?: ReactNode;
  title?: string;
  controls?: ReactNode;
}) {
  const s = lookup(id);
  return (
    <section className="rw-card">
      <div className="vx-kicker">
        {s.country} · {s.period}
      </div>
      <h3>{title || s.title}</h3>
      <p>
        {s.outcome} {s.denominator}
      </p>
      {controls}
      <Grid s={s} fields={fields} rows={rows} />
      {children || <p>{s.limitations}</p>}
      <Context s={s} nav={nav} />
    </section>
  );
}
const periods: Q = {
  omicron: "Denmark · Omicron 2022",
  wave2: "Denmark · 2020–21",
  wave1: "Denmark · 2020",
  children: "Germany · 2020–21",
};
function Compare({ nav }: Props) {
  const { q, set } = nav,
    period = valid(q.period, keys(periods)),
    days = valid(q.days, ["30", "60"]),
    s = lookup("review-ifr-" + period + (period === "children" ? "" : "-" + days));
  const ages = distinct(s.rows, "age"),
    age = valid(q.age, ages, period === "children" ? "12–17" : "17–35");
  const sex = valid(q.sex, ["Both", "Male", "Female"]),
    prior = valid(q.prior, priorOptions),
    dose = valid(q.dose, ["2", "1", "Booster"]);
  const exact = s.rows.find((r) => r.age === age && r.sex === sex);
  const general = s.rows.find((r) => r.age === age && r.sex === "Both")!;
  const r = exact || general;
  const plotted = s.rows.filter(
    (x) => x.sex === "Both" && (!["17–72", "0–17"].includes(x.age) || x.age === age),
  );
  const peak = Math.max(1, ...plotted.map((x) => x.value ?? x.high ?? 0));
  const [start, end] = age.split("–").map(Number);
  const adult = start >= 16 && end <= 39;
  const priorStudy = lookup("early-prior"),
    vsd = lookup("early-vsd"),
    death = lookup("korea-deaths");
  const forSex = vsd.rows.filter((x) => {
    const [a, b] = x.age.split("–").map(Number);
    return a <= end && b >= start && x.dose === dose && (sex === "Both" || x.sex === sex);
  });
  return (
    <>
      <div className="cp-controls">
        <Select
          label="Infection period"
          options={keys(periods)}
          value={period}
          names={periods}
          change={(period) => set({ period, age: "" })}
        />
        <Select label="Age band" options={ages} value={age} change={(age) => set({ age })} />
        <Select
          label="Sex"
          options={["Both", "Male", "Female"]}
          value={sex}
          change={(sex) => set({ sex })}
        />
        {period !== "children" && (
          <Select
            label="Death window"
            options={["30", "60"]}
            names={{ 30: "30 days", 60: "60 days" }}
            value={days}
            change={(days) => set({ days })}
          />
        )}
        <Select
          label="Prior infection"
          options={priorOptions}
          value={prior}
          change={(prior) => set({ prior })}
        />
        <Select
          label="Vaccine dose"
          options={["1", "2", "Booster"]}
          value={dose}
          change={(dose) => set({ dose })}
        />
      </div>
      <div className="cp-status">
        <span>
          Prior infection and dose filter vaccine evidence only. Age-specific estimates without recorded
          conditions end at 72.
        </span>
        <Jump nav={nav} tab="early">
          Examine days 0–6 and 7–13
        </Jump>
      </div>
      <section className="ft-hero">
        <div aria-live="polite">
          <div className="vx-kicker">No recorded comorbidity · {s.country}</div>
          <h2>Deaths after infection</h2>
          <div className="cp-value">
            <strong>{r.value == null ? "≤ " + num(r.high) : num(r.value)}</strong> per million infections
          </div>
          <div className="cp-ci">
            {r.value == null
              ? "Upper 95% limit only"
              : r.high != null
                ? "95% interval " + interval(r, s)
                : "No deaths observed · risk remains uncertain"}
          </div>
          <p>
            Ages {age} · {r.sex === "Both" ? "Both sexes" : r.sex} · {s.period}. {s.outcome}
          </p>
          {!exact && (
            <p className="cp-warning">No {sex.toLowerCase()}-specific estimate in this age band.</p>
          )}
        </div>
        <div className="cp-plot">
          <div className="cp-legend">
            <span>Age · both sexes</span>
            <span>Deaths / million</span>
          </div>
          {plotted.map((x) => (
            <button key={x.age} aria-pressed={x.age === age} onClick={() => set({ age: x.age })}>
              <b>{x.age}</b>
              <span>
                <i
                  className={x.value == null ? "cp-bound" : ""}
                  style={{ width: (100 * (x.value ?? x.high ?? 0)) / peak + "%" }}
                />
              </span>
              <strong>
                {x.value == null ? "≤ " : ""}
                {num(x.value ?? x.high)}
              </strong>
            </button>
          ))}
          <small>
            Choose a band to explore.{" "}
            {plotted.some((r) => r.value == null) ? "Striped marks show upper limits. " : ""}Prior
            infection and vaccine status are unresolved.
          </small>
        </div>
      </section>

      <div className="cp-caution">
        <strong>No matched mortality estimate for this profile</strong>
        <span>
          Deaths per infection and deaths after a dose cannot be subtracted. The vaccine cohorts below
          include people with medical conditions. Their periods, age bands and immunity histories differ.
        </span>
      </div>
      <Context s={s} nav={nav} />
      <section className="rw-card">
        <div className="vx-kicker">
          Closest comparison · {period === "children" ? "England" : "France"}
        </div>
        {period === "children" ? (
          <>
            <h3>Children without clinical vulnerability · Pfizer</h3>
            <p>
              In matched cohorts aged 5–11 and 12–15, no COVID-19 deaths were recorded in either arm.
              Follow-up began at assignment. Other diagnoses were possible. The study also measured
              hospital admissions, myocarditis and pericarditis.
            </p>
            <Jump
              nav={nav}
              tab="mortality"
              params={{ age: age === "5–11" ? "5–11" : "12–15", dose: dose === "2" ? "2" : "1" }}
            >
              Examine the 20-week differences
            </Jump>
            <Refs refs={lookup("review-open").refs} />
          </>
        ) : (
          <>
            <h3>Adults without recorded comorbidity · all-cause death</h3>
            <p>
              In France, people aged 18–59 who were alive six months after the index date had the
              following outcomes through March 2025. Pfizer and Moderna were pooled. There is no
              comparable AstraZeneca arm. The published age, sex and infection history breakdowns cannot
              be combined with this restriction.
            </p>
            <Grid
              s={lookup("review-long")}
              fields={["age", "product", "window"]}
              rows={lookup("review-long").rows.filter((r) => r.health === "None recorded")}
            />
            <p>
              Vaccinated versus unvaccinated. This comparison omits early deaths and can be affected by
              healthier people choosing vaccination.
            </p>
            <Jump nav={nav} tab="mortality">
              Check the separate early analysis
            </Jump>
            <Refs refs={lookup("review-long").refs} />
          </>
        )}
      </section>
      <section className="rw-card">
        <div className="vx-kicker">South Korea · {death.period} · all ages & health histories</div>
        <h3>Deaths among reviewed myocarditis cases</h3>
        <p>
          One specific fatal outcome after vaccination. Onset through day 42, including injection day.
          The study could not provide a fatality rate specific to age {age}, sex, medical history and
          previous infection together.
        </p>
        <div className="cp-three">
          {brands.map((product) => {
            const x = death.rows.find(
              (x) => x.product === product && x.dose === (dose === "Booster" ? "3" : dose),
            );
            return (
              <div key={product}>
                <h4>
                  {product} · {dose === "Booster" ? "dose 3" : "dose " + dose}
                </h4>
                {x ? (
                  <>
                    <b>{num(x.value, 3)}</b> per million doses
                    <small>
                      {count(x.events)} deaths / {count(x.base)} doses
                    </small>
                    <small>95% Wilson CI {interval(x, death)}</small>
                  </>
                ) : (
                  <p>No dose 3 estimate</p>
                )}
              </div>
            );
          })}
        </div>
        <p>
          These are observed rates in adjudicated cases. Background risk is included.{" "}
          {dose === "2" && (
            <strong>
              Provisional denominators. Mixed schedules do not reconcile with the product totals.{" "}
            </strong>
          )}
          For AstraZeneca, also examine fatal clotting reports separately.
        </p>
        <div className="cp-actions">
          <Jump nav={nav} tab="korea">
            Audit the 21 deaths
          </Jump>
          <Jump nav={nav} tab="harms" params={{ product: "AstraZeneca", dose }}>
            Check clotting reports
          </Jump>
        </div>
        <Context s={death} nav={nav} />
      </section>
      <section className="rw-card">
        <div className="vx-kicker">
          Heart inflammation · mixed health · {dose === "Booster" ? "Booster" : "Dose " + dose}
        </div>
        <h3>What can be separated by sex and prior infection?</h3>
        <p>
          These outcomes include nonfatal cases. Each study uses its own calendar period and risk window.
        </p>
        {forSex.length > 0 ? (
          <>
            <h4>US · observed cases per million doses · days 0–7</h4>
            <p>
              {vsd.period} · Age bands overlap your selection. Both sexes are shown separately when
              selected. Prior infection was pooled. Day-zero-only visits may be missed.
            </p>
            <Grid s={vsd} fields={["product", "age", "sex"]} rows={forSex} />
            <Context s={vsd} nav={nav} />
          </>
        ) : (
          <Note>No US sex-specific rate for this age band and dose in the reviewed series.</Note>
        )}
        {adult ? (
          <>
            <h4>England · hospital admissions relative to baseline time</h4>
            <p>
              {priorStudy.period} · {prior} · ages 16–39 pooled across sexes. Prior positive tests
              imperfectly capture immunity. A dash means fewer than two events.
            </p>
            <Grid
              s={priorStudy}
              fields={["product", "dose", "prior", "window"]}
              rows={priorStudy.rows.filter(
                (x) => x.dose === dose && (prior === priorOptions[0] || x.prior === prior),
              )}
            />
            <Context s={priorStudy} nav={nav} />
          </>
        ) : (
          <Note>
            Prior-infection results for myocarditis or pericarditis admissions cover ages 16–39 only. The
            selected band extends beyond this range.
          </Note>
        )}
        <div className="cp-actions">
          <Jump nav={nav} tab="early">
            Review the first 14 days
          </Jump>
          <Jump nav={nav} tab="immunity" params={{ dose }}>
            Compare prior infection groups
          </Jump>
          <Jump nav={nav} tab="mortality">
            Compare matched cohorts
          </Jump>
        </div>
      </section>
    </>
  );
}
function Early({ nav }: Props) {
  const { q, set } = nav,
    id = valid(q.fr, ["review-fr-death", "review-fr-admit"]),
    s = lookup(id),
    dose = valid(q.dose, ["1", "2"]);
  const us = valid(q.us, [
    "early-allcause",
    "early-noncovid",
    "early-cardiac",
    "early-cardiac-restricted",
    "early-cardiac-other",
    "early-cardiac-other-restricted",
  ]);
  const t = lookup(us);
  return (
    <>
      <Intro label="Day 0 is exposed" title="What happened in the first two weeks?">
        Where published follow-up starts on injection day, we retain every early window. A post-dose
        event counts toward surveillance. Determining its cause requires a comparison. Ratios above 1
        indicate higher rates during the specified period.
      </Intro>
      <section className="rw-card">
        <div className="vx-kicker">France · age 50+ · mixed health · {s.period}</div>
        <h3>{s.title}</h3>
        <div className="ft-inline">
          <Select
            label="French outcome"
            options={["review-fr-death", "review-fr-admit"]}
            names={{
              "review-fr-death": "COVID-19 hospital death",
              "review-fr-admit": "COVID-19 admission",
            }}
            value={id}
            change={(fr) => set({ fr })}
          />
          <Select label="Dose" options={["1", "2"]} value={dose} change={(dose) => set({ dose })} />
        </div>
        <p>
          {s.denominator}{" "}
          {dose === "1"
            ? "Day 0+ spans all follow-up, including subsequent doses."
            : "These cumulative windows have different entry criteria. Subtracting them cannot recover weeks one and two."}
        </p>
        <Table
          caption="French matched cohorts"
          headers={["Vaccine", "Days", "Vaccinated", "Control", "Adjusted HR · 95% CI", "Relative to 1"]}
        >
          {s.rows
            .filter((r) => r.dose === dose)
            .map((r, i) => (
              <tr key={i}>
                <th>{r.product}</th>
                <td>{r.window}</td>
                <td>
                  {count(r.events)} / {count(r.base)}
                  <small>{num((1e6 * r.events!) / r.base!, 3)} per million</small>
                </td>
                <td>
                  {count(r.controlEvents ?? null)} / {count(r.controlBase ?? null)}
                  <small>{num((1e6 * r.controlEvents!) / r.controlBase!, 3)} per million</small>
                </td>
                <td>{measure(r, s)}</td>
                <td>
                  <div className="cp-track" aria-hidden="true">
                    <i
                      style={{
                        left: (r.low || 0) * 50 + "%",
                        width: ((r.high || 0) - (r.low || 0)) * 50 + "%",
                      }}
                    />
                    <b style={{ left: (r.value || 0) * 50 + "%" }} />
                  </div>
                </td>
              </tr>
            ))}
        </Table>
        <p>
          Crude counts per million people entering each window ignore censoring and unequal follow-up.
          The line shows the adjusted hazard ratio and 95% interval with the dashed baseline at 1.{" "}
          {s.limitations}
        </p>
        <Context s={s} nav={nav} />
        <Check id="review-fr-early" nav={nav} open />
      </section>
      <Panel
        key={us}
        id={us}
        nav={nav}
        fields={["product", "dose", "window"]}
        controls={
          <div className="ft-inline">
            <Select
              label="US mortality outcome"
              options={series
                .filter(
                  (s) =>
                    (s.id.startsWith("early-") && s.id.includes("cardiac")) ||
                    ["early-allcause", "early-noncovid"].includes(s.id),
                )
                .map((s) => s.id)}
              names={seriesNames}
              value={us}
              change={(us) => set({ us })}
            />
          </div>
        }
      >
        <p>
          {t.population} {t.limitations}
        </p>
        <Check nav={nav} id="early-selection" open />
      </Panel>
      <section className="rw-card">
        <h3>Where early exposure is missing</h3>
        <p>
          The Cleveland employee analyses assign days 0–6 to the comparison state. Qatar omits the first
          14 days after dose two and seven after dose three. The US disease-enhancement study excludes
          early and partial vaccination. These results remain in their original windows, separate from
          day-zero comparisons. Published summaries cannot restore their missing events.
        </p>
        <div className="cp-actions">
          <Jump nav={nav} tab="studies">
            Cleveland cohorts
          </Jump>
          <Jump nav={nav} tab="immunity">
            Examine enhancement
          </Jump>
        </div>
      </section>
    </>
  );
}

function Harms({ nav }: Props) {
  const { q, set } = nav,
    product = valid(q.product, brands),
    dose = valid(q.dose, product === "AstraZeneca" ? ["1", "2"] : ["2", "1", "Booster"]);
  const matches = (r: Row) => r.product === product && r.dose === dose;
  const w = lookup("early-wales"),
    group = valid(q.group, distinct(w.rows, "group"));
  return (
    <>
      <Intro label="Safety · mixed medical histories" title="Adverse events by product, age and sex">
        Compare hospital admissions, reviewed cases and excess estimates separately. A dash means no
        estimate. These data cover selected outcomes and cannot measure every possible harm.
      </Intro>
      <div className="ft-inline">
        <Select
          label="Product"
          value={product}
          options={brands}
          change={(product) => set({ product })}
        />
        <Select
          label="Dose"
          value={dose}
          options={product === "AstraZeneca" ? ["1", "2"] : ["1", "2", "Booster"]}
          change={(dose) => set({ dose })}
        />
      </div>
      {product === "AstraZeneca" ? (
        <>
          <Panel nav={nav} id="early-tts-fatal" fields={["product", "dose", "window"]}>
            <p>{lookup("early-tts-fatal").limitations}</p>
            <Check nav={nav} id="early-clots" open />
          </Panel>
          <Panel nav={nav} id="early-tts" fields={["age", "dose", "window"]} />
          <Panel nav={nav} id="early-tts-reports" fields={["group", "age", "sex"]} />
        </>
      ) : (
        <>
          <Panel
            nav={nav}
            id="early-vsd"
            fields={["product", "dose", "age", "sex", "window"]}
            rows={lookup("early-vsd").rows.filter(matches)}
          />
          {dose !== "Booster" && (
            <Panel
              nav={nav}
              id="early-canada"
              fields={["product", "dose", "age", "sex", "window"]}
              rows={lookup("early-canada").rows.filter(matches)}
            >
              <Check nav={nav} id="early-canada" open />
            </Panel>
          )}
        </>
      )}
      <Panel
        nav={nav}
        id="early-myocarditis"
        fields={["product", "dose", "age", "sex", "window"]}
        rows={lookup("early-myocarditis").rows.filter(matches)}
      />
      <Panel
        nav={nav}
        id="early-excess"
        title="All products · excess myocarditis admissions on days 0–6"
        fields={["product", "dose", "age", "sex"]}
      >
        <Check nav={nav} id="early-bounds" open />
      </Panel>
      {dose !== "Booster" && (
        <Panel
          nav={nav}
          id="early-wales"
          fields={["product", "dose", "window"]}
          rows={w.rows.filter((r) => matches(r) && r.group === group)}
          controls={
            <div className="ft-inline">
              <Select
                label="Diagnosis"
                value={group}
                options={distinct(w.rows, "group")}
                change={(group) => set({ group })}
              />
            </div>
          }
        />
      )}
    </>
  );
}
function Mortality({ nav }: Props) {
  const { q, set } = nav,
    age = valid(q.age, ["12–15", "5–11"]),
    dose = valid(q.dose, ["1", "2"]);
  const test = lookup("review-open");
  return (
    <>
      <Intro label="Matched comparisons" title="Deaths and other outcomes in the same cohorts">
        Distinguish deaths attributed to COVID-19, deaths after a positive test and deaths from any
        cause. The size of an association can change with the endpoint, the comparator and the start of
        follow-up.
      </Intro>
      <Panel
        nav={nav}
        id={test.id}
        fields={["group", "age", "dose"]}
        rows={test.rows.filter((r) => r.dose === dose && r.age === age)}
        controls={
          <>
            <div className="ft-inline">
              <Select
                label="English age band"
                value={age}
                options={["5–11", "12–15"]}
                change={(age) => set({ age })}
              />
              <Select
                label="Pfizer dose"
                value={dose}
                options={["1", "2"]}
                change={(dose) => set({ dose })}
              />
            </div>
            <Note>
              {test.population} Follow-up starts at assignment. Negative differences mean fewer events
              with vaccination. COVID-19 deaths were zero in both groups. The dash shows no published
              difference.
            </Note>
          </>
        }
      >
        <p>{test.limitations}</p>
        {age === "12–15" && dose === "1" && (
          <>
            <h4>Hospital admissions by prior infection</h4>
            <Grid s={lookup("review-open-prior")} fields={["prior", "age"]} />
            <Check nav={nav} id="review-open" />
          </>
        )}
      </Panel>
      <Panel
        nav={nav}
        id="review-long"
        fields={["group", "age"]}
        rows={lookup("review-long").rows.filter((r) => r.health === "None recorded")}
        title="No recorded comorbidity · all-cause death from month six"
      >
        <p>
          These are mRNA recipients pooled across age 18–59, product, sex and immunity history. The full
          table reports each subgroup separately. Adjusted hazards remain vulnerable to selection and
          residual confounding.
        </p>
        <Check nav={nav} id="review-long-eight" />
      </Panel>
      <Panel nav={nav} id="review-short" fields={["dose", "window"]}>
        <Check nav={nav} id="review-long-clock" open />
      </Panel>
      <Panel nav={nav} id="review-youth" fields={["group", "product", "sex", "dose", "window"]}>
        <Check nav={nav} id="review-youth" open />
      </Panel>
      <Panel nav={nav} id="review-youth-test" fields={["group", "product", "window"]} />
    </>
  );
}
function Korea({ nav }: Props) {
  const sudden = lookup("korea-sudden"),
    ill = lookup("korea-fulminant"),
    fatal = ill.rows.filter((x) => x.group?.startsWith("Fatal"));
  const sex = valid(nav.q.sex, ["Both", "Male", "Female"]);
  return (
    <>
      <Intro label="South Korea · national surveillance" title="When did symptoms and deaths occur?">
        The Korean review identified 480 myocarditis cases among 44,276,704 vaccine recipients.
        Twenty-one patients died. Rates for people without pre-existing conditions would need a separate
        denominator.
      </Intro>
      <section className="rw-card">
        <div className="vx-kicker">Case timing · days after vaccination</div>
        <h3>Eight sudden deaths and 13 fatal hospital cases</h3>
        <div className="cp-timing">
          {[
            [sudden.rows, "Sudden death · death date"],
            [fatal, "Fatal fulminant myocarditis · symptom onset"],
          ].map(([list, title]) => {
            const rows = list as Row[];
            return (
              <div key={String(title)}>
                <h4>{String(title)}</h4>
                <div className="cp-dotline">
                  {["0", "1–6", "7–13", "14+"].map((x, i) => {
                    const items = rows.filter(
                      (r) => (+r.window === 0 ? 0 : +r.window <= 6 ? 1 : +r.window <= 13 ? 2 : 3) === i,
                    );
                    return (
                      <div key={x}>
                        <small>Day {x}</small>
                        <b>{items.length}</b>
                        <span>
                          {items.map((r) => (
                            <i
                              title={r.product + " · " + r.sex + " · " + r.age + " · day " + r.window}
                              key={r.group}
                            />
                          ))}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
        <Check nav={nav} id="korea-timing" open />
        <details className="cp-check">
          <summary>Inspect all 21 cases</summary>
          <h4>Window gives day of death</h4>
          <Grid s={sudden} fields={["group", "product", "dose", "age", "sex", "window"]} />
          <h4>Window gives day of symptom onset</h4>
          <Grid s={ill} rows={fatal} fields={["group", "product", "dose", "age", "sex", "window"]} />
        </details>
      </section>
      <Panel nav={nav} id="korea-deaths" fields={["product", "dose", "window"]}>
        <p>{lookup("korea-deaths").limitations}</p>
        <Check id="korea-schedule" nav={nav} open />
      </Panel>
      <Panel
        nav={nav}
        id="korea-age"
        fields={["age", "sex"]}
        controls={
          <div className="ft-inline">
            <Select
              label="Sex"
              options={["Both", "Male", "Female"]}
              value={sex}
              change={(sex) => nav.set({ sex })}
            />
          </div>
        }
        rows={lookup("korea-age").rows.filter((r) => r.sex === sex)}
      >
        <Check id="korea-age-check" nav={nav} />
      </Panel>
      <section className="rw-card">
        <h3>Other Korean evidence</h3>
        <Check id="korea-rapid" nav={nav} />
        <Check id="korea-forecast" nav={nav} />
        <div className="cp-actions">
          {["korea-cases", "korea-reports", "korea-covid-history"].map((k) => (
            <Jump tab="data" params={{ series: k }} key={k} nav={nav}>
              {lookup(k).title}
            </Jump>
          ))}
        </div>
      </section>
    </>
  );
}

function Immunity({ nav }: Props) {
  const { q, set } = nav,
    dose = valid(q.dose, ["2", "1", "Booster"]);
  return (
    <>
      <Intro
        label="Prior infection · vaccination · severe disease"
        title="Is there evidence of antibody-dependent enhancement?"
      >
        Antibody-dependent enhancement (ADE) would require an antibody-mediated increase in infection or
        disease. A positive test after vaccination cannot identify that mechanism. We examine the
        proposed clinical consequence, more severe disease after infection, separately from adverse
        reactions to a dose.
      </Intro>
      <div className="cp-caution">
        <strong>ADE incidence is unknown</strong>
        <span>
          These studies give no defensible count per million. No clinical signal appeared in the reviewed
          US hospital comparison. That cohort excluded the first 14 days after series completion, so it
          leaves the early question open.
        </span>
      </div>
      <Panel nav={nav} id="review-vaed" fields={["group", "window"]}>
        <p>
          {lookup("review-vaed").population} {lookup("review-vaed").limitations}
        </p>
        <Check nav={nav} id="review-vaed" open />
      </Panel>
      <section className="rw-card">
        <h3>What about the first two weeks?</h3>
        <p>
          In the French cohort aged 50+, week-two hospital death hazard ratios after dose one were 0.57
          for Pfizer, 1.04 for Moderna and 0.48 for AstraZeneca. The Moderna interval spans 0.69 to 1.57.
          An infection acquired before vaccination, delayed vaccination during illness and selective
          testing could shift these results.
        </p>
        <p>
          A stronger test would follow comparable people from the same date, count time from injection,
          distinguish infection onset from admission or death, and record prior infection, product, sex,
          age, comorbidities and circulating variant. A severity difference would still need evidence of
          an antibody mechanism.
        </p>
        <Jump nav={nav} tab="early">
          Inspect the raw deaths and controls
        </Jump>
        <Refs refs={lookup("review-fr-death").refs} />
      </section>
      <Panel
        nav={nav}
        id="early-prior"
        fields={["product", "prior", "window"]}
        rows={lookup("early-prior").rows.filter((r) => r.dose === dose)}
        controls={
          <div className="ft-inline">
            <Select
              label="Dose"
              value={dose}
              options={["1", "2", "Booster"]}
              change={(dose) => set({ dose })}
            />
          </div>
        }
      >
        <p>{lookup("early-prior").limitations} Dashes mark sparse cells.</p>
        <Check nav={nav} id="early-prior" open />
      </Panel>
      <Panel nav={nav} id="review-hybrid" fields={["group", "prior", "dose", "window"]}>
        <p>
          {lookup("review-hybrid").population} {lookup("review-hybrid").limitations}
        </p>
      </Panel>
    </>
  );
}
function Studies({ nav }: Props) {
  const { q, set } = nav,
    later = valid(q.year, ["2022–23", "2023–24"]),
    first = later === "2022–23",
    prefix = first ? "named-cleveland-" : "named-updated-";
  const variant = valid(q.variant, ["Omicron", "Delta"]);
  const id = "named-cleveland-" + variant.toLowerCase(),
    s = lookup(id);
  return (
    <>
      <Intro
        label="Cleveland Clinic · Ohio"
        title="Positive tests and deaths answer different questions"
      >
        The employee studies report infection by prior dose count and by receipt of the current
        formulation. They assign days 0–6 after the updated dose to the comparison state. The separate
        patient cohort starts at a positive PCR test.
      </Intro>
      <div className="ft-inline">
        <Select
          label="Employee study"
          value={later}
          options={["2022–23", "2023–24"]}
          change={(year) => set({ year })}
        />
      </div>
      <Panel nav={nav} id={prefix + "dose"} fields={["group", "dose"]}>
        <p>
          {lookup(prefix + "dose").population} {lookup(prefix + "dose").limitations}
        </p>
        <Check nav={nav} id="named-cleveland" open />
        {first && <Check nav={nav} id="named-bivalent-counts" />}
      </Panel>
      <Panel nav={nav} id={prefix + "boost"} fields={["group", "dose", "window"]} />
      <Panel nav={nav} id={prefix + "history"} fields={["prior", "group"]} />
      <Panel
        nav={nav}
        id={id}
        fields={["group", "prior", "dose", "window"]}
        rows={s.rows.slice(0, 6)}
        controls={
          <div className="ft-inline">
            <Select
              label="Patient period"
              value={variant}
              options={["Omicron", "Delta"]}
              change={(variant) => set({ variant })}
            />
          </div>
        }
      >
        <p>
          {s.population} {s.limitations}
        </p>
        <Check nav={nav} id="named-patients" />
        <Check nav={nav} id="named-age-check" />
      </Panel>
      <Panel
        nav={nav}
        id="named-ioannidis"
        fields={["age", "group"]}
        title="Pezzullo, Ioannidis and colleagues · before vaccination"
      >
        <p>
          These are medians across countries with different populations, including people with underlying
          conditions. An infection fatality rate (IFR) of 0.002% means 20 deaths per million infections.
        </p>
        <Check nav={nav} id="named-population" open />
      </Panel>
      <Panel nav={nav} id="named-elderly" fields={["age", "group"]} />
    </>
  );
}
const seriesNames = Object.fromEntries(series.map((s) => [s.id, s.title]));
function Data({ nav }: Props) {
  const { q, set } = nav,
    id = valid(q.series, keys(seriesNames)),
    s = lookup(id);
  const fields = (keys(labels) as Field[]).filter((k) => s.rows.some((r) => r[k]));
  const filters = fields.filter((k) => distinct(s.rows, k).length > 1);
  const search = q.search?.trim().toLowerCase();
  const rows = s.rows.filter(
    (r) =>
      filters.every((k) => valid(q[k], ["*", ...distinct(s.rows, k)]) === "*" || r[k] === q[k]) &&
      (!search || Object.values(r).join(" ").toLowerCase().includes(search)),
  );
  const mode = valid(q.mode, ["Rows", "Findings", "Sources"]);
  return (
    <>
      <div className="ft-inline">
        <Select
          label="Explore"
          options={["Rows", "Findings", "Sources"]}
          value={mode}
          change={(mode) => set({ mode })}
        />
        {mode === "Rows" && (
          <Select
            label="Evidence series"
            value={id}
            options={keys(seriesNames)}
            names={seriesNames}
            change={(series) => nav.go("data", { series })}
          />
        )}
      </div>
      {mode === "Rows" ? (
        <section className="rw-card">
          <div className="vx-kicker">
            {s.country} · {s.period}
          </div>
          <h3>{s.title}</h3>
          <p>
            {s.population} {s.outcome} {s.denominator}
          </p>
          <div className="cp-controls">
            {filters.map((k) => (
              <Select
                key={k}
                label={labels[k]}
                options={["*", ...distinct(s.rows, k)]}
                value={valid(q[k], ["*", ...distinct(s.rows, k)])}
                names={{ "*": "All entries" }}
                change={(v) => set({ [k]: v })}
              />
            ))}
            <label className="rw-field">
              Search rows
              <span className="rw-search">
                <Search size={16} />
                <input
                  aria-label="Search rows"
                  value={q.search || ""}
                  onChange={(e) => set({ search: e.target.value })}
                />
              </span>
            </label>
          </div>
          <div className="cp-actions">
            <strong>
              {rows.length} of {s.rows.length} rows
            </strong>
            <button className="ft-link" onClick={() => nav.go("data", { series: id })}>
              Clear filters
            </button>
          </div>
          <Grid full s={s} fields={fields} rows={rows} />
          <p>
            Days unless specified. A dash means unavailable. Ratios compare rates, risks or hazards with
            a reference of 1. Counts can overlap across analyses.
          </p>
          <Context s={s} open nav={undefined} key={s.id} />
        </section>
      ) : mode === "Findings" ? (
        <section className="rw-card">
          <h3>Checks and interpretation</h3>
          <p>A discrepancy needs source clarification. It cannot establish intent.</p>
          {findings.map((f) => (
            <Check key={f.id} id={f.id} nav={nav} />
          ))}
        </section>
      ) : (
        <section className="rw-card">
          <h3>Source register</h3>
          <p>
            Selected historical studies. The export includes checksums for {archive.length} files,
            including two frozen mortality inputs. The 2024 Cleveland employee paper is archived as
            metadata and abstract only. Its full estimates were transcribed from Table 2.
          </p>
          {sources.map((s) => (
            <details key={s.id} className="cp-check">
              <summary>
                {s.title} · {s.date}
              </summary>
              <p>{s.issuer}</p>
              <a className="ft-link" href={s.url} target="_blank" rel="noreferrer">
                {s.file} <ArrowUpRight size={14} />
              </a>
              <p>SHA-256 · {archive.find((a) => a.id === s.id)?.sha256}</p>
            </details>
          ))}
        </section>
      )}
    </>
  );
}
const views = {
  compare: Compare,
  early: Early,
  harms: Harms,
  mortality: Mortality,
  korea: Korea,
  immunity: Immunity,
  studies: Studies,
  data: Data,
};

function query() {
  return typeof window === "undefined" ? {} : Object.fromEntries(new URLSearchParams(location.search));
}
export default function ComparisonReport({ portable = false }: { portable?: boolean }) {
  const [q, setQ] = useState<Q>(query);
  const tab = valid(q.section, keys(sections)) as Tab,
    View = views[tab];
  useEffect(() => {
    const read = () => setQ(query());
    window.addEventListener("popstate", read);
    return () => window.removeEventListener("popstate", read);
  }, []);
  function change(section: Tab, p: Q, push: boolean) {
    const next = { ...p, view: "comparison", section };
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
  return (
    <article className="vx rw ft cp">
      <div className="vx-screen">
        <div className="vx-heading">
          <div>
            <div className="vx-kicker">
              Comparative review <span /> Historical cohorts · 2020–25
            </div>
            <h1>COVID-19 mortality and vaccine risks</h1>
            <small>
              {count(total)} observations · {sources.length} source files · {findings.length} findings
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
                href="/static/covid-vaccine-comparison.pdf"
                download="COVID-vaccine-comparison.pdf"
              >
                <FileText size={16} />
                Download PDF
              </a>
            )}
          </div>
        </div>
        <div className="vx-tabs" role="group" aria-label="Comparison sections">
          {(keys(sections) as Tab[]).map((k) => (
            <button key={k} aria-pressed={tab === k} onClick={() => nav.go(k)}>
              {sections[k]}
            </button>
          ))}
        </div>
        {!portable && ["early", "studies", "immunity"].includes(tab) && (
          <p className="cp-authors">
            <a href="?view=dayzero&section=authors">
              Ioannidis &amp; Raoult · Explore the Austrian corrections and Marseille records →
            </a>
          </p>
        )}
        <View nav={nav} />
      </div>
      <FullPrint />
    </article>
  );
}
