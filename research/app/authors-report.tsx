"use client";
import { useEffect, useState, memo, type ReactNode } from "react";
import { ArrowDownToLine, FileText, Printer } from "lucide-react";
import { Article, Card, Grid } from "./ade-report";
import austria from "../data/authors/austria.json";
import ihu from "../data/authors/ihu.json";
import breakthrough from "../data/authors/breakthrough.json";
import ifr from "../data/authors/ifr.json";
import marseille from "../data/authors/marseille.json";
import ioannidis from "../data/authors/ioannidis.json";

const topics = [
  "Findings",
  "First two weeks",
  "Marseille cases",
  "Missing records",
  "Treatments",
  "Fatality rates",
  "Data checks",
];
const num = (n: number) => n.toLocaleString("en-US");
const pct = (n: number, d: number, k = 1) => (d ? ((n * 100) / d).toFixed(k) + "%" : "—");
const ci = (r?: number[] | null) =>
  r ? r[0].toFixed(2) + " (" + r[1].toFixed(2) + "–" + r[2].toFixed(2) + ")" : "—";
const fatality = (v: number) => v.toFixed(5) + "%";
const share = (v: number[] | null, col = 1) =>
  v?.[0] ? num(v[col]) + " / " + num(v[0]) + " · " + pct(v[col], v[0], 2) : "—";
const paperLinks = [
  { label: "Pezzullo & colleagues", url: "https://pmc.ncbi.nlm.nih.gov/articles/PMC9613797/" },
  { label: "Axfors & Ioannidis", url: "https://pmc.ncbi.nlm.nih.gov/articles/PMC8934243/" },
];
const notice =
  "The journal flagged possible human research ethics issues in the 30,423-person study. Dryad restricted access. We checked a public copy against its own posted checksum. Whether it matches the archived original remains unverified.";
const review = (item: (typeof marseille)[number], level: string) => (
  <Article key={item.title} item={{ ...item, level }} />
);
function Counts({ item }: { item: (typeof marseille)[number] }) {
  return (
    <Grid
      heads={["Published group", "Events", "Total", "Share"]}
      rows={item.counts.map((t) => [t.label, num(t.events), num(t.total), pct(t.events, t.total, 2)])}
    />
  );
}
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
function Gap() {
  const r = ihu.rows[1],
    missing = r.values[2]!;
  return (
    <section className="cs-count au-gap">
      <div>
        <div className="vx-kicker">Marseille · 22 Mar – 31 Dec 2021</div>
        <strong>{pct(missing[1], r.total[1])}</strong>
        <p>
          of deaths through day 42 after admission had no recorded vaccination status or medical history
          for the nine conditions.
        </p>
      </div>
      <div>
        {["Patients with missing status", "Deaths with missing status"].map((label, i) => (
          <div className="au-bar" key={label}>
            <div>
              <span>{label}</span>
              <b>{pct(missing[i], r.total[i])}</b>
            </div>
            <span>
              <span style={{ width: pct(missing[i], r.total[i], 3) }} />
            </span>
            <small>
              {num(missing[i])} of {num(r.total[i])}
            </small>
          </div>
        ))}
      </div>
    </section>
  );
}
const briefs = [
  [
    "Austria · Prior infection",
    "Mortality in the first two weeks",
    "The corrected study found lower all-cause mortality after each dose than in matched unvaccinated adults. Deaths from other causes were also lower, consistent with frailer people postponing vaccination.",
  ],
  [
    "Marseille · Positive tests",
    "When did the deaths occur?",
    "366 patients tested positive 1–13 days after a dose. Six of them died, but the file gives no death dates. We cannot assign those deaths to the first two weeks or establish antibody-dependent enhancement (ADE).",
  ],
  [
    "Marseille · Follow-up",
    "Missing status changes the comparison",
    "All 116 deaths with unknown vaccination status from 22 March to 31 December 2021 occurred among direct hospital admissions. The paper reports that 95% of the subgroup with complete records started as outpatients.",
  ],
  [
    "Marseille & randomized trials",
    "Why HCQ results differ",
    "The Marseille combination therapy estimate was reproducible. Randomized trials of hydroxychloroquine found higher mortality odds overall. The patient groups, treatments and comparisons differed.",
  ],
  [
    "Before vaccination · 44 surveys",
    "How often did infections end in death?",
    "We reproduced all four country medians from published estimates. The younger groups overlap. A separate calculation using deaths and estimated infections revealed a difference in the French data.",
  ],
  [
    "Audit trail · Source tables",
    "Which numbers need checking?",
    "One vaccinated Alpha death falls into a different age group in the workbook. Another paper prints 8.6% where its counts give 88.6%. These discrepancies alone cannot establish fraud.",
  ],
];
function Summary({ open }: { open: (i: number) => void }) {
  return (
    <>
      <Gap />
      <div className="ad-papers">
        {briefs.map(([tag, title, body], i) => (
          <button className="ad-paper au-story" key={title} onClick={() => open(i + 1)}>
            <span className="vx-kicker">{tag}</span>
            <strong>{title}</strong>
            <span>{body}</span>
            <b>{topics[i + 1]} →</b>
          </button>
        ))}
      </div>
      <div className="cs-call">
        <p>{notice} Marseille studies may share patients. We keep each cohort separate.</p>
        <Links list={[ihu.sources[0], ihu.sources[1], austria.sources[1], marseille[0].sources[0]]} />
      </div>
    </>
  );
}
function AustrianCounts() {
  return (
    <>
      <Grid
        heads={["Dose", "All deaths", "COVID", "Other causes", "Rate per 100k days"]}
        rows={austria.rows.map((r) => [
          r.dose,
          num(r.deaths),
          num(r.covidDeaths),
          num(r.nonCovidDeaths),
          r.rate.toFixed(2),
        ])}
      />
      <p>
        Deaths among vaccinated adults. Rates use 100,000 vaccinated person-days. The eligible population
        of {num(austria.cohort)} people spans the entire study. It is not the denominator for each dose.
      </p>
    </>
  );
}
function Correction() {
  return (
    <>
      <Grid
        heads={["Dose", "Cause", "Original HR (95% CI)", "Corrected HR (95% CI)"]}
        rows={austria.rows.flatMap((r) => [
          [r.dose, "All causes", ci(r.original), <b key="all">{ci(r.corrected)}</b>],
          [r.dose, "COVID-19", ci(r.originalCovid), <b key="covid">{ci(r.correctedCovid)}</b>],
          [r.dose, "Other", ci(r.originalNonCovid), <b key="other">{ci(r.correctedNonCovid)}</b>],
        ])}
      />
      <p>
        HR compares the hazard of death with that in matched unvaccinated adults. Values below 1 indicate
        a lower observed hazard. {austria.limits}
      </p>
      <Links list={austria.sources} />
    </>
  );
}
function Austria() {
  return (
    <>
      <Card title="Austria · Mortality from the injection date, 2021–23">
        <div className="cs-call">
          <p>
            <b>First dose, COVID-19 death · 1.11 → 0.46.</b> The corrected table changes the direction of
            the estimate. Both versions use the same vaccinated death counts.
          </p>
        </div>
        <p>
          {austria.timing} {austria.matching}
        </p>
        <AustrianCounts />
      </Card>
      <Card title="Original and corrected estimates by dose">
        <Correction />
      </Card>
      <div className="ad-papers">
        {review(ioannidis[0], "Corrected July 2025")}
        {review(ioannidis[1], "Different comparison · 4 vs 3 doses")}
      </div>
    </>
  );
}
const { labels, notes } = breakthrough;
const lookup = new Map(breakthrough.rows.map((r) => [r.slice(0, 6).join(), r]));
const controls = ["Variant", "Age", "Sex", "Vaccination", "Doses", "Days to test"];
const caseHeads = ["Group", "Positive cases", "Deaths", "Death share", "ICU", "Hospital"];
function caseRow(name: string, row?: number[]) {
  return row
    ? [name, num(row[6]), num(row[7]), pct(row[7], row[6], 2), num(row[8]), num(row[9])]
    : [name, "—", "—", "—", "—", "—"];
}
function CaseFilters() {
  const [choice, choose] = useState([0, 0, 0, 0, 0, 0]);
  const result = lookup.get(choice.join());
  return (
    <Card title="Explore 14,960 people who tested positive">
      <p>
        IHU Méditerranée Infection · {breakthrough.source.period}. All recorded doses count, including
        partial schedules. The interval ends on the positive test date.
      </p>
      <div className="cp-controls">
        {controls.map((name, i) => (
          <Select
            key={name}
            label={name}
            items={labels[i]}
            choice={labels[i][choice[i]]}
            on={(value) => choose(choice.map((v, j) => (j === i ? labels[i].indexOf(value) : v)))}
          />
        ))}
      </div>
      <div aria-live="polite" className="au-results">
        {result ? (
          ["Positive cases", "Deaths", "Death share", "ICU admissions", "Hospitalizations"].map(
            (k, i) => (
              <div key={k}>
                <span>{k}</span>
                <b>{caseRow("", result)[i + 1]}</b>
              </div>
            ),
          )
        ) : (
          <p>No available group. The combination is incompatible or has fewer than 10 cases.</p>
        )}
      </div>
      <button className="au-reset" onClick={() => choose([0, 0, 0, 0, 0, 0])}>
        Reset filters
      </button>
      <p>
        {notes[0]} {notes[4]}
      </p>
      <Links
        list={[...marseille[0].sources, { label: "Study workbook", url: breakthrough.source.url }]}
      />
    </Card>
  );
}
function CaseTable({ time = false }: { time?: boolean }) {
  return (
    <>
      <Grid
        heads={[time ? "Dose to test (days)" : "Vaccination", ...caseHeads.slice(1)]}
        rows={
          time
            ? labels[5].slice(1).map((tag, i) => caseRow(tag, lookup.get([0, 0, 0, 2, 0, i + 1].join())))
            : labels[3].map((tag, i) => caseRow(tag, lookup.get([0, 0, 0, i, 0, 0].join())))
        }
      />
      <p>
        {notes[time ? 1 : 2]}{" "}
        {time
          ? "The six deaths among 366 early positive cases may have occurred later."
          : "These product counts lack denominators for everyone who received each product. A zero in a small group does not rule out risk."}
      </p>
    </>
  );
}
function CaseModels() {
  return (
    <>
      <Grid
        heads={["Adjustment", "Death odds ratio", "95% CI"]}
        rows={breakthrough.models.map((r) => [
          r.label,
          r.ratio.toFixed(2),
          r.low.toFixed(2) + "–" + r.high.toFixed(2),
        ])}
      />
      <p>{notes[3]}</p>
    </>
  );
}
function Cases() {
  return (
    <>
      <CaseFilters />
      <div className="cs-call">
        <p>
          <b>Fixed comparisons below cover the full source studies.</b> Filters change only the figures
          above. None of these files records the interval from a vaccine dose to death.
        </p>
      </div>
      <Card title="Vaccination status and product">
        <CaseTable />
      </Card>
      <Card title="Days from the most recent dose to a positive test">
        <CaseTable time />
      </Card>
      <Card title="Alpha and Delta · rerunning the published death model">
        <CaseModels />
      </Card>
      <div className="ad-papers">
        {review(marseille[0], "Observed cases")}
        {review(marseille[1], "Recalculated odds")}
      </div>
      <Card title="A separate study of early positive tests · Nov–Dec 2021">
        <Counts item={marseille[2]} />
      </Card>
      <div className="ad-papers">
        {review(marseille[2], "ADE hypothesis")}
        {review(marseille[3], "Same series · outcomes")}
      </div>
    </>
  );
}
const outcomes = ["Death through day 42", "Death through day 27", "ICU admission"];
const groups = Array.from(new Set(ihu.rows.map((r) => r.group)));
function Records({ group = "Cohort", col = 1 }: { group?: string; col?: number }) {
  return (
    <Grid
      heads={[group, ...ihu.groups, "Everyone"]}
      rows={ihu.rows
        .filter((r) => r.group === group)
        .map((r) => [
          r.label === "Periods 5–7" ? "22 Mar – 31 Dec 2021" : r.label,
          ...r.values.map((v) => share(v, col)),
          share(r.total, col),
        ])}
    />
  );
}
function Admission() {
  return (
    <>
      <Grid
        heads={["Days since admission", "Deaths", "Cumulative deaths"]}
        rows={ihu.deaths.map(([l, h, n], i) => [
          l === h ? String(l) : l + "–" + h,
          num(n),
          num(ihu.deaths.slice(0, i + 1).reduce((a, r) => a + r[2], 0)),
        ])}
      />
      <p>
        Two deaths on admission day and two on day 42 are included. Another 199 deaths fall outside the
        paper’s endpoint. The intervals use completed days since IHU admission. There is no vaccination
        date or brand in these records.
      </p>
    </>
  );
}
function VaccineModels() {
  return (
    <>
      <Grid
        heads={["Vaccination model", "Patients", "Deaths", "Odds ratio (95% CI)"]}
        rows={ihu.models
          .filter((r) => r.term === "VACCINATION")
          .map((r) => [r.label, num(r.n), num(r.deaths), ci(r.estimate)])}
      />
      <p>
        Table 3 reports 0.29 (0.12–0.67). Our ordinary logistic model gives {ci(ihu.models[2].estimate)}.
        Firth’s correction for small samples gives {ci(ihu.models[2].firth)}. This sensitivity check
        comes close, but does not identify the authors’ estimator.
      </p>
      <p>
        The main model uses age group, sex, period, care at entry, nine conditions and combination
        therapy. The next three rows omit care and treatment. Periods 5–7 start on 22 March 2021. Only
        six recorded vaccinated patients died through day 42.
      </p>
    </>
  );
}
const historyNote =
  "No recorded condition means zero flags for obesity, hypertension, diabetes, asthma, COPD, cancer, immunodeficiency, chronic heart disease and autoimmune disease. Other conditions may be present. All nine fields are blank wherever vaccination status is missing.";
function Missing() {
  const [group, setGroup] = useState("Care · 22 Mar – Dec 2021"),
    [outcome, setOutcome] = useState(outcomes[0]);
  return (
    <>
      <Gap />
      <Card title="30,423 adults · events per patient after IHU admission">
        <p>{notice}</p>
        <Records />
        <p>
          The first three periods precede rollout. All 11,723 records in those periods have unknown
          status. Missing information persists in later periods, especially among patients who died. The
          paper discloses the missing records. The vaccination model includes 73 of 535 deaths. The main
          treatment comparison retains all 535.
        </p>
        <div className="cs-call">
          <p>
            <b>22 March – 31 December 2021.</b> Status is missing for 848 of 1,392 direct hospital
            admissions (60.9%) and 85 of 11,402 patients first seen as outpatients (0.7%). The first
            group accounts for all 116 deaths of unknown status. The file gives no reason for the blanks.
          </p>
        </div>

        <div className="cp-controls">
          <Select label="Break down by" choice={group} items={groups} on={setGroup} />
          <Select label="Outcome" choice={outcome} items={outcomes} on={setOutcome} />
        </div>
        <Records group={group} col={outcomes.indexOf(outcome) + 1} />
        <p>
          Cells show events / patients and the percentage. Dashes mark inapplicable groups or fewer than
          ten patients. {historyNote}
        </p>
        <Links list={ihu.sources} />
      </Card>
      <Card title="Vaccination and death among complete records">
        <VaccineModels />
      </Card>
      <Card title="How the study’s 535 deaths were counted">
        <Admission />
      </Card>
    </>
  );
}
function Drugs() {
  return (
    <>
      <Grid
        heads={["Treatment", "All", "Outpatient first", "Direct admission", "Complete records"]}
        rows={ihu.treatments.map((r) => [
          r.name,
          ...[r.all, r.out, r.direct, r.complete].map((v) => share(v)),
        ])}
      />
      <p>
        Deaths through day 42 / patients. Direct admissions make up 8.8% of the combination group and
        24.9% of those on other regimens. The outpatient and inpatient groups have very different
        baseline risks.
      </p>
      <Grid
        heads={["Model", "Patients", "Paper", "Ordinary logistic", "Firth sensitivity"]}
        rows={ihu.models
          .filter((r) => r.term !== "VACCINATION")
          .map((r) => [
            r.term === "combo"
              ? r.label
              : r.term === "AZ"
                ? "Azithromycin"
                : r.term === "IVM"
                  ? "Ivermectin"
                  : "HCQ",
            num(r.n),
            ci(r.published),
            ci(r.estimate),
            ci(r.firth),
          ])}
      />
      <p>
        Adjusted odds ratios and 95% confidence intervals. Tables 2 and 3 compare HCQ plus azithromycin
        with other known treatment patterns. Table 4 includes three drugs in one model. Treatment was not
        randomized. Differences in severity and eligibility may remain after adjustment.
      </p>
      <Links list={ihu.sources.slice(0, 2)} />
    </>
  );
}
function Treatments() {
  return (
    <>
      <Card title="Marseille · hydroxychloroquine (HCQ), azithromycin and ivermectin">
        <p>{notice}</p>
        <Drugs />
      </Card>
      <Card title="Randomized trials · the effect of pooling participants">
        <Counts item={ioannidis[2]} />
        <p>
          Pooling the original 26 trials gives different treatment and control weights to high-risk
          hospitals. A within-trial comparison preserves randomization. The Marseille combination and the
          randomized HCQ comparisons cannot be pooled into one estimate.
        </p>
      </Card>
      <div className="ad-papers">
        {review(ioannidis[2], "Axfors, Ioannidis et al. · corrected analysis")}
        <section className="ad-paper">
          <div className="vx-kicker">Scope of review</div>
          <h3>Which Marseille paper?</h3>
          <p>
            We reanalysed the 30,423-person retrospective cohort. The separate 2020 Gautret trial was
            retracted and contributes no efficacy estimate here.
          </p>
          <Links
            list={[
              { label: "Retraction notice", url: "https://pubmed.ncbi.nlm.nih.gov/39730229/" },
              ...ihu.sources.slice(0, 2),
            ]}
          />
        </section>
      </div>
    </>
  );
}
function SummaryIFR() {
  return (
    <>
      <Grid
        heads={["Group", "Countries", "Published", "Reweighted", "From counts", "Per million*"]}
        rows={ifr.summary.map((r) => [
          r.group,
          r.countries,
          r.published + "%",
          fatality(r.recomputed),
          fatality(r.fromCounts),
          num(r.perMillion),
        ])}
      />
      <p>
        * Published deaths per million estimated infections. {ifr.limits[1]} {ifr.limits[2]}
      </p>
      <Links list={paperLinks} />
    </>
  );
}
function Waning() {
  return (
    <>
      <Grid
        heads={["Group", "No additional loss", "5% monthly loss", "Median country in primary analysis"]}
        rows={ifr.summary.map((r) => [
          r.group,
          fatality(r.withoutWaning),
          fatality(r.withFive),
          r.medianCountry,
        ])}
      />
      <p>
        {ifr.limits[4]} The extra decimals help compare calculations. They do not reflect the statistical
        precision of the surveys.
      </p>
    </>
  );
}
function Fatality() {
  const [group, setGroup] = useState(ifr.summary[0].group);
  return (
    <>
      <Card title="Before vaccination · infection fatality rate (IFR)">
        <p>{ifr.limits[0]} We recovered all four medians to the precision shown in the papers.</p>
        <SummaryIFR />
      </Card>
      <Card title="Sensitivity to declining antibody levels">
        <Waning />
      </Card>
      <Card title="Country estimates">
        <div className="cp-controls">
          <Select
            label="Population"
            items={ifr.summary.map((r) => r.group)}
            choice={group}
            on={setGroup}
          />
        </div>
        <p>{ifr.limits[3]}</p>
        <div className="cs-call">
          <p>{ifr.limits[5]}</p>
        </div>
        <Grid
          heads={["Country", "Surveys", "Reweighted", "From counts", "No loss", "5% loss"]}
          rows={ifr.countries
            .filter((x) => x.group === group)
            .map((r) => [
              r.country,
              r.surveys,
              ...[r.ifr, r.fromCounts, r.withoutWaning, r.withFive].map(fatality),
            ])}
        />
        <Links list={ifr.sources} />
      </Card>
    </>
  );
}
function NumberChecks() {
  const check = (name: string, a: number, b: number) => [
    name,
    num(a),
    num(b),
    a === b ? "Match" : (b > a ? "+" : "") + num(b - a),
  ];
  return (
    <>
      <h3>Brouqui et al. · 30,423 patients</h3>
      <Grid
        heads={["Item", "Printed", "Recount", "Difference"]}
        rows={(ihu.checks as [string, number, number][]).map(([label, a, b]) => check(label, a, b))}
      />
      <p>
        12,948 + 3,115 gives the stated 16,063 complete records. Period 4 is the first with recorded
        vaccination, so the printed period 1 cannot serve as the reference here. The variant total
        matches before excluding 114 missing treatment records. The intended denominator needs
        clarification.
      </p>
      <h3>Fournier et al. · 14,960 positive tests</h3>
      <Grid
        heads={["Item", "Printed", "Recount", "Difference"]}
        rows={breakthrough.checks.map((t) => check(t.label, t.published, t.observed))}
      />
      <p>
        One vaccinated Alpha death changes age category. The total stays at seven. The Marseille-4 count
        uses the exact workbook label.
      </p>
      <Links list={[ihu.sources[0], ...marseille[0].sources]} />
    </>
  );
}
function Audit() {
  return (
    <>
      <Card title="Article tables against the underlying files">
        <NumberChecks />
      </Card>
      <Card title="Houhamdi et al. · Omicron and Delta">
        <Counts item={marseille[2]} />
        <p>
          {marseille[2].evidence} {marseille[3].evidence}
        </p>
        <Links list={marseille[2].sources} />
      </Card>
      <Card title="France · an unresolved estimate">
        <p>{ifr.limits[5]}</p>
        <Links list={paperLinks} />
      </Card>
      <Card title="Source files and limitations">
        <p>
          {notice} {ihu.note}
        </p>
        <Links list={ihu.sources} />
        <p>
          We do not sum overlapping cohorts, assign missing vaccination status or use the interval to a
          test as time to death. Evidence JSON includes input checksums, model results, group definitions
          and links. Individual records stay outside the dashboard.
        </p>
        <Links list={[...austria.sources, ...ifr.sources]} />
      </Card>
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
        <div>Ioannidis &amp; Raoult · Evidence audit</div>
        <b>{String(i).padStart(2, "0")} / 10</b>
      </div>
    </section>
  );
}
const Print = memo(function Print() {
  return (
    <div className="vx-print ft-print dz-print ad-print au-print">
      <Page
        i={1}
        title="Ioannidis &amp; Raoult"
        lead="Only the Austrian comparison measures death in the first two weeks after vaccination. Marseille gives us records of positive tests and deaths after admission. The surveys estimate mortality per infection before vaccination."
      >
        <Gap />
        <h3>What each comparison can establish</h3>
        {briefs.slice(0, 5).map(([tag, , body]) => (
          <p key={tag}>
            <b>{tag}.</b> {body}
          </p>
        ))}
        <div className="fp-note">
          {notice} We keep the cohorts separate because some patients may appear in multiple studies.
        </div>
        <Links list={[ihu.sources[0], ihu.sources[1], austria.sources[1], marseille[0].sources[0]]} />
      </Page>
      <Page
        i={2}
        title="The first two weeks in Austria"
        lead="Riedmann, Ioannidis and colleagues studied 4,324,485 previously infected adults in 2021–23. A July 2025 correction changed the first-dose COVID death hazard ratio from 1.11 to 0.46."
      >
        <p>
          {austria.timing} {austria.matching}
        </p>
        <h3>Deaths among recipients by dose</h3>
        <AustrianCounts />
        <h3>Matched hazard ratios versus unvaccinated controls</h3>
        <Correction />
        <div className="fp-note">
          All four corrected all-cause ratios fall below 1. The similarly low ratios for non-COVID deaths
          suggest selection. People who are acutely ill may postpone vaccination. The estimates cannot
          separate this from a vaccine effect.
        </div>
      </Page>
      <Page
        i={3}
        title="Infections after vaccination"
        lead="Fournier, Raoult and colleagues studied 14,960 people who tested positive in Marseille. The data include partially vaccinated people and five product groups."
      >
        <CaseTable />
        {review(marseille[0], "IHU · 18 January – 13 August 2021")}
        <h3>When did vaccinated cases test positive?</h3>
        <CaseTable time />
        <Links
          list={[{ label: "Supplementary table 1 · patient workbook", url: breakthrough.source.url }]}
        />
      </Page>
      <Page
        i={4}
        title="Does timing support ADE?"
        lead="These studies do not establish antibody-dependent enhancement. We would need the number of people at risk at each interval and evidence linking antibodies to worse infection or illness."
      >
        <h3>Alpha and Delta · death among detected cases</h3>
        <CaseModels />
        {review(marseille[1], "Independent recalculation · Jan–Aug 2021")}
        <h3>Omicron and Delta · cases with a known dose interval</h3>
        <Counts item={marseille[2]} />
        {review(marseille[2], "A separate study · Nov–Dec 2021")}
        <p>
          The study recorded one death among 1,119 Omicron cases and 39 among 3,075 Delta cases. Median
          ages differed and follow-up was limited. These counts cannot establish a booster effect.
        </p>
      </Page>
      <Page
        i={5}
        title="Whose vaccination status is missing?"
        lead="Brouqui, Raoult and colleagues reported 535 deaths through day 42 among 30,423 adults in Marseille. The source file includes vaccination status for just 73 of those deaths."
      >
        <h3>Deaths through day 42 / patients · all causes</h3>
        <Records />
        <Records group="Period" />
        <p>
          All 11,723 records in periods 1–3 lack status. The paper discloses missing records. In periods
          5–7, all 116 deaths with unknown status were direct admissions. Dashes mean unavailable or
          fewer than ten patients.
        </p>
        <Records group="Care · 22 Mar – Dec 2021" />
        <h3>Reconstructing the endpoint</h3>
        <Admission />
        <div className="fp-note">{notice}</div>
        <Links list={ihu.sources} />
      </Page>
      <Page
        i={6}
        title="History, age and sex"
        lead="The Marseille complete-record model covers 16,063 patients. Its odds ratios describe selected patients with COVID-19. They cannot measure the risk among everyone vaccinated."
      >
        <h3>Deaths through day 42 / patients</h3>
        <Records group="Recorded conditions" />
        <p>{historyNote}</p>
        <h3>Patients with none of the nine conditions recorded</h3>
        <Records group="No recorded condition · age" />
        <Records group="No recorded condition · sex" />
        <h3>Refitting the vaccination model</h3>
        <VaccineModels />
        <Links list={ihu.sources.slice(0, 2)} />
      </Page>
      <Page
        i={7}
        title="Hydroxychloroquine and mortality"
        lead="The Marseille records reproduce the main association for hydroxychloroquine (HCQ) plus azithromycin. Randomized trials address a different question about HCQ."
      >
        <Drugs />
        <h3>Why trial allocation matters</h3>
        <Counts item={ioannidis[2]} />
        {review(ioannidis[2], "Randomized comparisons")}
        <p>The separate retracted Gautret trial contributes no efficacy estimate here.</p>
      </Page>
      <Page i={8} title="Fatality before vaccination" lead={ifr.limits[0]}>
        <h3>Country medians · 44 surveys</h3>
        <SummaryIFR />
        <h3>Antibody loss and estimated infection counts</h3>
        <Waning />
        <p>{ifr.limits[3]}</p>
        <div className="fp-note">{ifr.limits[5]}</div>
        <Links list={ifr.sources} />
      </Page>
      <Page
        i={9}
        title="Where the numbers differ"
        lead="We compared published tables with the records and recalculated simple percentages. A discrepancy warrants checking the definitions, source version and analysis code. It does not establish fraud."
      >
        <NumberChecks />
        <h3>Houhamdi et al. · two checks</h3>
        <p>
          {marseille[2].evidence} {marseille[3].evidence}
        </p>
        <Links list={marseille[2].sources} />
      </Page>
      <Page
        i={10}
        title="Changing the comparison group"
        lead="Two Austrian studies use different controls, endpoints and timing rules. Their populations overlap. We report each separately."
      >
        {review(ioannidis[0], "Vaccinated vs unvaccinated · two weeks")}
        {review(ioannidis[1], "Four vs three doses · late 2022 and 2023")}
        <Counts item={ioannidis[1]} />
        <h3>What can be reproduced?</h3>
        <p>
          We reanalysed the two Marseille files, refit death models and reweighted the published survey
          estimates. For Austria, the late 2021 Omicron series and the randomized trial synthesis, we
          checked the published comparisons and corrections. We did not have individual records for those
          comparisons.
        </p>
        <p>
          The dashboard supplies filters for variant, age, sex, vaccination, dose and interval to
          testing. The evidence download includes aggregate results, source links and checksums. No
          patient records appear in the export.
        </p>
      </Page>
    </div>
  );
});

function download() {
  const data = { austria, ihu, breakthrough, ifr, marseille, ioannidis };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data)], { type: "application/json" }));
  a.download = "Ioannidis-and-Raoult.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
const selectedTopic = () =>
  typeof window === "undefined"
    ? 0
    : Math.max(0, topics.indexOf(new URLSearchParams(location.search).get("focus") ?? ""));
export default function Authors({ tabs, portable = false }: { tabs?: ReactNode; portable?: boolean }) {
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
    <article className="vx rw ft cp dz oa ad cs au">
      <div className="vx-screen">
        <div className="vx-heading">
          <div>
            <div className="vx-kicker">
              Mortality investigation <span /> 28 Dec 2026
            </div>
            <h1>Ioannidis &amp; Raoult</h1>
            <small>Marseille records · Austrian mortality · Infection fatality before vaccination</small>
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
              <a
                className="vx-pdf"
                href="/static/ioannidis-and-raoult.pdf"
                download="Ioannidis-and-Raoult.pdf"
              >
                <FileText size={16} />
                Download PDF
              </a>
            )}
          </div>
        </div>
        {tabs}
        <div className="oa-nav" role="group" aria-label="Ioannidis and Raoult review">
          {topics.map((label, i) => (
            <button key={label} aria-pressed={i === view} onClick={() => open(i)}>
              {label}
            </button>
          ))}
        </div>
        {view === 0 ? (
          <Summary
            open={(i) => {
              open(i);
              window.scrollTo(0, 0);
            }}
          />
        ) : view === 1 ? (
          <Austria />
        ) : view === 2 ? (
          <Cases />
        ) : view === 3 ? (
          <Missing />
        ) : view === 4 ? (
          <Treatments />
        ) : view === 5 ? (
          <Fatality />
        ) : (
          <Audit />
        )}
      </div>
      <Print />
    </article>
  );
}
