import type { ReactNode } from "react";
import provenance from "../data/older/provenance.json";
import cz from "../data/older/czech.json";
import abroad from "../data/older/external.json";
import literature from "../data/older/literature.json";

type Cell = string | number | null;
type Estimate = { ratio: number | null; low: number | null; high: number | null };
type Link = [string, string];
const weekly: Link = ["NZIP · weekly file", "https://www.nzip.cz/data/2135-covid-19-prehled-populace"];
const daily: Link = [
  "ÚZIS · daily records",
  "https://github.com/PalackyUniversity/uzis-data-analysis/tree/main/data",
];
const schema: Link = [
  "NZIP · field definitions",
  "https://data.mzcr.cz/data/schemata/402/Otevrena-data-NR-26-30-COVID-19-prehled-populace-2024-01.csv-metadata.json",
];
const mirror: Link = [
  "KCOR · compressed copy",
  "https://media.githubusercontent.com/media/skirsch/KCOR/main/data/Czech/Otevrena-data-NR-26-30-COVID-19-prehled-populace-2024-01.csv.gz",
];
const external = (label: string, id: string): Link => [
  label,
  abroad.sources.find((s) => s.id === "external-" + id)!.url,
];
const ons = external("ONS · tables 2 & 4", "ons-xlsx");
const onsNotes = external("ONS · section 4", "ons-html");
const n = (x: number) => x.toLocaleString("en-US");
const f = (x: number | null) => (x == null ? "—" : x.toFixed(2));
function interval(r: Estimate) {
  return f(r.ratio) + (r.low == null ? "" : " (" + f(r.low) + "–" + f(r.high) + ")");
}
function read(row: Cell[]) {
  const [v, vTime, u, uTime, R, S, , lost, lostD, crude, ratio, low, high] = row.slice(-13) as number[];
  return {
    v,
    vTime,
    u,
    uTime,
    R,
    S,
    lost,
    lostD,
    crude,
    ratio,
    low,
    high,
    deaths: n(v) + " / " + n(u),
    weeks: n(vTime) + " / " + n(uTime),
  };
}
const check = (name: string) => cz.checks.find((c) => c.name === name)!;
const split = (name: string, i: number) => read(check(name).split![i].values);
function grid(
  product = "All three",
  dose = "All",
  age = "77–101",
  sex = "Both",
  period = "All",
  rows = cz.rows,
) {
  const row = rows.find((r) => [product, dose, age, sex, period].every((v, i) => r[i] === v));
  if (!row) throw new Error("Missing Czech row " + [product, dose, age, sex, period].join(" / "));
  return read(row);
}
const orig = check("Original");
const baseline = read(orig.values);
const review = cz.review;
const rules = ["Original", "Exclude death conflicts", "Both checks"];
const labels = ["As recorded", "Exclude conflicts", "Also require test type"];
const periods = ["2021 H1", "2021 H2", "2022 H1", "2022 H2", "2023 H1", "2023 H2"];
const brands = ["Pfizer", "Moderna", "AstraZeneca"];
const bands = ["77–81", "82–86", "87–91", "92–96", "97–101"];
function Table({ heads, rows }: { heads: string[]; rows: ReactNode[][] }) {
  return (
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
        {rows.map(([head, ...cells], i) => (
          <tr key={i}>
            <th scope="row">{head}</th>
            {cells.map((v, k) => (
              <td key={k}>{v}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
function Page({
  page,
  section,
  title,
  lead,
  links = [weekly, schema],
  children,
}: {
  page: number;
  section: string;
  title: string;
  lead: ReactNode;
  links?: Link[];
  children: ReactNode;
}) {
  return (
    <section className="fp-sheet">
      <div className="fp-banner">
        <b>COVID Lens</b>
        <span>Mortality at ages 77–101</span>
        <strong>{section}</strong>
      </div>
      {page === 1 ? <h1>{title}</h1> : <h2>{title}</h2>}
      <p className="fp-intro">{lead}</p>
      {children}
      <div className="fp-foot">
        <div>
          {links.map(([label, url]) => (
            <a key={url} href={url}>
              {label}
            </a>
          ))}
        </div>
        <b>0{page} / 08</b>
      </div>
    </section>
  );
}
function Note({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="fp-note">
      <b>{title}</b>
      <p>{children}</p>
    </div>
  );
}
function Forest() {
  const x = (v: number) => 185 + Math.log2(v * 2) * 96;
  return (
    <svg
      viewBox="0 0 664 267"
      className="old-forest"
      role="img"
      aria-label="All-cause mortality rate ratios by age and eligibility rule, with 95% intervals"
    >
      <text x="0" y="13" fontWeight="650">
        Cohort rule
      </text>
      <text x="664" y="13" textAnchor="end" fontWeight="650">
        Rate ratio (95% CI)
      </text>
      {[0.5, 1, 2, 4].map((t) => (
        <g key={t}>
          <line
            x1={x(t)}
            x2={x(t)}
            y1="21"
            y2="264"
            stroke={t === 1 ? "#406963" : "#dce7e4"}
            strokeDasharray={t === 1 ? "4 3" : undefined}
          />
          <text x={x(t)} y="13" textAnchor="middle">
            {t}
          </text>
        </g>
      ))}
      {["Ages 77–101", "Ages 77–86", "Ages 87–101"].map((age, k) => (
        <g key={age} transform={"translate(0 " + (23 + 82 * k) + ")"}>
          <rect width="664" height="18" fill="#e6f3ef" />
          <text x="6" y="13" fontWeight="670" fill="#006055">
            {age}
          </text>
          {rules.map((name, i) => {
            const r = k === 0 ? read(check(name).values) : split(name, k - 1);
            const ink = i === 0 ? "#00695c" : "#47676b";
            return (
              <g key={name} transform={"translate(0 " + (31 + i * 19) + ")"}>
                <text x="6" y="4">
                  {labels[i]}
                </text>
                <line x1={x(r.low)} x2={x(r.high)} y1="0" y2="0" stroke={ink} strokeWidth="2" />
                <circle cx={x(r.ratio)} cy="0" r="4.3" fill={ink} stroke="white" />
                <text x="661" y="4" textAnchor="end" fontWeight={i === 0 ? 680 : 490}>
                  {interval(r)}
                </text>
              </g>
            );
          })}
        </g>
      ))}
    </svg>
  );
}
function Summary() {
  return (
    <Page
      page={1}
      section="Czechia · 28 Dec 2026"
      title="All-cause mortality at ages 77–101"
      lead="The difference is concentrated in the oldest birth cohorts. Among people aged 87–101 in 2021, the higher recorded rate persists after two data checks. At 77–86 the result is close to parity before those checks."
    >
      <p>
        We tracked mortality in {n(orig.profile.n)} Czech records after a first documented COVID-19
        infection through the end of 2023. Each had a zero Deyo–Charlson comorbidity index (DCCI). That
        score cannot rule out illness. Exposure starts in the week of the first Pfizer, Moderna or
        AstraZeneca injection.
      </p>
      <p>
        We counted{" "}
        <strong>
          {baseline.v} deaths in {n(baseline.vTime)} vaccinated person-weeks
        </strong>{" "}
        and{" "}
        <strong>
          {baseline.u} deaths in {n(baseline.uTime)} still-unvaccinated person-weeks
        </strong>{" "}
        in shared groups. Crude rates were {f((baseline.v * 10000) / baseline.vTime)} versus{" "}
        {f((baseline.u * 10000) / baseline.uTime)} deaths per 10,000 person-weeks. The pooled rate ratio
        was {f(baseline.crude)}. Weighting the same groups separately gave {f(baseline.ratio)}.
      </p>
      <h3>How two restrictions change the comparison</h3>
      <Forest />
      <p className="fp-small">
        Dots compare death rates within the same calendar week, five-year birth band, sex and 13-week
        block of first infection. The dashed line marks equal rates on a logarithmic scale. Lines show
        approximate 95% confidence intervals. Ratios above one indicate higher observed mortality during
        vaccinated time.
      </p>
      <Note title="Why the overall ratio moves from 1.53 to 1.38 to 1.16">
        A separate reported death week predates cohort entry in {n(review.conflicts)} records. Of these,{" "}
        {n(review.noDose)} had no first dose during follow-up. Removing these records reduces the
        comparison time disproportionately on the unvaccinated side. Requiring a recorded test type
        changes who enters the cohort again.
      </Note>
      <h3>What still needs explaining</h3>
      <p>
        The age split emerged after examining the data and needs independent review. Missing dates,
        differences in frailty and care setting, and limited overlap can all affect this comparison. The
        ratios do not tell us how many deaths vaccination caused or prevented.
      </p>
    </Page>
  );
}
function Conflicts() {
  const clean = read(check(rules[1]).values);
  return (
    <Page
      page={2}
      section="Data audit"
      title="Two fields disagree about survival"
      lead="The weekly file gives two death dates. In 206 records the Umrti death week precedes entry, yet the all-cause field allows follow-up. Those records need verification."
      links={[weekly, schema, mirror]}
    >
      <h3>Which field determined follow-up?</h3>
      <p>
        The main calculation uses <strong>DatumUmrtiLPZ</strong> for death from any cause. Among the
        conflicts, {review.missingLPZ} lack an all-cause death week during observation. The remaining
        record has a death in follow-up. The separate <strong>Umrti</strong> field raises the conflict.
        We cannot tell which field or linkage is wrong.
      </p>
      <p>
        Before matching, the flagged records contribute {n(review.uTime)} unvaccinated and{" "}
        {n(review.vTime)} vaccinated person-weeks. The {review.noDose} without a first dose contribute
        only unvaccinated time. One more record elsewhere has an Umrti date during follow-up without an
        all-cause death in that period.
      </p>
      <h3>Rebuild the comparison after each restriction</h3>
      <Table
        heads={["Rule", "Records", "V deaths", "V weeks", "U deaths", "U weeks", "RR (95% CI)"]}
        rows={[
          ["Original", "All eligible"],
          ["Exclude death conflicts", "No conflicts"],
          ["Known test type", "Known test type"],
          ["Both checks", "Both checks"],
        ].map(([key, title]) => {
          const c = check(key),
            r = read(c.values);
          return [title, n(c.profile.n), n(r.v), n(r.vTime), n(r.u), n(r.uTime), interval(r)];
        })}
      />
      <p className="fp-small">
        V = vaccinated. U = still unvaccinated. Only weeks with a comparison group in the same stratum
        count. Removing conflicts subtracts {n(baseline.uTime - clean.uTime)} U weeks and{" "}
        {n(baseline.vTime - clean.vTime)} V weeks in this table. One V death drops out. U deaths remain
        at {clean.u}.
      </p>
      <Note title="Missing test type is a sensitivity check">
        All records have a positive week. The test type is missing for {n(review.allMissingTest)}{" "}
        records, including {review.noTest} conflicts. After excluding conflicts, requiring known type
        removes {n(review.allMissingTest - review.noTest)} more records. Missing type alone does not
        invalidate a positive test. The final row answers a narrower question.
      </Note>
      <h3>After both checks · {n(check("Both checks").profile.n)} eligible records</h3>
      <Table
        heads={["Age in 2021", "Records", "V deaths", "V weeks", "U deaths", "U weeks", "RR (95% CI)"]}
        rows={check("Both checks").split!.map((group, i) => {
          const r = read(group.values);
          return [
            ["77–86", "87–101"][i],
            n(group.n),
            n(r.v),
            n(r.vTime),
            n(r.u),
            n(r.uTime),
            interval(r),
          ];
        })}
      />
      <p className="fp-small">
        At ages 87–101 the crude ratio after both checks is {f(split("Both checks", 1).crude)}. Each
        group combines different ages and observation periods.
      </p>
      <h3>Can the weekly file be verified?</h3>
      <Provenance />
    </Page>
  );
}
function Overlap() {
  const p = orig.profile;
  return (
    <Page
      page={3}
      section="Reproduction"
      title="Who can be compared in the same week?"
      lead="Of 3,838 study vaccine recipients, 3,775 first tested positive in 2020."
    >
      <h3>Enrollment and overlap by year of the first positive week</h3>
      <p>
        Enter alive and unvaccinated at the later of four weeks after the positive week or the first
        Monday of the calendar year following the test’s ISO year. DCCI may use diagnoses across that
        year.
      </p>
      <Table
        heads={["First positive", "Eligible", "Vaccinated¹", "Conflicts", "Deaths V / U", "RR (95% CI)"]}
        rows={review.index.map(([year, total, v, bad]) => {
          const r = read(check("First positive in " + year).values);
          return [year, n(total), n(v), n(bad), r.vTime ? r.deaths : "—", interval(r)];
        })}
      />
      <p className="fp-small">
        ¹ First study product during follow-up. The 2022 group lacks shared time. A dash means no
        estimate.
      </p>
      <h3>How the matching rules change the result</h3>
      <Table
        heads={[
          "Calendar week plus",
          "Shared strata",
          "Deaths V / U",
          "Crude RR",
          "Matched RR (95% CI)",
        ]}
        rows={[
          ["Calendar week", "No other variables"],
          ["Week + age + sex", "Birth band and sex"],
          ["Original", "Also infection block · 13 weeks"],
          ["4-week infection blocks", "Instead use 4-week blocks"],
          ["Exact infection week", "Instead use exact infection week"],
          ["Match test and hospital flag", "13 weeks, test and hospital flags"],
        ].map(([id, title]) => {
          const c = check(id),
            r = read(c.values);
          return [title, n(c.profile.commonStrata), r.deaths, f(r.crude), interval(r)];
        })}
      />
      <p>
        Original matching excludes {n(p.unopposedUt)} of {n(p.allUt)} U weeks ({p.unopposedU} of {p.allU}{" "}
        deaths) and {baseline.lost} V weeks ({baseline.lostD} deaths) without peers. Crude ratios pool
        deaths and weeks on the same shared time.
      </p>
      <h3>What if groups stay fixed for 26 weeks?</h3>
      <Table
        heads={[
          "Start Monday",
          "Eligible",
          "Vaccinated",
          "Later first dose",
          "Deaths V / U",
          "RR (95% CI)",
        ]}
        rows={cz.landmarks.map((c) => {
          const r = read(c.values);
          return [c.week, n(c.n), n(c.v), n(c.later), r.deaths, interval(r)];
        })}
      />
      <p className="fp-small">
        Group eligible survivors by vaccination status that week. Later starters stay in U. Follow-up
        ends at death, 26 weeks or the end of 2023. Ratios stay above one in 2022 and early 2023. This
        check cannot address baseline frailty.
      </p>
      <Note title="Reproducing the weighted rate ratio">
        Within each stratum let w be the vaccinated share of person-time. Sum V deaths times (1 − w) to
        get R = {f(baseline.R)}. Sum U deaths times w to get S = {f(baseline.S)}. The Mantel–Haenszel
        ratio R / S is {review.sql[4].toFixed(4)}. An independent SQL expansion by week yielded the same
        counts, times and ratio.
      </Note>
      <p className="fp-small">
        Variance of log RR ≈ sum of w × (1 − w) × deaths across strata divided by R × S. Use ±1.96
        standard errors then exponentiate. Intervals require ten deaths per group and cannot reflect
        bias.
      </p>
    </Page>
  );
}
function Subgroups() {
  const filtered = cz.rules.find((r) => r.name === "Both checks")!.rows;
  return (
    <Page
      page={4}
      section="Subgroup checks"
      title="Where the higher rates appear"
      lead="The original ratio exceeds two in each five-year band from age 87. The pattern changes with calendar time and the recorded comorbidity score."
    >
      <h3>Age reached in 2021 and recorded sex · all periods</h3>
      <Table
        heads={[
          "Original cohort",
          "Deaths V / U",
          "Weeks V / U",
          "RR (95% CI)",
          "Both checks RR (95% CI)",
        ]}
        rows={[...bands, "Female", "Male"].map((label) => {
          const age = bands.includes(label) ? label : "77–101",
            sex = bands.includes(label) ? "Both" : label;
          const r = grid(undefined, undefined, age, sex);
          return [
            label,
            r.deaths,
            r.weeks,
            interval(r),
            interval(grid(undefined, undefined, age, sex, "All", filtered)),
          ];
        })}
      />
      <p className="fp-small">
        Birth bands stay fixed as participants age. Sex rows pool all ages and overlap the rows above.
        Both checks exclude death conflicts and require known test type. Intervals for small groups can
        be very wide.
      </p>
      <h3>Half-year of observation · original analysis</h3>
      <Table
        heads={[
          "Period",
          "Deaths V / U",
          "77–101 RR (95% CI)",
          "77–86 RR (95% CI)",
          "87–101 RR (95% CI)",
        ]}
        rows={periods.map((t, i) => {
          const r = read(orig.periods[i]);
          return [t, r.deaths, interval(r), ...orig.split!.map((s) => interval(read(s.periods[i])))];
        })}
      />
      <p className="fp-small">
        Monday assigns each week to a period. Missing intervals indicate sparse deaths. Periods mix time
        since vaccination, infection waves and changes in who remains unvaccinated.
      </p>
      <h3>Change the health screen or entry date</h3>
      <Table
        heads={["Cohort", "Records", "77–101 RR (95% CI)", "77–86 RR (95% CI)", "87–101 RR (95% CI)"]}
        rows={[
          ["Original", "DCCI 0"],
          ["DCCI 1", "DCCI 1"],
          ["DCCI 2+", "DCCI 2+"],
          ["All scores", "All scores"],
          ["Earlier entry", "DCCI 0 · earlier entry"],
        ].map(([name, label]) => {
          const c = check(name);
          return [
            label,
            n(c.profile.n),
            interval(read(c.values)),
            interval(split(name, 0)),
            interval(split(name, 1)),
          ];
        })}
      />
      <Note title="What a zero score leaves out">
        DCCI captures selected recorded conditions. It cannot measure every illness, care need or gap in
        medical care. Broader groups match on score. Earlier entry permits follow-up four weeks after the
        positive week, even in the same year, so later diagnoses may influence selection.
      </Note>
    </Page>
  );
}
function Doses() {
  const cleaned = cz.rules.find((r) => r.name === "Both checks")!.rows;
  return (
    <Page
      page={5}
      section="Exposure timing"
      title="The vaccination week stays in the count"
      lead="The Czech file gives calendar weeks. Exposure begins in week zero, including any earlier days in that week. A death in the vaccination week cannot be ordered relative to the injection."
    >
      <h3>First product · follow through all later injections</h3>
      <Table
        heads={[
          "Product",
          "V deaths",
          "V weeks",
          "U deaths",
          "U weeks",
          "RR (95% CI)",
          "Both checks RR (95% CI)",
        ]}
        rows={brands.map((product) => {
          const r = grid(product);
          return [
            product,
            n(r.v),
            n(r.vTime),
            n(r.u),
            n(r.uTime),
            interval(r),
            interval(grid(product, "All", "77–101", "Both", "All", cleaned)),
          ];
        })}
      />
      <p className="fp-small">
        These groups retain the initial manufacturer after a switch. Each row uses its own overlapping
        time with people still unvaccinated. The U columns share records across comparisons.
      </p>
      <h3>Current dose · restart the clock on the injection week</h3>
      <Table
        heads={[
          "Dose",
          "Week 0 deaths V / U",
          "Weeks 0–2 deaths V / U",
          "All weeks deaths V / U",
          "All weeks RR (95% CI)",
        ]}
        rows={["1", "2", "3", "4", "5"].map((d) => {
          const label = d === "5" ? "5+" : d,
            r = grid(undefined, label);
          const recent = (w: string) =>
            read(cz.since.find((row) => row[0] === d && row[1] === w)!).deaths;
          return [label, recent("0"), recent("0–2"), r.deaths, interval(r)];
        })}
      />
      <p className="fp-small">
        Each dose ends when the next begins. The last row uses dose five for the early windows and dose
        five onward for total time. Weeks 0–2 include week zero. Two V deaths occurred in week zero
        across doses one to five. One was in the week of dose one, the other in the week of dose three.
      </p>
      <h3>Which manufacturer supplied doses three and four?</h3>
      <Table
        heads={[
          "Current product",
          "Dose",
          "Recipients",
          "Different first brand",
          "Deaths V / U",
          "RR (95% CI)",
        ]}
        rows={cz.current
          .filter((r) => ["3", "4"].includes(String(r[1])))
          .map((row) => {
            const [product, dose, total, changed] = row;
            const r = read(row);
            return [product, dose, n(Number(total)), n(Number(changed)), r.deaths, interval(r)];
          })}
      />
      <p>
        These rows use the manufacturer at that dose. A different first brand means an earlier injection
        used another manufacturer. Only combinations contributing at least 100 exposed person-weeks
        before matching are displayed.
      </p>
      <Note title="Why these rows cannot measure the effect of one more dose">
        The reference group is still unvaccinated at the same time. To receive a later dose, a person
        must survive and remain eligible. Illness can delay the appointment. Those selection effects and
        the changing comparison group make a dose-by-dose causal interpretation unreliable.
      </Note>
    </Page>
  );
}
const span = "Apr 2021 – Dec 2022";
const olderAges = ["80+", "80–89", "90+"];
function england(age = "80+", period = "All", dose = "Any", window = "0+") {
  return abroad.rows.find(
    (r) =>
      r.age === age && r.sex === "Both" && r.period === period && r.dose === dose && r.window === window,
  )!;
}
function broad(age: string, t = span, basis = "Year reached") {
  return read(cz.broader.find((row) => row[0] === basis && row[1] === age && row[2] === t)!);
}
function Countries() {
  return (
    <Page
      page={6}
      section="England & Czechia"
      title="What happens in a broader population?"
      lead="Compare the same 21 months from April 2021 through December 2022. Neither national comparison requires a previous positive test or a zero comorbidity score. Both count exposure starting on the first injection date."
      links={[daily, ons, onsNotes]}
    >
      <h3>Age 80 and above · any product, including subsequent doses</h3>
      <Table
        heads={["Cohort", "Age", "Deaths V / U", "V time", "U time", "RR (95% CI)"]}
        rows={olderAges.flatMap((age) => {
          const c = broad(age),
            e = england(age, span);
          return [
            ["Czechia · days", age, c.deaths, n(c.vTime), n(c.uTime), interval(c)],
            [
              "England · years",
              age,
              n(e.vDeaths) + " / " + n(e.cDeaths),
              n(e.vTime),
              n(e.cTime),
              interval(e),
            ],
          ];
        })}
      />
      <p className="fp-small">
        Time is in person-days for Czechia and person-years for England. The ratio compares rates within
        month, sex and age band using the same weighting as on page 3. Time units cancel within each
        calculation.
      </p>
      <h3>Period-specific rate ratios · 95% confidence intervals</h3>
      <Table
        heads={["Period", "Czechia 80–89", "England 80–89", "Czechia 90+", "England 90+"]}
        rows={periods
          .slice(0, 4)
          .map((t, i) => [
            i === 0 ? "Apr–Jun 2021" : t,
            ...olderAges.slice(1).flatMap((age) => [interval(broad(age, t)), interval(england(age, t))]),
          ])}
      />
      <h3>Check the age boundary</h3>
      <p>
        England uses age at the start of each month. The Czech daily data provide birth year. We used the
        age reached during each calendar year, then repeated the comparison assuming everyone has a July
        birthday.
      </p>
      <Table
        heads={["Czech age rule", "80+ RR (95% CI)", "80–89 RR (95% CI)", "90+ RR (95% CI)"]}
        rows={["Year reached", "July birthday"].map((b) => [
          b,
          ...olderAges.map((age) => interval(broad(age, span, b))),
        ])}
      />
      <Note title="A different population gives a different result">
        These broader comparisons have lower overall observed rates in vaccinated time. They include
        people with medical conditions and unknown infection histories. The open-ended 90+ group differs
        from the original fixed birth bands. They cannot resolve the result in survivors aged 87–101 with
        a zero score.
      </Note>
      <p className="fp-small">
        The English figures use the linked Census cohort in ONS Table 4. Suppressed cells and their time
        are excluded. The daily Czech file is a separate release without a person identifier shared with
        the weekly records.
      </p>
    </Page>
  );
}
function Early() {
  const one = england(undefined, "All", "1", "0–20");
  return (
    <Page
      page={7}
      section="England & the Netherlands"
      title="Can we see the earliest deaths abroad?"
      lead="England reports the first 21 days as one interval. The Dutch publication plots the first week. Neither provides the Czech combination of age, infection history and health score."
      links={[
        ons,
        onsNotes,
        external("CBS · appendix 4", "netherlands-pdf"),
        external("CBS · methods", "netherlands-methods-pdf"),
      ]}
    >
      <h3>England · ages 80+ from April 2021 through May 2023</h3>
      <Table
        heads={[
          "Current dose",
          "Days 0–20 V / U deaths",
          "Strata used",
          "Days 0–20 RR (95% CI)",
          "Days 21+ RR (95% CI)",
        ]}
        rows={["1", "2", "3", "4+"].map((d) => {
          const early = england("80+", "All", d, "0–20");
          return [
            d,
            n(early.vDeaths) + " / " + n(early.cDeaths),
            early.strata + " / " + (early.strata + early.excluded),
            interval(early),
            interval(england("80+", "All", d, "21+")),
          ];
        })}
      />
      <p className="fp-small">
        A new dose changes exposure that day. Four or more includes subsequent boosters. The strata count
        refers to the first 21 days column. The series misses the earliest rollout before April 2021.
      </p>
      <Note title="Only 29 of 104 strata contribute after dose one">
        Excluding cells with suppressed deaths can bias the comparison. Assigning zero or two deaths per
        suppressed cell and restoring published time gives ratios of {f(one.sensitivityZero)} and{" "}
        {f(one.sensitivityTwo)}. These are scenarios. For April–June 2021 alone, with over 99% of
        published time retained, RR is {interval(england("80+", "2021 H1", "1", "0–20"))}.
      </Note>
      <p>
        Across all vaccinated time in England at ages 80+, the ratio was {interval(england())}. At ages
        90+ it reached {interval(england("90+", "2022 H2"))} in July–December 2022 and{" "}
        {interval(england("90+", "2023 H1"))} in January–May 2023. Both later intervals include equal
        rates.
      </p>
      <h3>Netherlands · January 2021 through January 2022</h3>
      <Table
        heads={["Care group and age", "Deaths V / U", "V days", "U days", "Crude RR"]}
        rows={abroad.dutch.map((r, i) => [
          ["Higher care · 70+", "Lower care · 70+", "Other · 90+", "Other · 70–89"][i],
          n(r.vDeaths) + " / " + n(r.cDeaths),
          n(r.vDays),
          n(r.cDays),
          f(r.crudeRatio),
        ])}
      />
      <p className="fp-small">
        CBS and RIVM Appendix 4, Table S.5.3.2. Days are rounded to thousands. Vaccinated days combine
        partial vaccination from dose one with subsequent primary and booster periods. The crude ratios
        pool calendar time. The care groups refer to long-term care under Wlz.
      </p>
      <p>
        For people aged 90+ outside those care groups, the plotted first-week all-cause hazard ratios
        after a first mRNA or vector dose are both below one. Figure S6.3.1 does not report exact counts.
        The separate weekly numerical tables cover non-COVID deaths.
      </p>
      <p>
        The Dutch adjusted hazard ratio for month ten after reaching full primary status in that group
        was 1.14 (0.98–1.32). Full status begins 14 days after dose two or 28 days after Janssen. Time
        since status differs from calendar time.
      </p>
    </Page>
  );
}
function Studies() {
  const austria = literature.find((s) => s.country === "Austria")!;
  const norway = literature.find((s) => s.country === "Norway")!;
  return (
    <Page
      page={8}
      section="Austria & Norway"
      title="Which result still needs replication?"
      lead="Austria studied people with previous infection. Norway reported results for older adults. Both studies compared mortality from vaccination day with unvaccinated time."
      links={[
        ["Austria · tables 1 & 2", austria.url],
        ["Norway · Dahl et al.", norway.url],
        ["Norway · supplementary table 2", norway.download!],
      ]}
    >
      <h3>Austria · adjusted hazard ratios (95% CI)</h3>
      <p>{austria.note}</p>
      <Table heads={austria.columns} rows={austria.rows} />
      <p className="fp-small">{austria.finding}</p>
      <h3>Norway · adjusted incidence rate ratios (95% CI)</h3>
      <p>{norway.note}</p>
      <Table heads={norway.columns} rows={norway.rows} />
      <p className="fp-small">{norway.finding}</p>
      <h3>Three checks before drawing a conclusion</h3>
      <dl className="fp-key">
        <dt>Vital status</dt>
        <dd>
          Link the 206 conflicting records to dated death registrations and verify which people were
          alive at entry. Recalculate both exposed and comparison time.
        </dd>
        <dt>Health at entry</dt>
        <dd>
          Reconstruct diagnoses before exposure and compare frailty, long-term care, recent illness and
          testing access within smaller age bands.
        </dd>
        <dt>Independent test</dt>
        <dd>
          Specify the 87–101 subgroup and both eligibility checks in advance. Use another linked cohort
          with exact injection dates, prior infection and complete vital follow-up.
        </dd>
      </dl>
      <Note title="What the evidence supports">
        The higher recorded mortality in the oldest Czech subgroup warrants follow-up. The other national
        studies answer different questions. Their estimates cannot be pooled into a verdict on this
        subgroup or establish a cause of individual deaths.
      </Note>
    </Page>
  );
}
export default function OlderPrint() {
  return (
    <div className="vx-print ft-print dz-print old-print">
      <Summary />
      <Conflicts />
      <Overlap />
      <Subgroups />
      <Doses />
      <Countries />
      <Early />
      <Studies />
    </div>
  );
}
function Provenance() {
  const counts = provenance.sections.find((s) => s.id === "pv-counts")!;
  const row = provenance.sections.find((s) => s.id === "pv-bytes")!.rows[0];
  const method = provenance.sources.find((s) => s.id === "pv-method")!;
  const index = provenance.sources.find((s) => s.id === "pv-index")!;
  return (
    <>
      <p>
        The CSV has 12,597,668 rows versus 12,580,942 in the <a href={method.url}>methodology</a>. A
        person can have multiple episodes. With a fixed roster, later repeats could explain 14,560–15,463
        of the 16,726 additional rows. The original snapshot is unavailable. All{" "}
        {n(Number(counts.rows[0][1]))} rows without recorded infection have DCCI zero. We exclude these
        rows.
      </p>
      <p className="fp-small">
        The decompressed skirsch/KCOR copy matched the <a href={index.url}>Ministry’s 2024-01 file</a> in
        size and all {n(Number(row[3]))} bytes sampled ({Number(row[4]).toFixed(1)}%). Those ranges lie
        within the first 40%. Full verification failed. Dropping IDs above the documented count removes
        45 eligible records and yields RR 1.54. IDs cannot reconstruct the earlier file.
      </p>
    </>
  );
}
