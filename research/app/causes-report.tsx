"use client";
import { useEffect, useState, memo, type ReactNode } from "react";
import { ArrowDownToLine, FileText, Printer } from "lucide-react";
import { Article, Card, Grid } from "./ade-report";
import dates from "../data/causes/dates.json";
import tables from "../data/causes/tables.json";
import cardiac from "../data/causes/cardiac.json";
import neuro from "../data/causes/neuro.json";
import sudden from "../data/causes/sudden.json";
import thai from "../data/causes/thailand.json";

const topics = [
  "Cardiac deaths",
  "Autopsies",
  "Clots & brain",
  "Unexplained deaths",
  "Czech timing",
  "Data audit",
];
const num = (n: number) => n.toLocaleString("en-US");
const fx = (n: number | null) => (n == null ? "—" : n.toFixed(2));
type Ratio = { ratio: number; low: number; high: number };
const ci = (r: Ratio) => fx(r.ratio) + " (" + fx(r.low) + "–" + fx(r.high) + ")";
const [ons, vsd, fl] = tables.sources;
function Links({ list }: { list: { label: string; url: string }[] }) {
  return (
    <div className="ad-links">
      {list.map((s) => (
        <a target="_blank" rel="noreferrer" key={s.url} href={s.url}>
          {s.label} ↗
        </a>
      ))}
    </div>
  );
}
type Paper = (typeof neuro)[number];
const review = (item: Paper, level: string) => <Article key={item.title} item={{ ...item, level }} />;
function Select({
  label,
  items,
  choice,
  on,
}: {
  label: string;
  items: string[];
  choice: string;
  on: (next: string) => void;
}) {
  return (
    <label className="rw-field">
      {label}
      <select aria-label={label} value={choice} onChange={(e) => on(e.target.value)}>
        {items.map((x) => (
          <option key={x}>{x}</option>
        ))}
      </select>
    </label>
  );
}
const fNote =
  "The Florida analysis uses the last vaccination before death and any mention of ICD-10 I30–I52. The US Vaccine Safety Datalink (VSD) study uses the underlying cause I00–I09, I11, I13 or I20–I51. It models dose one and dose two separately. The studies do not estimate the same risk.";
function Forest({ days = 28, endpoint = "Cardiac" }: { days?: number; endpoint?: string }) {
  const rows = tables.us.filter((x) => x.outcome === endpoint && x.days === days);
  const scale = (v: number) => v * 80 + "%";
  return (
    <section className="cs-forest">
      <div className="cs-banner">
        <span>US surveillance · days 0–{days - 1}</span>
        <span>Relative incidence (95% CI)</span>
      </div>
      {rows.map((x) => (
        <div key={x.product + x.dose} className="cs-line">
          <span>
            {x.product} · {x.dose}
          </span>
          <i aria-hidden>
            <b style={{ left: scale(x.low), width: scale(x.high - x.low) }} />
            <em style={{ left: scale(x.ratio) }} />
          </i>
          <strong>{ci(x)}</strong>
        </div>
      ))}
      <div className="cs-line cs-scale">
        <span>Product · dose</span>
        <i>
          <span>0</span>
          <span>0.5</span>
          <span>1</span>
        </i>
        <span>1 = equal incidence</span>
      </div>
    </section>
  );
}
function US() {
  const [dur, setDur] = useState("0–27");
  const [endpoint, setEndpoint] = useState("Cardiac");
  return (
    <>
      <div className="cp-controls">
        <Select
          label="US cause of death"
          items={Array.from(new Set(tables.us.map((x) => x.outcome)))}
          choice={endpoint}
          on={setEndpoint}
        />
        <Select label="Days after vaccination" choice={dur} items={["0–27", "0–13"]} on={setDur} />
      </div>
      <Forest days={dur === "0–27" ? 28 : 14} endpoint={endpoint} />
      <p className="cs-meta">
        Each estimate compares the selected days with time outside the risk intervals in the same study.
        The analysis includes day zero and ends dose-one time at dose two. Six of eight sites supplied
        cardiac causes. Illness can delay vaccination and reduce observed early mortality. The study
        could not resolve cardiac risk in young men separately.
      </p>
      <Links list={[vsd]} />
    </>
  );
}
function England() {
  const e = tables.england;
  const doses = ["First", "Second", "Third", "All"];
  const groups = ["12-17", "18-24", "25-29", "Female", "Male"];
  const cell = (table: number, group: string, product: string, dose: string, period = "Weeks 1-12") => {
    const r = e.find(
      (x) =>
        x.table === table &&
        x.group === group &&
        x.product === product &&
        x.dose === dose &&
        x.period === period,
    );
    return r ? ci(r) : "—";
  };
  return (
    <>
      <h3>England · cardiac deaths at ages 12–29</h3>
      <Grid
        heads={["Week", ...doses.map((x) => (x === "All" ? "All doses" : x + " dose"))]}
        rows={[1, 2, 3, 4].map((w) => [
          w,
          ...doses.map((d) => cell(7, "Persons", "All", d, "Week " + w)),
        ])}
      />
      <p>
        Every first-four-week interval includes one. These are separate weekly estimates, with wide
        uncertainty. The public data do not establish which week includes the injection date.
      </p>
      <h3>Longer follow-up · weeks 1–12</h3>
      <Grid
        heads={["Group", "First dose", "Second dose", "Third dose"]}
        rows={groups.map((g) => [
          g.replace("-", "–"),
          ...doses.slice(0, 3).map((d) => cell(8, g, "All", d)),
        ])}
      />
      <Grid
        heads={["Sex", "Platform", "First dose", "Second dose"]}
        rows={["Female", "Male"].flatMap((g) =>
          ["mRNA", "not mRNA or unknown"].map((product) => [
            g,
            product === "mRNA" ? product : "Non-mRNA or unknown",
            ...doses.slice(0, 2).map((d) => cell(9, g, product, d)),
          ]),
        )}
      />
      <p>
        ONS counted any certificate mentioning I30–I52. Values are relative incidence (95% CI) compared
        with subsequent weeks. The age and sex rows are separate analyses. The non-mRNA group includes
        unknown products.
      </p>
      <Links list={[ons]} />
    </>
  );
}
function Florida() {
  const subset = tables.florida.filter((r) => r.age === "18–39");
  return (
    <>
      <h3>Florida · cardiac deaths at ages 18–39</h3>
      <Grid
        heads={["Sex", "Type", "Days 0–27", "Days 28–174", "Crude ratio¹", "Published (95% CI)"]}
        rows={subset.map((r) => [
          r.sex,
          r.product,
          r.early,
          r.late,
          fx((r.early * 147) / (r.late * 28)),
          ci(r),
        ])}
      />
      <p>
        ¹ We divided events per 28 days by events per 147 days, using Florida’s fixed 25 weeks of
        observation per case. Among men who received mRNA vaccines, 20 early and 52 later deaths give
        2.02 before adjustment. Florida reported 1.84 after modeling. The small female subgroups use
        crude estimates.
      </p>
      <p>{fNote}</p>
      <p>
        Florida excluded documented infection, COVID-associated deaths and booster recipients. If someone
        dies soon after a first dose, they can never receive the second. Choosing the final dose
        retrospectively can concentrate early deaths. Individual records were unavailable for re-fitting
        the models.
      </p>
      <Links list={[fl, vsd]} />
    </>
  );
}
function Audit() {
  return (
    <>
      <h3>Two checks on the Florida report</h3>
      <p>
        <b>Vaccine group.</b> Page 3 of the later US study describes Florida’s 1.97 as the estimate for
        men aged 18–39 who received mRNA vaccines. Florida table 2 gives 1.97 for all types and 1.84 for
        mRNA. Both intervals exclude one.
      </p>
      <p>
        <b>Follow-up columns.</b> Among 22 groups in Florida tables 2–3, one fails the check against the
        stated observation periods. Table 3 lists 578 women with non-mRNA or unknown vaccination. The two
        durations appear reversed.
      </p>
      <Grid
        heads={["Period", "Cases", "Days each", "Expected days", "Printed days²"]}
        rows={[
          ["Early", 578, 28, "16,184", "84,970"],
          ["Later", 578, 147, "84,966", "16,180"],
        ]}
      />
      <p>
        ² Converted from thousands of days. Swapping the two values reconciles both to reporting
        precision. The audit cannot establish which inputs the analysts used. Neither discrepancy by
        itself demonstrates misconduct.
      </p>
      <Links list={[fl, vsd]} />
    </>
  );
}
function Clock() {
  return (
    <>
      <h3>How the choice of injection date changes the count</h3>
      <p>
        We held the Czech deaths fixed. We selected adults who first received Pfizer or Moderna by 8
        December 2021 and died on days 0–174 after that dose. We counted deaths within 28 days of the
        first dose, then within 28 days of the most recent dose of any type.
      </p>
      <Grid
        heads={["Sex", "Age in 2021", "Deaths", "Near first", "Near latest", "Moved into 0–27"]}
        rows={dates.clock.map((r) => r.map((v) => (typeof v === "number" ? num(v) : v)))}
      />
      <p>
        For men aged 18–39, changing the date moved 28 of the same 223 deaths into the early window. The
        second rule gives multiple opportunities to qualify. This exercise examines classification alone.
        It uses all causes and retains boosters, so it cannot reproduce Florida’s cardiac result or
        quantify its bias.
      </p>
      <Links list={[{ label: "Czech dates", url: dates.source.url }]} />
    </>
  );
}
function Signal() {
  return (
    <section className="cs-call">
      <b>Two signals deserve separate scrutiny</b>
      <p>
        Florida found higher cardiac mortality in men aged 18–39 in the 28 days starting with their last
        mRNA dose. England found higher cardiac mortality over 12 weeks in females aged 12–29 after a
        first non-mRNA or unknown dose. Neither estimate identifies a particular manufacturer.
      </p>
    </section>
  );
}

const studies = ["South Korea", "Heidelberg", "Bangkok"];
const groups = [cardiac.reviews[0], cardiac.reviews[1], thai.review];
type Entry = {
  age: number;
  sex: string;
  product: string;
  dose: number;
  day: number | null;
  timing?: string;
  attribution?: string;
  caseNo?: number;
  finding?: string;
};
const series: Entry[][] = [cardiac.korea, cardiac.heidelberg, thai.cases.filter((r) => r.day <= 27)];
function CaseGrid({ index, records = series[index] }: { index: number; records?: Entry[] }) {
  const bangkok = index === 2;
  return (
    <Grid
      heads={[
        "Source row",
        "Sex",
        "Age",
        bangkok ? "Dose" : "Vaccine · dose",
        "Time",
        bangkok ? "Selected findings" : "Assessment",
      ]}
      rows={records.map((r) => [
        r.caseNo ?? series[index].indexOf(r) + 1,
        r.sex,
        r.age,
        bangkok ? r.dose : r.product + " · " + r.dose,
        r.timing ?? "Day " + r.day,
        r.finding ?? r.attribution ?? "Attributed",
      ])}
    />
  );
}
function Autopsies() {
  const [choice, set] = useState(studies[0]),
    [sex, bySex] = useState("Both"),
    [age, byAge] = useState("All ages"),
    [dose, byDose] = useState("All doses"),
    [brand, byBrand] = useState("All products");
  const index = studies.indexOf(choice);
  function clear() {
    bySex("Both");
    byAge("All ages");
    byDose("All doses");
    byBrand("All products");
  }
  const rows = series[index].filter(
    (r) =>
      (sex === "Both" || sex === r.sex) &&
      (dose === "All doses" || Number(dose) === r.dose) &&
      (age === "All ages" || age === (r.age < 40 ? "Under 40" : r.age < 60 ? "40–59" : "60+")) &&
      (brand === "All products" || brand === r.product),
  );
  return (
    <>
      <div className="oa-callout">
        <b>Selected cases with published timelines</b>
        <p>
          These series answer different questions. South Korea selected sudden deaths attributed to
          myocarditis. Heidelberg selected unexpected deaths with cardiac inflammation. Bangkok reported
          deaths with a range of findings. No common population denominator exists.
        </p>
      </div>
      <Card title="Examine the autopsy records">
        <div className="cp-controls">
          <Select
            label="Series"
            items={studies}
            choice={choice}
            on={(v) => {
              set(v);
              clear();
            }}
          />
          <Select
            label="Product"
            items={["All products", ...new Set(series[index].map((r) => r.product))]}
            choice={brand}
            on={byBrand}
          />
          <Select
            label="Dose"
            items={["All doses", ...new Set(series[index].map((r) => String(r.dose)))]}
            choice={dose}
            on={byDose}
          />
          <Select label="Age" items={["All ages", "Under 40", "40–59", "60+"]} choice={age} on={byAge} />
          <Select label="Sex" items={["Both", "Female", "Male"]} choice={sex} on={bySex} />
        </div>
        <p className="cs-filter" aria-live="polite">
          <b>
            {rows.length} of {series[index].length} cases
          </b>{" "}
          · {choice} · days 0–27 <button onClick={clear}>Reset filters</button>
        </p>
        {index === 2 && (
          <p>
            All rows below follow AstraZeneca. Rows 12, 19 and 33 fall after day 27 and remain in the
            evidence download.
          </p>
        )}
        {rows.length ? (
          <CaseGrid index={index} records={rows} />
        ) : (
          <p>No case matches these filters. A missing case here cannot establish zero risk.</p>
        )}
        <p>
          Source row follows the original table order. Time can refer to discovery of death. A finding is
          a reported observation, and the assessment reflects the authors’ judgment. The full-series
          summaries below stay fixed when filtering.
        </p>
      </Card>
      <div className="ad-papers">
        {review(groups[index], "Full series")}
        {review(cardiac.reviews[2], "Registry context")}
      </div>
    </>
  );
}
function Clots() {
  return (
    <>
      <h3>Documented AstraZeneca timelines</h3>
      <Grid
        heads={["Source", "Sex", "Age", "Dose", "Death or discovery", "Findings"]}
        rows={[
          ["Italy 1", "Male", 50, "Unclear", "Day 16¹", "Clotting and brain bleed"],
          ["Italy 2", "Female", 37, "Unclear", "Day 24", "Clotting and brain bleed"],
          ["Case report", "Male", 70, 1, "Day 25", "Cerebral clots and bleeding"],
        ]}
      />
      <p>
        ¹ The first report gives inconsistent dates. Both possible dates fall in the window. We did not
        assign a dose number without documentation.
      </p>
    </>
  );
}
function Japan() {
  return (
    <>
      <h3>Japanese surveillance · Pfizer dose one</h3>
      <Grid
        heads={["Report", "Sex", "Age", "Death or discovery", "Assessment"]}
        rows={[
          [1, 61, 3],
          [2, 26, 4],
          [3, 72, 5],
          [6, 69, 9],
        ].map(([i, a, d]) => [i, "Female", a, "Day " + d, "Causation undetermined"])}
      />
      <p>
        These are four selected suspected hemorrhage reports. Onset, discovery and death can occur on
        different dates. The ministry records an event date that may precede death.
      </p>
    </>
  );
}
function Unknown() {
  return (
    <>
      <h3>What does “unexplained” mean?</h3>
      <p>
        An unresolved cause after autopsy differs from a missing certificate, an out-of-hospital death
        with no cause available to researchers, or a death that remains under investigation. A cardiac
        arrest describes the heart stopping. By itself it does not identify the disease or the trigger.
      </p>
    </>
  );
}
type R = (number | null)[];
const lookup = new Map(dates.rows.map((r) => [r.slice(0, 6).join(), r]));
const get = (p = 0, d = 0, a = 0, s = 0, l = 0, h = 27) => lookup.get([p, d, a, s, l, h].join());
const headers = ["Days", "Deaths", "Person-days", "V rate", "U rate", "Ratio (95% CI)"];
const fields = ["Vaccine", "Dose", "Age in 2021", "Sex"];
const windows = [
  [0, 0],
  [0, 6],
  [7, 13],
  [14, 20],
  [21, 27],
  [0, 27],
];
const ttl = (r: R, i: number) => Number(r[i]) + Number(r[i + 4]);
function line(label: string, r?: R) {
  return r
    ? [
        label,
        num(ttl(r, 6)),
        num(ttl(r, 7)),
        fx(r[13]),
        fx(r[14]),
        r[15] == null
          ? "—"
          : fx(r[15]) + (r[16] == null ? " *" : " (" + fx(r[16]) + "–" + fx(r[17]) + ")"),
      ]
    : [label, "—", "—", "—", "—", "—"];
}
function RateNotes() {
  return (
    <>
      <p>
        V and U are weighted deaths per million person-days for vaccinated and still-unvaccinated time on
        matching calendar days, birth years and sex. Counts include unmatched exposed time. Day zero is
        part of days 0–6. A dash means unavailable. An asterisk marks fewer than ten deaths in either
        group or no interval.
      </p>
      <p>
        Among 792 overlapping selections for days 0–27, 284 had calculable intervals. None of those 284
        had a ratio over one. Another 42 estimates exceeded one with sparse data. These results cannot
        rule out rare causes of death or establish immediate protection.
      </p>
    </>
  );
}
function Czech() {
  const [ix, change] = useState([0, 0, 0, 0]);
  const select = (index: number, value: string) =>
    change(ix.map((v, k) => (k === index ? dates.labels[k].indexOf(value) : v)));
  const rows = windows.map(([l, h]) => get(ix[0], ix[1], ix[2], ix[3], l, h));
  const r = rows[5];
  return (
    <>
      <div className="cp-controls">
        {fields.map((label, i) => (
          <Select
            key={label}
            label={label}
            items={dates.labels[i]}
            choice={dates.labels[i][ix[i]]}
            on={(v) => select(i, v)}
          />
        ))}
      </div>
      <div className="cs-count">
        <div>
          <div className="vx-kicker">All causes · days 0–27</div>
          <strong>{r ? num(ttl(r, 6)) : "—"}</strong>
          <span>{r ? num(ttl(r, 7)) + " person-days" : "Insufficient records"}</span>
        </div>
        <p>
          The dated Czech file records no cause of death. It cannot identify myocarditis, clots, brain
          injury or unexplained deaths. Same-day records give no order of events. Seriously ill patients
          may delay vaccination.
        </p>
      </div>
      <Card title="From injection date through day 27">
        <Grid heads={headers} rows={rows.map((r, i) => line(i ? windows[i].join("–") : "0", r))} />
        <RateNotes />
        <details className="cp-check">
          <summary>Inspect the denominators</summary>
          <Grid
            heads={[
              "Days",
              "V deaths",
              "V days",
              "U deaths",
              "U days",
              "Unmatched deaths",
              "Unmatched days",
            ]}
            rows={rows.map((r, i) => [
              i ? windows[i].join("–") : "0",
              ...[6, 7, 8, 9, 10, 11].map((k) => (r ? num(Number(r[k])) : "—")),
            ])}
          />
        </details>
      </Card>
      <Card title="Fixed comparison · all adult first mRNA doses">
        <Clock />
      </Card>
    </>
  );
}
function Methods() {
  return (
    <>
      <h3>Exact dates · 27 December 2020 through 31 December 2022</h3>
      <p>
        The Czech file supplied 10,225,461 records with known sex, birth by 2016, no earlier death
        recorded and no later dose missing dose one. Age refers to the year 2021. Updated products join
        their manufacturer. All ages includes people older than 101. This extract has no diagnosis or
        DCCI history and cannot confirm continuous follow-up or residence.
      </p>
      <p>
        Undosed time stops before the first injection. Each new dose replaces the previous one on its
        date. Time ends after death or at the cutoff. The injection date counts even though it provides
        less than a full day after exposure. We omit selections with fewer than 100 exposed person-days.
      </p>
      <p>
        We give both rates the same weight within each matched group, equal to the product of the two
        person-times divided by their sum. The nominal 95% Mantel–Haenszel intervals omit repeated
        comparisons, repeated contributions and systematic biases. Independent SQL date differences
        reproduced the product and dose totals.
      </p>
      <h3>Clinical evidence</h3>
      <p>
        This is a targeted review. The date extracts, certificate analyses and published case reports
        have distinct inclusion rules. We do not pool studies, extrapolate from referrals or assign
        causes to Czech records. None of these comparisons measures antibody-dependent enhancement.
        Review of a specific death would need its timing, history, clinical records and, when available,
        pathology and competing causes.
      </p>
      <Links list={[{ label: "Czech dates", url: dates.source.url }, ...tables.sources]} />
    </>
  );
}

function Page({
  i,
  title,
  lead,
  children,
}: {
  i: number;
  title: string;
  lead: string;
  children: ReactNode;
}) {
  return (
    <section className="fp-sheet">
      <div className="fp-banner">
        <b>COVID Lens</b>
        <span>Mortality investigation</span>
        <strong>28 Dec 2026</strong>
      </div>
      {i === 1 ? <h1>{title}</h1> : <h2>{title}</h2>}
      <p className="fp-intro">{lead}</p>
      {children}
      <div className="fp-foot">
        <div>Post-vaccination deaths · Pfizer, Moderna and AstraZeneca</div>
        <b>{String(i).padStart(2, "0")} / 10</b>
      </div>
    </section>
  );
}
const Print = memo(function Print() {
  return (
    <div className="vx-print ft-print dz-print ad-print cs-print">
      <Page
        i={1}
        title="Deaths after vaccination"
        lead="Autopsies documented rare fatal heart inflammation and clotting. Broader mortality studies found different results across populations, products and follow-up periods."
      >
        <h3>Cardiac deaths · Pfizer and Moderna</h3>
        <Forest />
        <p>
          The six US sites with cause-of-death data compared cardiac mortality in the first 28 days after
          each dose with other time in the study. The intervals start on the injection date. The dotted
          line marks equal incidence.
        </p>
        <Grid
          heads={["Vaccine", "Dose", "Days 0–13", "Days 0–27", "0–27, restricted¹"]}
          rows={tables.us
            .filter((r) => r.days === 28 && r.outcome === "Cardiac")
            .map((r) => [
              r.product,
              r.dose,
              ci(
                tables.us.find(
                  (x) =>
                    x.product === r.product &&
                    x.dose === r.dose &&
                    x.days === 14 &&
                    x.outcome === "Cardiac",
                )!,
              ),
              ci(r),
              ci(
                tables.us.find(
                  (x) =>
                    x.product === r.product &&
                    x.dose === r.dose &&
                    x.days === 28 &&
                    x.outcome.startsWith("Cardiac without"),
                )!,
              ),
            ])}
        />
        <p className="fp-small">
          ¹ Without prior cancer or heart disease as defined by the researchers. Other illnesses can
          still be present. All values are relative incidence with 95% confidence intervals.
        </p>
        <p>
          The estimates are below one. Serious illness can delay vaccination, depressing the early rate.
          Dose one stops at dose two. A broad cardiac endpoint can also mask rare specific injuries. This
          study lacked sufficient information to resolve the Florida finding in younger men.
        </p>
        <Signal />
        <h3>Reading the evidence</h3>
        <p>
          Pages 2–3 compare the English and Florida results. Pages 4–8 trace individual findings and
          unresolved deaths. Pages 9–10 show the Czech reanalysis. The dashboard lets you filter the
          underlying tables. The cited studies have different denominators. Do not add their deaths
          together.
        </p>
        <Links list={[vsd, fl, ons]} />
      </Page>
      <Page
        i={2}
        title="Cardiac death by age, sex and dose"
        lead="The English data separate the first four weeks by dose. The finer breakdowns by sex and platform cover 12 weeks."
      >
        <England />
        {review(sudden[1], "Linked records · England")}
      </Page>
      <Page
        i={3}
        title="A higher rate among young men"
        lead="Florida’s report covers the 28 days beginning on the last vaccination date. We traced the figures to their source rows and checked the reported person-time."
      >
        <Florida />
        <Audit />
        <div className="fp-note">
          <b>What would resolve the disagreement?</b>
          <p>
            Compare the same ages, diagnoses and cause-of-death codes in linked records with every dose
            included. Report both the original and revised models, prior infection, calendar-time
            adjustment and prespecified subgroup tests.
          </p>
        </div>
      </Page>
      <Page
        i={4}
        title="Sudden cardiac deaths at autopsy"
        lead="Each row is a published death. Assessments reflect the study authors’ judgments. The time column can indicate when the person was found."
      >
        {review(groups[0], "Adjudication · table 3")}
        <CaseGrid index={0} />
        {review(groups[1], "Autopsy series · table 2")}
        <CaseGrid index={1} />
        <p className="fp-small">
          The two age-45 entries are separate source rows. Heidelberg recorded 12 hours as day zero.
          Selected autopsies cannot estimate an individual’s risk.
        </p>
      </Page>
      <Page
        i={5}
        title="AstraZeneca autopsies in Bangkok"
        lead="We extracted age, sex, dose and timing from table 3 and summarized selected findings for deaths within days 0–27."
      >
        <CaseGrid index={2} />
        {review(groups[2], "Autopsy series · Thailand")}
        <p className="fp-small">
          Rows 12, 19 and 33 fall on days 30, 28 and 30. The download retains these three records for
          reconciliation. The original cases include six deaths following other products.
        </p>
      </Page>
      <Page
        i={6}
        title="Clotting and brain hemorrhage"
        lead="Vaccine-induced immune thrombotic thrombocytopenia is a rare complication after AstraZeneca vaccination. Fatal cases include people with clots in the veins draining the brain."
      >
        {review(neuro[0], "UK case review")}
        <Grid
          heads={["Selected UK patients", "Deaths", "Patients", "Reported deaths / patients"]}
          rows={[
            ["All cases", 49, 220],
            ["Cerebral venous clots", 32, 102],
            ["Intracranial bleeding", 22, 47],
            ["Women with known outcome", 30, 120],
            ["Men with known outcome", 18, 97],
          ].map(([label, a, b]) => [label, a, b, ((100 * Number(a)) / Number(b)).toFixed(1) + "%"])}
        />
        <p className="fp-small">
          Percentages use the displayed denominators. One overall outcome was unknown. The groups overlap
          and the sex breakdown is incomplete. These percentages apply only to the selected patients.
        </p>
        <Clots />
        {review(neuro[1], "Autopsy findings")}
      </Page>
      <Page
        i={7}
        title="Neurological deaths and reports"
        lead="A reported event may have a different date from the death. Clinical records are essential when distinguishing a suspected reaction from a confirmed diagnosis."
      >
        <Japan />
        {review(neuro[2], "Suspected events")}
        {review(neuro[3], "Regulatory findings")}
        <div className="fp-note">
          <b>Which deaths belong in days 0–27?</b>
          <p>
            Only cases with a death or discovery time in the interval appear in the timeline tables.
            Counts based on diagnosis dates or longer observation periods remain separate. Australia’s 13
            deaths cannot be assigned to these four weeks.
          </p>
        </div>
      </Page>
      <Page
        i={8}
        title="Which deaths remain unexplained?"
        lead="These studies differ in the clinical information available to resolve the cause of a sudden death."
      >
        <Unknown />
        {review(cardiac.reviews[2], "Postmortem registry")}
        {review(sudden[2], "Comparative study")}
        {review(sudden[3], "Certificate review")}
      </Page>
      <Page
        i={9}
        title="The first 28 days in Czechia"
        lead="The dated records contain 11,091 deaths from all causes following 18,157,418 injections. These records do not specify a cause of death."
      >
        <Grid
          heads={headers}
          rows={windows.map(([l, h], i) => line(i ? l + "–" + h : "0", get(0, 0, 0, 0, l, h)))}
        />
        <h3>Days 0–27 by product and dose</h3>
        <Grid
          heads={["Product · dose", ...headers.slice(1)]}
          rows={dates.labels[0].flatMap((b, p) =>
            [0, 1, 2, 3, 4, 5]
              .filter((d) => get(p, d))
              .map((d) => line(b + " · " + (d ? dates.labels[1][d] : "all"), get(p, d))),
          )}
        />
        <RateNotes />
        <Links list={[{ label: "Czech dates", url: dates.source.url }]} />
      </Page>
      <Page
        i={10}
        title="First dose or most recent dose?"
        lead="The same deaths can look more concentrated after injection simply by changing which dose starts the clock."
      >
        <Clock />
        <Methods />
      </Page>
    </div>
  );
});
function download() {
  const data = { dates, tables, cardiac, thai, neuro, sudden };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data)], { type: "application/json" }));
  a.download = "Causes-of-death.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
const selectedTopic = () =>
  typeof window === "undefined"
    ? 0
    : Math.max(0, topics.indexOf(new URLSearchParams(location.search).get("focus") ?? ""));
export default function Causes({ tabs, portable = false }: { tabs?: ReactNode; portable?: boolean }) {
  const [view, setView] = useState(selectedTopic);
  useEffect(() => {
    const listener = () => setView(selectedTopic());
    window.addEventListener("popstate", listener);
    return () => window.removeEventListener("popstate", listener);
  }, []);
  function open(i: number) {
    setView(i);
    const q = new URLSearchParams(location.search);
    q.set("focus", topics[i]);
    try {
      history.replaceState(null, "", "?" + q);
    } catch {}
  }
  return (
    <article className="vx rw ft cp dz oa ad cs">
      <div className="vx-screen">
        <div className="vx-heading">
          <div>
            <div className="vx-kicker">
              Mortality investigation <span /> 28 Dec 2026
            </div>
            <h1>Deaths after vaccination</h1>
            <small>
              Pfizer · Moderna · AstraZeneca &nbsp; / &nbsp; Cause of death, autopsies and the first 28
              days
            </small>
          </div>
          <div className="vx-actions">
            <button onClick={download}>
              <ArrowDownToLine size={16} /> Evidence JSON
            </button>
            {portable ? (
              <button onClick={() => window.print()}>
                <Printer size={16} />
                Print report
              </button>
            ) : (
              <a className="vx-pdf" href="/static/causes-of-death.pdf" download="Causes-of-death.pdf">
                <FileText size={16} />
                Download PDF
              </a>
            )}
          </div>
        </div>
        {tabs}
        <div className="oa-nav" role="group" aria-label="Cause of death investigation">
          {topics.map((label, i) => (
            <button key={label} aria-pressed={i === view} onClick={() => open(i)}>
              {label}
            </button>
          ))}
        </div>
        {view === 0 ? (
          <>
            <US />
            <Signal />
            <Card title="US and English comparisons">
              <Florida />
              <England />
            </Card>
            <div className="ad-papers">
              {review(sudden[0], "US · fixed cardiac outcome")}
              {review(sudden[1], "England · 12 weeks")}
            </div>
          </>
        ) : view === 1 ? (
          <Autopsies />
        ) : view === 2 ? (
          <>
            <Card title="Thrombosis and neurological injury">
              <Clots />
              <Japan />
            </Card>
            <div className="ad-papers">
              {neuro.map((x, i) =>
                review(x, ["UK case review", "Autopsies", "Suspected events", "Regulatory findings"][i]),
              )}
            </div>
          </>
        ) : view === 3 ? (
          <>
            <Card title="Limits of cause-of-death data">
              <Unknown />
            </Card>
            <div className="ad-papers">
              {review(cardiac.reviews[2], "Postmortem registry")}
              {review(sudden[2], "Comparative study")}
              {review(sudden[3], "Certificate review")}
              {review(groups[1], "Autopsy findings")}
            </div>
          </>
        ) : view === 4 ? (
          <Czech />
        ) : (
          <>
            <Card title="Reporting discrepancies">
              <Audit />
            </Card>
            <Card title="Change the start date">
              <Clock />
            </Card>
            <div className="ad-papers">
              {review(sudden[1], "Dose label")}
              {review(sudden[2], "P-value")}
              {review(groups[0], "Age discrepancy")}
              {review(neuro[1], "Timing discrepancy")}
            </div>
            <Card title="Methods and sources">
              <Methods />
            </Card>
          </>
        )}
      </div>
      <Print />
    </article>
  );
}
