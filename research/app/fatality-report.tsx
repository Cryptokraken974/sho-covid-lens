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
  unit,
  interval,
  million,
  unique,
  downloadEvidence,
  archive,
  type Ref,
  type Row,
  type Series,
} from "./fatality";
import Print from "./fatality-print";

const FullPrint = memo(Print);
const sections = {
  age: "Age profile",
  time: "Over time",
  health: "Comorbidities",
  diagnoses: "Diagnoses",
  children: "Under 20",
  records: "Death records",
  audit: "Findings",
  data: "All data",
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
            ["Deaths counted", s.numerator],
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
function Estimate({ r, s }: { r: Row; s: Series }) {
  return (
    <>
      <b>{fmt(r, s)}</b>
      {r.high != null && (
        <small>
          {r.high === 0 && s.id.startsWith("denmark-wave") ? "Sparse events" : interval(r, s)}
        </small>
      )}
      {r.note && r.value === 0 && !!r.deaths && <small>{count(r.deaths)} deaths</small>}
    </>
  );
}
function Feature({
  label,
  title,
  children,
  onClick,
}: {
  label: string;
  title: string;
  children: ReactNode;
  onClick: () => void;
}) {
  return (
    <button className="rw-card rw-feature" onClick={onClick}>
      <span className="vx-kicker">
        {label}
        <ArrowRight size={16} />
      </span>
      <strong>{title}</strong>
      <span>{children}</span>
    </button>
  );
}
function Notes({ id }: { id: string }) {
  const f = findings.find((i) => i.id === id)!;
  return (
    <div className="ft-note">
      <b>{f.title}</b>
      <p>
        {f.evidence} {f.limitations}
      </p>
      <Refs refs={f.refs} />
    </div>
  );
}
const ageSeries = lookup("age-global"),
  trend = lookup("age-ward");
const isoDate = (r: Row) =>
  new Date(r.date! + "T00:00:00Z").toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });

function Curve({
  rows,
  index,
  change,
  dated = false,
}: {
  rows: Row[];
  index: number;
  change: (i: number) => void;
  dated?: boolean;
}) {
  const width = 640,
    start = 90,
    end = width - 24,
    bottom = 251,
    top = 22;
  const at = (r: Row) => (dated ? Date.parse(r.date!) : Number(r.age));
  const x = (r: Row) =>
    start + ((end - start) * (at(r) - at(rows[0]))) / (at(rows.at(-1)!) - at(rows[0]));
  const floor = Math.floor(Math.log10(Math.min(...rows.map((r) => r.low!))));
  const ceil = Math.ceil(Math.log10(Math.max(...rows.map((r) => r.high!))));
  const y = (n: number) => bottom - ((bottom - top) * (Math.log10(n) - floor)) / (ceil - floor);
  const coords = (key: "low" | "high" | "value", reverse = false) =>
    (reverse ? [...rows].reverse() : rows).map((r) => x(r) + "," + y(r[key]!)).join(" ");
  const active = rows[index];
  const label = dated ? isoDate(active) : "Age " + active.age;
  const ticks = dated
    ? [
        rows[0],
        ...rows.filter((r) => r.date!.slice(5, 7) === "07" && Number(r.date!.slice(-2)) < 18),
        rows.at(-1)!,
      ]
    : [1, 20, 40, 60, 80, 100].map((age) => rows[age - 1]);
  return (
    <div className="ft-curve">
      <div>
        <b>{dated ? "England · " + active.age : "Deaths per infection"}</b>
        <span>95% {dated ? "credible" : "uncertainty"} interval</span>
      </div>
      <svg
        role="img"
        aria-label={label + " · " + num(active.value, 6) + " percent. Each vertical step is tenfold."}
        viewBox={"0 0 " + width + " 295"}
        onClick={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          const clicked = ((e.clientX - rect.left) / rect.width) * width;
          change(
            rows.reduce(
              (j, r, i) => (Math.abs(x(r) - clicked) < Math.abs(x(rows[j]) - clicked) ? i : j),
              0,
            ),
          );
        }}
      >
        {Array.from({ length: ceil - floor + 1 }, (_, i) => 10 ** (i + floor)).map((v) => (
          <g key={v}>
            <line x1={start} x2={end} y1={y(v)} y2={y(v)} />
            <text x={start - 11} y={y(v) + 5} textAnchor="end">
              {num(v)}%
            </text>
          </g>
        ))}
        {ticks
          .filter((r, i) => !dated || i === 0 || x(r) - x(ticks[i - 1]) > 90)
          .map((r) => (
            <text x={x(r)} y={bottom + 28} textAnchor={dated ? "end" : "middle"} key={at(r)}>
              {dated ? isoDate(r).slice(-8) : r.age}
            </text>
          ))}
        <polygon points={coords("low") + " " + coords("high", true)} />
        <polyline points={coords("value")} fill="none" strokeWidth="3.5" />
        {dated && rows.map((r) => <circle key={r.date} cx={x(r)} cy={y(r.value!)} r={3} />)}
        <path d={"M" + x(active) + " " + top + " V" + bottom} strokeDasharray="5 5" />
        <circle className="ft-marker" r={8} cx={x(active)} cy={y(active.value!)} />
      </svg>
      <small>
        {dated ? "Survey midpoints" : "Years of age"} · Log scale, each horizontal line is 10× the one
        below
      </small>
    </div>
  );
}
function Profile({ nav }: { nav: Nav }) {
  const s = ageSeries,
    age = valid(nav.q.age, unique(s.rows, "age"), "60"),
    r = s.rows[+age - 1];
  const choose = (i: number) => nav.set({ age: String(i + 1) });
  return (
    <>
      <section className="ft-hero">
        <div>
          <div className="vx-kicker">Before vaccination · 2020</div>
          <h2>Risk of death after infection</h2>
          <div className="ft-pick">
            <span>Age {age}</span>
            <input
              aria-label="Age in years"
              type="range"
              min="1"
              max="100"
              step="1"
              value={age}
              onChange={(e) => choose(+e.target.value - 1)}
            />
          </div>
          <div className="ft-rate" aria-live="polite">
            <strong>{fmt(r, s)}</strong>
            <span>
              About {million(r)} deaths
              <br />
              per million infections
            </span>
          </div>
          <p>
            95% uncertainty interval <b>{interval(r, s)}</b>
          </p>
          <p>
            These estimates include undiagnosed infections. They describe the international age pattern
            before vaccination, averaged across health histories.
          </p>
          {age === "1" && (
            <button className="ft-infant" onClick={() => nav.go("children")}>
              See the separate infant estimates <ArrowRight size={14} />
            </button>
          )}
        </div>
        <Curve rows={s.rows} index={+age - 1} change={choose} />
      </section>
      <div className="rw-gridcards">
        <Feature label="Age & health" title="0.156% vs 1.527%" onClick={() => nav.go("health")}>
          Ages 61–69 in Denmark’s second wave, without and with a recorded condition. See the 30-day
          estimates.
        </Feature>
        <Feature label="Children" title="7 per million" onClick={() => nav.go("children")}>
          Deaths per million estimated infections under age 20 in England, March 2020 to December 2021.
          See infants separately.
        </Feature>
        <Feature label="Later evidence" title="Winter 2023–24" onClick={() => nav.go("time")}>
          Explore changes over time in England and see how a different definition of death affects
          interpretation.
        </Feature>
      </div>
      <section className="rw-card">
        <Intro label="Reading the evidence" title="Which deaths, and out of how many?">
          The infection fatality ratio (IFR) divides deaths by all infections, including estimated missed
          infections. The fraction among people who tested positive depends on who got tested. A
          population rate also depends on how widely the infection spread.
        </Intro>
        <p>
          Age is one part of the picture. The pre-vaccine curve reaches its lowest estimate around age 7
          and rises sharply later in life. Health history, exposure, immunity, medical care and calendar
          period also matter. No single estimate here predicts today’s personal risk.
        </p>
        <p className="rw-note">
          The available studies do not report deaths and infections for every age × diagnosis
          combination. Use <b>Comorbidities</b> for the groups measured together, <b>Diagnoses</b> for
          individual conditions and <b>Death records</b> for what was recorded on certificates.
        </p>
        <Context s={s} nav={nav} />
      </section>
      <Spain nav={nav} />
    </>
  );
}
function Spain({ nav }: { nav: Nav }) {
  const sourceA = lookup("age-spain-confirmed"),
    sourceB = lookup("age-spain-excess");
  const metric = valid(nav.q.spain, ["confirmed", "excess"]);
  const s = metric === "confirmed" ? sourceA : sourceB;
  return (
    <section className="rw-card">
      <Intro label="Spain · first wave · 2020" title="Does the way we count deaths change the answer?">
        Among people living outside institutions, 19,228 confirmed deaths gave 0.83% per infection.
        Counting 24,778 excess deaths gave 1.07%. Excess deaths can include indirect effects and
        unrelated causes.
      </Intro>
      <Select
        label="Death definition"
        options={["confirmed", "excess"]}
        value={metric}
        change={(spain) => nav.set({ spain })}
        names={{ confirmed: "Laboratory-confirmed deaths", excess: "Excess deaths from all causes" }}
      />
      <Table caption={s.title} headers={["Age", "Male · 95% CI", "Female · 95% CI"]}>
        {unique(s.rows, "age").map((age) => (
          <tr key={age}>
            <th>{age}</th>
            {["Male", "Female"].map((sex) => (
              <td key={sex}>
                <Estimate s={s} r={s.rows.find((r) => r.age === age && r.sex === sex)!} />
              </td>
            ))}
          </tr>
        ))}
      </Table>
      <p>
        Percentages use estimated infections in each group. Published figures round to two decimal
        places. Check the counts when a rate rounds to zero.
      </p>
      <Context s={s} nav={nav} />
    </section>
  );
}
function Time({ nav }: { nav: Nav }) {
  const options = unique(
    trend.rows.filter((r) => r.date === "2023-02-12"),
    "age",
  );
  const group = valid(nav.q.group, options);
  const rows = trend.rows.filter((r) => r.age === group);
  const peak = rows.reduce((p, r) => (p.value! > r.value! ? p : r));
  const r = rows.find((r) => r.date === nav.q.date) ?? rows.at(-1)!;
  const winter = lookup("age-winter");
  return (
    <>
      <section className="rw-card">
        <Intro label="England · Ward et al." title="How risk changed within an age group">
          The study counted all deaths within 60 days of a positive PCR test. Some could be incidental.
          Changes in immunity, care, testing and circulating variants occurred together.
        </Intro>
        <div className="ft-split">
          <div>
            <div className="ft-inline">
              <Select
                label="Age band"
                value={group}
                options={options}
                change={(group) => nav.set({ group })}
              />
              <Select
                label="Survey midpoint"
                options={rows.map((r) => r.date!)}
                names={Object.fromEntries(rows.map((r) => [r.date!, isoDate(r)]))}
                value={r.date!}
                change={(date) => nav.set({ date })}
              />
            </div>
            <div className="ft-output" aria-live="polite">
              <strong>{fmt(r, trend)}</strong>
              <span>
                Estimated fatality per infection
                <br />
                {trend.interval} · {interval(r, trend)}
              </span>
            </div>
            <p>
              Highest estimate <b>{fmt(peak, trend)}</b> on {isoDate(peak)} ({interval(peak, trend)}).
              Last estimate <b>{fmt(rows.at(-1)!, trend)}</b> on {isoDate(rows.at(-1)!)}.
            </p>
          </div>
          <Curve
            rows={rows}
            index={rows.indexOf(r)}
            change={(i) => nav.set({ date: rows[i].date! })}
            dated
          />
        </div>
        <Context s={trend} nav={nav} />
      </section>
      <section className="rw-card">
        <Intro label="Separate study · England · UKHSA" title="Winter 2023–24">
          {winter.period}. {winter.numerator} This survey covers ages 3 and over and uses different age
          bands and a different death definition from the earlier study.
        </Intro>
        <Table
          headers={["Age", "Estimated IFR", "95% credible interval", "Per million infections"]}
          caption={winter.title}
        >
          {winter.rows.map((r) => (
            <tr key={r.age}>
              <th>{r.age}</th>
              <td>
                <b>{fmt(r, winter)}</b>
              </td>
              <td>{interval(r, winter)}</td>
              <td>{million(r)}</td>
            </tr>
          ))}
        </Table>
        <p>
          Very few events make the youngest estimate especially uncertain. The first row includes all age
          bands below it.
        </p>
        <Context s={winter} nav={nav} />
      </section>
    </>
  );
}

function Matrix({ nav }: { nav: Nav }) {
  const s = lookup("age-matrix");
  return (
    <section className="rw-card ft-matrix">
      <Intro
        label="Denmark · PCR-positive cases only · Feb–May 2020"
        title="Age and number of conditions among diagnosed cases"
      >
        Of 11,122 people with positive tests, 577 died from any cause from two days before through 30
        days after the first positive test. Early testing favoured severe cases. The percentages below
        use diagnosed cases as the denominator.
      </Intro>
      <h3>Number of recorded conditions</h3>
      <Table
        headers={["Age", "0", "1", "2", "3", "4+"]}
        caption="Case mortality by number of conditions"
      >
        {unique(s.rows, "age").map((age) => (
          <tr key={age}>
            <th>{age}</th>
            {s.rows
              .filter((r) => r.age === age)
              .map((r) => (
                <td
                  key={r.condition}
                  title={r.note}
                  style={
                    r.value == null
                      ? {}
                      : {
                          background:
                            "color-mix(in srgb, var(--btn) " +
                            Math.round(10 + Math.sqrt(r.value / 54) * 85) +
                            "%, white)",
                          color: r.value >= 19 ? "#fff" : "#102a31",
                        }
                  }
                >
                  {r.value == null ? "*" : fmt(r, s)}
                </td>
              ))}
          </tr>
        ))}
      </Table>
      <p>
        <b>*</b> The figure uses “0%” for either fewer than 0.5% deaths or an empty group. All
        percentages were rounded to whole numbers. No group sizes were reported in this figure.
      </p>
      <Context s={s} nav={nav} />
    </section>
  );
}
function Health({ nav }: { nav: Nav }) {
  const wave = valid(nav.q.wave, ["2", "1"]);
  const days = valid(nav.q.days, ["30", "60"]);
  const s = lookup("denmark-wave" + wave + "-" + days);
  const both = s.rows.filter((r) => r.sex === "Both");
  const omicron = lookup("denmark-omicron-" + days);
  const detected = lookup(omicron.id + "-cfr");
  return (
    <>
      <section className="rw-card">
        <Intro
          label="Denmark · deaths per estimated infection"
          title="With and without a recorded condition"
        >
          The study counted a hospital contact for any of 25 groups of conditions during the previous
          five years. Primary care diagnoses could be missed. The two groups share the same assumed
          infection prevalence within each age and region.
        </Intro>
        <div className="ft-inline">
          <Select
            label="Wave"
            value={wave}
            options={["1", "2"]}
            names={{ "1": "First · 2020", "2": "Second · 2020–21" }}
            change={(wave) => nav.set({ wave })}
          />
          <Select
            label="Death window"
            value={days}
            options={["30", "60"]}
            names={{ "30": "30 days", "60": "60 days" }}
            change={(days) => nav.set({ days })}
          />
        </div>
        <h3>{s.period} · estimates with 95% confidence intervals</h3>
        <Table headers={["Age", "None recorded", "At least one", "Estimate ratio¹"]} caption={s.title}>
          {unique(both, "age").map((age) => {
            const a = both.find((r) => r.age === age && r.condition === "No recorded comorbidity")!;
            const b = both.find((r) => r.age === age && r.condition === "Recorded comorbidity")!;
            return (
              <tr key={age}>
                <th>{age}</th>
                <td>
                  <Estimate s={s} r={a} />
                </td>
                <td>
                  <Estimate s={s} r={b} />
                </td>
                <td>{a.value && b.value ? num(b.value / a.value, 3) + "×" : "—"}</td>
              </tr>
            );
          })}
        </Table>
        <p>
          ¹ Ratio of point estimates, with a condition divided by without. Upper limits alone cannot
          establish a ratio. A zero-width interval in the first wave reflects how the authors calculated
          uncertainty and cannot exclude rare events. The comparison does not account for differences
          such as frailty within an age band.
        </p>
        <p className="rw-note">
          {s.numerator} If people with conditions were less exposed than blood donors, the analysis may
          have overestimated their infections and understated their fatality.
        </p>
        <h3>No recorded condition · by sex</h3>
        <p>These are the only ages with separate male and female estimates in the adjusted tables.</p>
        <Table
          caption="Fatality per infection by sex in Denmark"
          headers={["Age", "Female · 95% CI", "Male · 95% CI"]}
        >
          {s.rows
            .filter((r) => r.sex === "Female")
            .map((r) => (
              <tr key={r.age}>
                <th>{r.age}</th>
                <td>
                  <Estimate s={s} r={r} />
                </td>
                <td>
                  <Estimate s={s} r={s.rows.find((d) => d.sex === "Male" && d.age === r.age)!} />
                </td>
              </tr>
            ))}
        </Table>
        <Context s={s} nav={nav} />
      </section>
      <section className="rw-card">
        <Intro label="Denmark · Omicron · Jan–Mar 2022" title="The same deaths, two denominators">
          This later study looked only at residents without a recorded condition on a different, 12-group
          list. It counted deaths within {days} days of a positive PCR test. Vaccination was widespread.
        </Intro>
        <Table
          caption="Omicron denominators"
          headers={["Age", "Per infection · 95% CI", "Per case · 95% CI"]}
        >
          {omicron.rows
            .filter((r) => r.sex === "Both")
            .map((r) => (
              <tr key={r.age}>
                <th>{r.age}</th>
                <td>
                  <Estimate r={r} s={omicron} />
                </td>
                <td>
                  <Estimate
                    r={detected.rows.find((d) => d.sex === "Both" && d.age === r.age)!}
                    s={detected}
                  />
                </td>
              </tr>
            ))}
        </Table>
        <Context s={omicron} nav={nav} />
      </section>
      <Matrix nav={nav} />
      <section className="rw-card">
        <Intro label="Evidence gap" title="What can we say about people over 70?">
          A separate early Danish study estimated a 5.4% infection fatality ratio at 70+ using only 22
          antibody-positive retired donors. It provides no breakdown by condition. Applying the younger
          groups’ ratios to everyone over 70 would give unsupported precision.
        </Intro>
        <Notes id="denmark-intervals" />
        <Context s={lookup("denmark-retired")} nav={nav} />
      </section>
    </>
  );
}
function SearchField({
  value,
  placeholder,
  label,
  update,
}: {
  value: string;
  placeholder: string;
  label: string;
  update: (x: string) => void;
}) {
  return (
    <label className="rw-field">
      {label}
      <span className="rw-search">
        <Search size={16} />
        <input
          aria-label={label}
          type="search"
          value={value}
          onChange={(e) => update(e.target.value)}
          placeholder={placeholder}
        />
      </span>
    </label>
  );
}
function matches(r: Row, text: string) {
  const key = [r.condition, r.age, r.sex, r.date].join(" ").toLowerCase();
  return text
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .every((t) => key.includes(t));
}
const studies = [
  "conditions-open-risk",
  "conditions-open-full",
  "conditions-open-age",
  "conditions-open-bp",
  "conditions-open-renal",
  "conditions-q-risk",
  "conditions-q-hr",
  "conditions-q-validation",
  "denmark-cases",
  "denmark-cases-odds",
  "denmark-cases-adjustment",
].map(lookup);
const studyNames = Object.fromEntries(
  studies.map((s) => [s.id, s.study.split(" · ").at(-1) + " · " + s.title]),
);
function Diagnoses({ nav }: { nav: Nav }) {
  const search = nav.q.search ?? "diabetes",
    id = valid(nav.q.model, ["all", ...studies.map((s) => s.id)]);
  const groups = studies
    .filter((s) => id === "all" || s.id === id)
    .map((s) => ({ s, rows: s.rows.filter((r) => matches(r, search)) }))
    .filter((g) => g.rows.length);
  return (
    <>
      <section className="rw-card">
        <Intro
          label="England & Denmark · named conditions"
          title="How does an individual diagnosis change the comparison?"
        >
          Search all reported groups, including severity, treatments and overlapping conditions.
          OpenSAFELY starts with registered adults. QCOVID4 and the early Danish cohort start with people
          who tested positive. None supplies the number infected for each diagnosis.
        </Intro>
        <div className="ft-inline">
          <SearchField
            label="Find a diagnosis or group"
            value={search}
            update={(search) => nav.set({ search })}
            placeholder="All conditions"
          />
          <Select
            label="Cohort and analysis"
            options={["all", ...studies.map((s) => s.id)]}
            value={id}
            change={(model) => nav.set({ model })}
            names={{ all: "Across cohorts", ...studyNames }}
          />
        </div>
        <div className="ft-tags">
          {["diabetes", "kidney", "asthma", "cancer", "hypertension", "dementia", "BMI", ""].map(
            (search) => (
              <button key={search} onClick={() => nav.set({ search, model: "all" })}>
                {search || "Show all"}
              </button>
            ),
          )}
        </div>
        <p className="rw-note">
          An observed percentage includes differences in age and other risks. A hazard ratio (HR)
          compares the rate of death during follow-up. An odds ratio (OR) compares the odds of death. A
          ratio of 1 means equal hazards or odds. Do not multiply these ratios by an infection fatality
          estimate.
        </p>
        <b aria-live="polite">
          {groups.reduce((k, g) => k + g.rows.length, 0)} matching rows · {groups.length} analyses
        </b>
        {!groups.length && (
          <p>
            Try a shorter term or select a different cohort. The name and level of detail vary across
            studies.
          </p>
        )}
      </section>
      {groups.map(({ s, rows }) => (
        <section className="rw-card" key={s.id}>
          <Intro label={s.study + " · " + s.period} title={s.title}>
            {s.numerator} {s.denominator}
          </Intro>
          <p>{s.unit === "ratio" ? s.method : s.limitations}</p>
          <Rows rows={rows} s={s} />
          <Context nav={nav} s={s} />
        </section>
      ))}
      <section className="rw-card">
        <Intro label="Interpretation" title="Why definitions and adjustment matter" />
        <Notes id="conditions-bp" />
        <Notes id="conditions-q-gap" />
        <Notes id="denmark-case-history" />
      </section>
    </>
  );
}
function Children({ nav }: { nav: Nav }) {
  const infection = lookup("age-child-ifr"),
    cases = lookup("age-child-cases"),
    pop = lookup("age-child-population"),
    health = lookup("age-child-health");
  return (
    <>
      <section className="rw-card">
        <Intro
          label="England · March 2020 to December 2021"
          title="What happened after a positive test in people under 20?"
        >
          Reviewers examined 185 deaths within 100 days of a positive test. They judged COVID-19 to have
          contributed to 81 deaths and attributed the other 104 to other causes. Counting all 185 as
          deaths caused by COVID-19 would give a different answer.
        </Intro>
        <div className="ft-bar">
          <span style={{ width: (100 * 81) / 185 + "%" }}>81 contributed</span>
          <span>104 other causes</span>
        </div>
        <h3>The same deaths per million in three different groups</h3>
        <Table
          headers={[
            "Age",
            "Deaths",
            "Per million infections",
            "Per million cases",
            "Per million residents",
          ]}
          caption="Under 20 · deaths per million by denominator"
        >
          {infection.rows.map((r, i) => (
            <tr key={r.age}>
              <th>{r.age}</th>
              <td>{r.deaths}</td>
              {[r, cases.rows[i], pop.rows[i]].map((d, j) => (
                <td key={j}>
                  <b>{million(d)}</b>
                  <small>of {count(d.base)}</small>
                </td>
              ))}
            </tr>
          ))}
        </Table>
        <p>
          Infections are modelled, cases were confirmed by testing and the resident count is a population
          snapshot. The population column covers the entire 22 months. Infant and other small counts are
          especially uncertain.
        </p>
        <Context s={infection} nav={nav} />
      </section>
      <section className="rw-card">
        <Intro label="Clinical review" title="Pre-existing conditions among the 81 deaths">
          The 61 children and young people with a recorded condition include the three subgroups indented
          below. Without infection totals for each subgroup we cannot calculate its infection fatality
          ratio.
        </Intro>
        <Table caption="Conditions among children who died" headers={["Group", "Deaths", "Share of 81"]}>
          {[1, 0, 2, 3, 4].map((i) => {
            const r = health.rows[i];
            return (
              <tr key={i}>
                <th>
                  {i >= 2 ? "↳  " : ""}
                  {r.condition}
                </th>
                <td>{r.deaths}</td>
                <td>{fmt(r, health)}</td>
              </tr>
            );
          })}
        </Table>
        <Context s={health} nav={nav} />
        <Notes id="age-dates" />
      </section>
      <Germany nav={nav} />
    </>
  );
}
function Germany({ nav }: { nav: Nav }) {
  const s = lookup("germany-children");

  return (
    <section className="rw-card">
      <Intro label={"Germany · " + s.period} title="Children without a recorded condition">
        The study estimated infections separately for children without a known condition. It applied the
        same antibody prevalence to each age group and estimated the fraction without conditions from
        hospital data. A group with no observed deaths can still have a nonzero underlying risk.
      </Intro>
      <Rows s={s} rows={s.rows} />
      <p>{s.limitations}</p>
      <Context s={s} nav={nav} />
    </section>
  );
}
function Hospital({ nav }: { nav: Nav }) {
  const s = lookup("hospital-presence"),
    a = lookup("hospital-named"),
    b = lookup("hospital-known");
  return (
    <section className="rw-card">
      <Intro
        label="NHS England · hospital reporting through 29 March 2023"
        title="What did hospitals record about patients who died?"
      >
        These 140,145 deaths occurred in hospital among patients who tested positive. The counts exclude
        people who died elsewhere and include patients for whom COVID-19 may have been incidental. There
        is no denominator of infected people who survived.
      </Intro>
      <Table
        caption={s.title}
        headers={["Age", "At least one", "None recorded", "Total", "Share with none"]}
      >
        {s.rows
          .filter((r) => r.condition === "None recorded")
          .map((r) => (
            <tr key={r.age}>
              <th>{r.age}</th>
              <td>
                {count(
                  s.rows.find((v) => v.age === r.age && v.condition === "At least one condition")!
                    .deaths,
                )}
              </td>
              <td>{count(r.deaths)}</td>
              <td>{count(r.base)}</td>
              <td>{fmt(r, s)}</td>
            </tr>
          ))}
      </Table>
      <Context s={s} nav={nav} />
      <h3>Specific conditions · all ages combined</h3>
      <p>
        Each field has its own start date. The last column excludes patients whose status for that field
        was unknown. Multiple conditions can be recorded for the same death.
      </p>
      <Table
        caption="Hospital deaths by recorded condition"
        headers={["Condition", "Deaths", "All eligible", "Known status only"]}
      >
        {a.rows.map((r) => {
          const known = b.rows.find((d) => d.condition === r.condition)!;
          return (
            <tr key={r.condition}>
              <th>{r.condition}</th>
              <td>{count(r.deaths)}</td>
              <td>
                {fmt(r, a)}
                <small>of {count(r.base)}</small>
              </td>
              <td>
                {fmt(known, b)}
                <small>of {count(known.base)}</small>
              </td>
            </tr>
          );
        })}
      </Table>
      <Notes id="hospital-missing" />
      <Context s={a} nav={nav} />
    </section>
  );
}
function Records({ nav }: { nav: Nav }) {
  const periods = ["2020", "2021", "2022", "2023h1"].map((p) => lookup("certificates-single-" + p));
  const ages = unique(periods[0].rows, "age");
  const age = valid(nav.q.age, ages);
  const releases = series.filter((s) => s.id.startsWith("certificates-burden-"));
  const s = lookup(
    valid(
      nav.q.release,
      releases.map((r) => r.id),
      "certificates-burden-2021",
    ),
  );
  const group = valid(nav.q.band, unique(s.rows, "age"));
  const sex = valid(nav.q.sex, unique(s.rows, "sex"));
  const named = lookup(s.id.replace("burden", "named"));
  const rows = (s: Series) => s.rows.filter((r) => r.age === group && r.sex === sex);
  return (
    <>
      <section className="rw-card">
        <Intro
          label="England & Wales · registrations"
          title="When did COVID-19 start the sequence leading to death?"
        >
          The underlying cause started the chain of events. A mention anywhere on the certificate
          includes underlying causes and contributing conditions. These counts describe certificates.
          They cannot tell us how many people were infected.
        </Intro>
        <Select label="Age at death" options={ages} value={age} change={(age) => nav.set({ age })} />
        <Table
          caption="COVID-19 as underlying cause by age"
          headers={["Registration period", "Underlying cause", "Any mention", "Share underlying"]}
        >
          {periods.map((t, i) => {
            const r = t.rows.find((r) => r.age === age)!;
            return (
              <tr key={t.id}>
                <th>
                  {t.period}
                  {i > 1 ? " *" : ""}
                </th>
                <td>{count(r.deaths)}</td>
                <td>{count(r.base)}</td>
                <td>{fmt(r, t)}</td>
              </tr>
            );
          })}
        </Table>
        <p>
          * Provisional publication. A dash means there were no mentions in this group. Small counts can
          move these shares sharply.
        </p>
        <Context s={periods[2]} nav={nav} />
      </section>
      <section className="rw-card">
        <Intro label="Separate ONS release" title="Which conditions were recorded before COVID-19?">
          These broader age bands refer to non-neonatal deaths where COVID-19 was the underlying cause.
          The number of recorded conditions cannot establish how healthy someone was before infection.
        </Intro>
        <div className="ft-inline">
          <Select
            label="Registration period"
            options={releases.map((r) => r.id)}
            names={Object.fromEntries(releases.map((r) => [r.id, r.period]))}
            value={s.id}
            change={(release) => nav.set({ release, sex: "Both" })}
          />
          <Select
            label="Age group"
            options={unique(s.rows, "age")}
            value={group}
            change={(band) => nav.set({ band })}
          />
          <Select
            label="Recorded sex"
            options={unique(s.rows, "sex")}
            value={sex}
            change={(sex) => nav.set({ sex })}
          />
        </div>
        <Table
          caption="Number of pre-existing conditions"
          headers={["Conditions", "Deaths", "Share of " + count(rows(s)[0].base)]}
        >
          {rows(s).map((r) => (
            <tr key={r.condition}>
              <th>{r.condition}</th>
              <td>{count(r.deaths)}</td>
              <td>
                <span className="ft-meter">
                  <i style={{ width: r.value + "%" }} />
                </span>
                {fmt(r, s)}
              </td>
            </tr>
          ))}
        </Table>
        <p>{s.method}</p>
        <Context s={s} nav={nav} />
        <h3>
          Recorded conditions · {group} · {sex}
        </h3>
        <p>
          {named.denominator} A person can appear under multiple diagnoses. These shares do not add to
          100%.
        </p>
        <Rows rows={rows(named)} s={named} />
        <Context s={named} nav={nav} />
        <Notes id="certificates-release" />
      </section>
      <Hospital nav={nav} />
    </>
  );
}

function Rows({ s, rows, locator = false }: { s: Series; rows: Row[]; locator?: boolean }) {
  const hasCounts = s.rows.some((r) => r.deaths != null || r.base != null);
  const hasCI = s.rows.some((r) => r.high != null);
  const hasNotes = rows.some((r) => r.note);
  const label = s.measure === "CFR" ? "Case fatality" : s.measure;
  return (
    <Table
      caption={s.title}
      headers={[
        "Group",
        ...(hasCounts ? ["Deaths / base"] : []),
        label,
        ...(hasCI ? [s.interval] : []),
        ...(hasNotes || locator ? [locator ? "Location & notes" : "Notes or reference"] : []),
      ]}
    >
      {rows.map((r, i) => (
        <tr key={i}>
          <th scope="row">
            {r.condition === "All" ? r.age : r.condition}
            <small>
              {[r.condition !== "All" && r.age, r.sex !== "Both" && r.sex, r.date]
                .filter(Boolean)
                .join(" · ")}
            </small>
          </th>
          {hasCounts && (
            <td>
              {count(r.deaths)} / {count(r.base)}
            </td>
          )}
          <td>
            <b>{fmt(r, s)}</b>
            {r.recalculated != null && r.value === 0 && !!r.deaths && (
              <small>≈ {num(r.recalculated)}% from counts</small>
            )}
          </td>
          {hasCI && <td>{interval(r, s)}</td>}
          {(hasNotes || locator) && (
            <td className="ft-locator">
              {locator && <b>{r.at}</b>}
              {r.note && <small>{r.note}</small>}
            </td>
          )}
        </tr>
      ))}
    </Table>
  );
}
function Audit({ nav }: { nav: Nav }) {
  return (
    <>
      <section className="rw-card">
        <Intro label="Methods & evidence quality" title="What can the records establish?">
          This is a targeted comparison of historical studies with identifiable age groups, conditions or
          death definitions. The studies reuse some populations. We keep their separate denominators and
          avoid pooling overlapping cohorts. Discrepancies warrant investigation and do not by themselves
          establish intent.
        </Intro>
        <p className="rw-note">
          The published data leave important gaps. These include infection counts by single age and
          diagnosis, frailty, care-home residence, prior immunity and precise timing of treatment. This
          review cannot independently certify each cause of death or establish a current global risk.
        </p>
        {findings.map((f) => (
          <details key={f.id} className="ft-finding">
            <summary>{f.title}</summary>
            <p>
              <b>{f.summary}</b> {f.evidence}
            </p>
            <p>
              {f.interpretation} {f.limitations}
            </p>
            <Refs refs={f.refs} />
            <div className="ft-tags">
              {f.seriesIds.map((series) => (
                <button key={series} onClick={() => nav.go("data", { series })}>
                  {lookup(series).title} <ArrowRight size={14} />
                </button>
              ))}
            </div>
          </details>
        ))}
      </section>
      <section className="rw-card">
        <Intro label="Source register" title={sources.length + " archived files"}>
          Follow the publisher links to the original studies and datasets. File identifiers and SHA-256
          checksums refer to the archived copies.
        </Intro>
        {sources.map((s) => (
          <details key={s.id} className="ft-finding">
            <summary>
              {s.issuer} · {s.title}
            </summary>
            <p>
              <a href={s.url} target="_blank" rel="noreferrer">
                Open source <ArrowUpRight size={15} />
              </a>{" "}
              · {s.date} · {s.file}
            </p>
            <code>{archive.find((f) => f.id === s.id)?.sha256}</code>
          </details>
        ))}
      </section>
    </>
  );
}
function Data({ nav }: { nav: Nav }) {
  const s = lookup(nav.q.series) ?? ageSeries;
  const options = (key: "age" | "sex") => ["Any", ...unique(s.rows, key)];
  const age = valid(nav.q.age, options("age")),
    sex = valid(nav.q.sex, options("sex"));
  const rows = s.rows.filter(
    (r) =>
      (age === "Any" || age === r.age) &&
      (sex === "Any" || sex === r.sex) &&
      matches(r, nav.q.search ?? ""),
  );
  return (
    <section className="rw-card">
      <Intro
        label={count(total) + " observations · " + series.length + " series"}
        title="Inspect the published groups"
      >
        Follow an estimate back to a page, table, row or cell. A dash marks an unavailable or undefined
        result. The base is the group used as the denominator, which can itself be estimated.
      </Intro>
      <Select
        label="Evidence series"
        value={s.id}
        options={series.map((s) => s.id)}
        names={Object.fromEntries(series.map((s) => [s.id, s.title + " · " + s.measure]))}
        change={(series) => nav.set({ series, age: "", sex: "", search: "" })}
      />
      <div className="ft-inline">
        <Select label="Age" options={options("age")} value={age} change={(age) => nav.set({ age })} />
        <Select label="Sex" options={options("sex")} value={sex} change={(sex) => nav.set({ sex })} />
        <SearchField
          label="Search group or date"
          value={nav.q.search ?? ""}
          update={(search) => nav.set({ search })}
          placeholder="Condition, age or date"
        />
      </div>
      <h3>
        {s.country} · {s.period} · {s.measure} {unit(s)}
      </h3>
      <p>
        {s.numerator} <b>Denominator</b> · {s.denominator}
      </p>
      <Context key={s.id} s={s} />
      <div className="ft-tags">
        <b aria-live="polite">
          {rows.length} of {s.rows.length} rows
        </b>
        <button onClick={() => nav.set({ age: "", sex: "", search: "" })}>Clear filters</button>
      </div>
      {rows.length ? (
        <Rows rows={rows} s={s} locator />
      ) : (
        <p>No published group matches this selection. Clear filters to inspect available strata.</p>
      )}
    </section>
  );
}

const views = {
  age: Profile,
  time: Time,
  health: Health,
  diagnoses: Diagnoses,
  children: Children,
  records: Records,
  audit: Audit,
  data: Data,
};
function query() {
  return typeof window === "undefined" ? {} : Object.fromEntries(new URLSearchParams(location.search));
}
export default function FatalityReport({ portable = false }: { portable?: boolean }) {
  const [q, setQ] = useState<Q>(query);
  const tab = valid(q.section, keys(sections)) as Tab,
    View = views[tab];
  useEffect(() => {
    const read = () => setQ(query());
    window.addEventListener("popstate", read);
    return () => window.removeEventListener("popstate", read);
  }, []);
  function change(section: Tab, p: Q, push: boolean) {
    const next = { ...p, view: "fatality", section };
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
    <article className="vx rw ft">
      <div className="vx-screen">
        <div className="vx-heading">
          <div>
            <div className="vx-kicker">
              Mortality review <span /> 2020 – March 2024
            </div>
            <h1>COVID-19 mortality by age and health</h1>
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
              <a className="vx-pdf" href="/static/covid-mortality.pdf" download="COVID-mortality.pdf">
                <FileText size={16} />
                Download PDF
              </a>
            )}
          </div>
        </div>
        <div className="vx-tabs" role="group" aria-label="Mortality sections">
          {(keys(sections) as Tab[]).map((k) => (
            <button key={k} aria-pressed={tab === k} onClick={() => nav.go(k)}>
              {sections[k]}
            </button>
          ))}
        </div>
        <View nav={nav} />
      </div>
      <FullPrint />
    </article>
  );
}
