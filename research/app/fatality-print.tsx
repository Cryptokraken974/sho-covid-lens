import type { ReactNode } from "react";
import {
  series,
  findings,
  sources,
  lookup,
  source,
  refUrl,
  num,
  count,
  fmt,
  type Row,
  type Series,
} from "./fatality";

function finding(id: string) {
  const f = findings.find((item) => item.id === id);
  if (!f) throw new Error("Missing mortality finding " + id);
  return f;
}
function select(s: Series, fields: Partial<Row>) {
  const result = s.rows.find((r) => Object.entries(fields).every(([k, v]) => r[k as keyof Row] === v));
  if (!result) throw new Error("Missing row in " + s.id + " " + JSON.stringify(fields));
  return result;
}
function bounds(r: Row) {
  return r.low !== null && r.high !== null ? num(r.low) + "–" + num(r.high) : "—";
}
function compact(r: Row) {
  return num(r.value, 3) + " (" + num(r.low, 3) + "–" + num(r.high, 3) + ")";
}
function estimate(r: Row) {
  if (r.value === null) return r.high === null ? "—" : "Upper " + num(r.high);
  return num(r.value) + (r.low !== null ? " (" + bounds(r) + ")" : "");
}
function perMillion(r: Row) {
  return r.value === null ? "—" : num(r.value * 10000, 6);
}
function citation(id: string, label: string, page?: number) {
  return (
    <a href={refUrl({ id, at: label, page })}>
      {label}
      {page ? " · p. " + page : ""}
    </a>
  );
}
function Sheet({
  n,
  section,
  title,
  intro,
  children,
  refs,
}: {
  n: number;
  section: string;
  title: string;
  intro: ReactNode;
  children: ReactNode;
  refs: ReactNode;
}) {
  return (
    <section className="fp-sheet">
      <div className="fp-banner">
        <b>COVID Lens</b>
        <span>Mortality review</span>
        <strong>{section}</strong>
      </div>
      {n === 1 ? <h1>{title}</h1> : <h2>{title}</h2>}
      <p className="fp-intro">{intro}</p>
      {children}
      <div className="fp-foot">
        <div>{refs}</div>
        <b>{String(n).padStart(2, "0")} / 15</b>
      </div>
    </section>
  );
}

function Grid({
  columns,
  rows,
  dense = false,
}: {
  columns: string[];
  rows: ReactNode[][];
  dense?: boolean;
}) {
  return (
    <table className={dense ? "fp-table fp-dense" : "fp-table"}>
      <thead>
        <tr>
          {columns.map((c) => (
            <th key={c} scope="col">
              {c}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map(([first, ...rest], i) => (
          <tr key={i}>
            <th scope="row">{first}</th>
            {rest.map((c, j) => (
              <td key={j}>{c}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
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

function Cover() {
  const winter = lookup("age-winter");
  const old = lookup("denmark-wave2-30");
  const ward = lookup("age-ward");
  return (
    <Sheet
      n={1}
      section="Overview"
      title="COVID-19 mortality by age and health history"
      intro="Risk rose steeply with age. Within the same age group, people with recorded conditions often faced greater risk. Both patterns depended on when and how the studies counted infections and deaths."
      refs={
        <>
          {citation("age-england", "Ward et al.", 6)}
          {citation("denmark-early-sup", "Kaspersen et al. · Tables 2–3")}
          {citation("age-winter", "UKHSA · Table 2")}
        </>
      }
    >
      <div className="fp-leads">
        <div>
          <b>{fmt(select(ward, { age: "National", date: "2021-01-03" }), ward)}</b>
          <span>
            Estimated fatality per infection in England at the January 2021 peak. By February 2023 the
            same model gave {fmt(select(ward, { age: "National", date: "2023-02-12" }), ward)}.
          </span>
        </div>
        <div>
          <b>
            {fmt(select(old, { age: "61–69", condition: "Recorded comorbidity", sex: "Both" }), old)}
          </b>
          <span>
            Estimated 30-day fatality at ages 61–69 with a qualifying diagnosis in Denmark’s second wave,
            versus{" "}
            {fmt(select(old, { age: "61–69", condition: "No recorded comorbidity", sex: "Both" }), old)}{" "}
            without one.
          </span>
        </div>
        <div>
          <b>{fmt(select(winter, { age: "3+" }), winter)}</b>
          <span>
            Winter 2023–24 estimate in England for ages 3 and up. A new survey used a different death
            definition, so this estimate stands separately.
          </span>
        </div>
      </div>
      <p>
        These are separate historical estimates. Combining them would mix populations, vaccination
        histories and definitions of death. The review therefore keeps each study’s denominator and time
        window visible.
      </p>
      <h3>Which question does each study answer?</h3>
      <dl className="fp-key">
        <dt>Infection fatality (IFR)</dt>
        <dd>
          Deaths per estimated infection, including infections that routine testing missed. The
          denominator depends on a survey or model.
        </dd>
        <dt>Case fatality (CFR)</dt>
        <dd>
          Deaths among detected cases. Who was tested and how long researchers followed them both matter.
        </dd>
        <dt>Population mortality</dt>
        <dd>
          Deaths in a defined population over time, including uninfected residents in the denominator.
        </dd>
        <dt>Share of deaths</dt>
        <dd>
          The fraction of deaths with a given characteristic. It cannot tell us the risk for everyone
          with that characteristic.
        </dd>
      </dl>
      <Note title="How to use this review">
        Pages 2–6 cover age, time and cause of death. Pages 7–10 examine diagnoses. Pages 11–13 cover
        death records. Pages 14–15 list unresolved checks and sources. These selected historical
        estimates cannot predict an individual’s risk today.
      </Note>
    </Sheet>
  );
}

function AgeCurve({ data }: { data: Row[] }) {
  const x = (age: number) => 52 + ((age - 1) * 522) / 99;
  const y = (v: number) => 14 + (2 - Math.log10(v)) * 32;
  function path(rows: Row[], key: "low" | "high" | "value") {
    return rows.map((r) => x(Number(r.age)) + "," + y(r[key]!)).join(" ");
  }
  return (
    <svg
      className="fp-curve"
      role="img"
      aria-label="Modelled infection fatality falls in early childhood and rises with age. Shading indicates 95% uncertainty."
      viewBox="0 0 596 202"
    >
      {[100, 10, 1, 0.1, 0.01, 0.001].map((v) => (
        <g key={v}>
          <line x1={52} y1={y(v)} x2={574} y2={y(v)} stroke="#d4e0e0" strokeWidth="0.8" />
          <text x="44" y={y(v) + 3} textAnchor="end">
            {v}%
          </text>
        </g>
      ))}
      <polygon points={path(data, "high") + " " + path([...data].reverse(), "low")} fill="#b9e4dc" />
      <polyline points={path(data, "value")} fill="none" stroke="#006d60" strokeWidth="2.3" />
      {[1, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100].map((v) => (
        <text key={v} x={x(v)} y="193" textAnchor="middle">
          {v}
        </text>
      ))}
    </svg>
  );
}

function Age() {
  const s = lookup("age-global");
  return (
    <Sheet
      n={2}
      section="International model · 2020"
      title="Age changes the scale of risk"
      intro={finding("age-gradient").summary}
      refs={
        <>
          {citation("age-global", "COVID-19 Forecasting Team · The Lancet · Table 1", 8)}
          {citation("age-global", "Methods", 2)}
        </>
      }
    >
      <h3>Deaths per infection by age in years</h3>
      <AgeCurve data={s.rows} />
      <p className="fp-small">
        Each vertical step is a tenfold change. The shaded band shows the model’s 95% uncertainty
        interval. The curve covers ages 1–100. See page 4 for infants.
      </p>
      <Grid
        dense
        columns={["Age", "Fatality", "95% uncertainty (%)", "Deaths per million infections"]}
        rows={s.rows
          .filter((r) => [1, 7, 18, 30, 40, 50, 60, 70, 80, 90, 100].includes(+r.age))
          .map((r) => [r.age, fmt(r, s), bounds(r), perMillion(r)])}
      />
      <h3>Where the numbers come from</h3>
      <p>
        From April 2020 to January 2021, 718 surveys provided 3,012 age-specific observations. The model
        accounts for waning antibodies, test performance and incomplete reporting of deaths directly
        attributed to COVID-19.
      </p>
      <Note title="Why there is no universal average">
        An overall estimate depends on which ages became infected. Each point here combines multiple
        settings. Data are sparse at the extremes, and the curve predates widespread vaccination.
      </Note>
    </Sheet>
  );
}

function England() {
  const ward = lookup("age-ward");
  const winter = lookup("age-winter");
  const dates = ["2021-01-03", "2022-01-02", "2023-02-12"];
  return (
    <Sheet
      n={3}
      section="England · 2020–24"
      title="Risk varied over time within each age band"
      intro={
        <>
          England’s national estimate fell from 0.973% on 3 January 2021 to 0.100% on 12 February 2023.
          Among those aged 75 and older, it fell from 16.95% to 0.684% over the same period.
        </>
      }
      refs={
        <>
          {citation("age-england", "Ward et al. · Nature Communications", 6)}
          {citation("age-ward", "Source workbook")}
          {citation("age-winter", "UKHSA · winter study, Table 2")}
        </>
      }
    >
      <h3>Deaths per estimated infection (%) at three observation midpoints</h3>
      <Grid
        dense
        columns={["Age", "3 Jan 2021", "2 Jan 2022", "12 Feb 2023"]}
        rows={ward.rows
          .filter((r) => r.date === dates[0])
          .map((r) => [r.age, ...dates.map((date) => compact(select(ward, { date, age: r.age })))])}
      />
      <p className="fp-small">
        Parentheses show 95% credible intervals. The national row covers the entire study population. The
        published age bands begin at six.
      </p>
      <p>
        Ward and colleagues linked community survey estimates of infections to all recorded deaths within
        60 days of a positive PCR test. This can include unrelated deaths and miss fatal infections that
        went untested.
      </p>
      <h3>A separate winter survey in England</h3>
      <p>
        From 14 November 2023 to 3 March 2024, UKHSA studied ages three and older. It counted deaths
        listing COVID-19 as a cause or occurring within 43 days of a positive test.
      </p>
      <Grid
        columns={["Age", "Fatality", "95% credible interval (%)", "Per million infections"]}
        rows={winter.rows.map((r) => [r.age, fmt(r, winter), bounds(r), perMillion(r)])}
      />
      <Note title="The series cannot isolate one cause">
        Immunity, variants, treatment, testing and survey participation changed together. The winter
        study used a new survey and death rule. Its youngest estimate has especially wide relative
        uncertainty.
      </Note>
    </Sheet>
  );
}

function Children() {
  const infections = lookup("age-child-ifr");
  const cases = lookup("age-child-cases");
  const pop = lookup("age-child-population");
  const health = lookup("age-child-health");
  return (
    <Sheet
      n={4}
      section="England · March 2020 – December 2021"
      title="How often did infection contribute to a child’s death?"
      intro={finding("age-review").summary}
      refs={
        <>
          {citation("age-children", "Bertran et al. · PLOS Medicine · case review", 4)}
          {citation("age-children", "Conditions", 10)}
          {citation("age-children", "Age totals", 12)}
        </>
      }
    >
      <p>
        Reviewers used clinician reports, hospital records, death certificates and post-mortem
        information. At least two reviewers assessed each death. The review could miss children who were
        never tested or died later.
      </p>
      <h3>The same deaths per million infections, cases or residents</h3>
      <Grid
        columns={[
          "Age",
          "Deaths",
          "Est. infections",
          "Per 1m infections",
          "Per 1m cases",
          "Per 1m residents",
        ]}
        rows={infections.rows.map((r) => [
          r.age,
          count(r.deaths),
          count(r.base),
          perMillion(r),
          perMillion(select(cases, { age: r.age })),
          perMillion(select(pop, { age: r.age })),
        ])}
      />
      <p className="fp-small">
        The final row combines all ages under 20. The population column covers 22 months. People can have
        more than one infection. Small counts are imprecise and the study supplied no intervals for these
        calculations.
      </p>
      <h3>Health history of the 81 children and young people</h3>
      <Grid
        columns={["Recorded history", "Deaths", "Share of 81 deaths"]}
        rows={health.rows.map((r, i) => [
          i > 1 ? "Of those with a condition · " + r.condition.toLowerCase() : r.condition,
          count(r.deaths),
          fmt(r, health),
        ])}
      />
      <p>
        The last three rows divide the group with at least one recorded condition into mutually exclusive
        categories. We lack counts of infected children in each health category, so we cannot calculate
        condition-specific infection fatality.
      </p>
      <Note title="How much does the denominator matter?">
        The same 81 deaths correspond to 6.97 deaths per million estimated infections and 27.54 per
        million confirmed cases. We use full-period estimates because variant dates conflict in the
        paper. Page 14 gives the details.
      </Note>
    </Sheet>
  );
}

function Germany() {
  const s = lookup("germany-children");
  return (
    <Sheet
      n={5}
      section="Germany · March 2020 – May 2021"
      title="What can we estimate for children without a known condition?"
      intro={finding("germany-pediatric-rate").summary}
      refs={
        <>
          {citation("germany-children", "Sorg et al. · cohort", 2)}
          {citation("germany-children", "Assumptions", 4)}
          {citation("germany-children", "Tables 1–2", 6)}
        </>
      }
    >
      <p>
        {s.numerator} The study used the national count to estimate risk in all children. It obtained
        medical histories for the smaller subgroup from the hospital registry.
      </p>
      {["All", "No recorded comorbidity"].map((k, i) => (
        <div key={k}>
          <h3>{i ? "Children with no recorded condition" : "All children"}</h3>
          <Grid
            columns={["Age", "Deaths", "Est. infections", "Published IFR", "Per million¹"]}
            rows={s.rows
              .filter((r) => r.condition === k)
              .map((r) => [
                r.age,
                count(r.deaths),
                count(r.base),
                fmt(r, s),
                num((r.deaths! * 1e6) / r.base!, 3),
              ])}
          />
        </div>
      ))}
      <p className="fp-small">
        ¹ Deaths per million estimated infections recomputed before rounding. The second group is a
        subset of the first. The last row of each table combines the three age bands.
      </p>
      <h3>How the researchers estimated infections</h3>
      <p>
        {s.method} {s.denominator} If children with a medical history were more likely to enter the
        registry, this assumption could underestimate infections among those without a condition.
      </p>
      <Note title="How to interpret the zeroes">
        The study observed no deaths in two age groups without recorded conditions. That leaves
        uncertainty about rare outcomes. The published intervals vary infection counts alone. Because the
        registry missed one death, subtraction cannot identify the precise number with a pre-existing
        condition.
      </Note>
    </Sheet>
  );
}
function Spain() {
  const confirmed = lookup("age-spain-confirmed");
  const excess = lookup("age-spain-excess");
  const result = finding("age-definition");
  return (
    <Sheet
      n={6}
      section="Spain · first wave to 15 July 2020"
      title="Two ways to count deaths in Spain"
      intro={result.summary + " " + result.evidence}
      refs={
        <>
          {citation("age-spain", "Pastor-Barriuso et al. · BMJ · Table 1", 4)}
          {citation("age-spain", "Survey methods", 3)}
        </>
      }
    >
      <h3>Confirmed deaths per estimated infection (%)</h3>
      <Grid
        dense
        columns={["Age", "Men · deaths", "Men (%)", "Women · deaths", "Women (%)"]}
        rows={confirmed.rows
          .filter((r) => r.sex === "Male")
          .map((r) => {
            const w = select(confirmed, { age: r.age, sex: "Female" });
            return [r.age, count(r.deaths), estimate(r), count(w.deaths), estimate(w)];
          })}
      />
      <p className="fp-small">
        Parentheses show 95% confidence intervals. Rounding to two decimal places hides three confirmed
        deaths among boys aged 0–9 and two among girls of the same age.
      </p>
      <h3>Replacing confirmed deaths with excess deaths</h3>
      <p>
        The ENE-COVID antibody survey estimated infections in April–June 2020. Researchers removed
        nursing home deaths to match the community sample. These calculations keep that same denominator.
      </p>
      <Grid
        columns={["Group", "Est. infections", "Excess deaths", "Excess per infection (%)"]}
        rows={excess.rows
          .filter((r) => ["All ages", "70–79", "80+"].includes(r.age))
          .map((r) => [r.sex + " · " + r.age, count(r.base), count(r.deaths), estimate(r)])}
      />
      <Note title="What can explain the difference?">
        Confirmed counts can miss fatal infections. Deaths above the expected all-cause baseline may
        include the indirect effects of disrupted care and other changes. The two estimates do not
        establish upper and lower bounds on deaths caused directly by COVID-19.
      </Note>
    </Sheet>
  );
}

function Denmark() {
  const a = lookup("denmark-wave1-30"),
    b = lookup("denmark-wave2-30");
  const omicron = [
    "denmark-omicron-30",
    "denmark-omicron-30-cfr",
    "denmark-omicron-60",
    "denmark-omicron-60-cfr",
  ].map(lookup);
  return (
    <Sheet
      n={7}
      section="Denmark · antibody surveys"
      title="Comparing adults of the same age"
      intro={finding("denmark-health").summary + " " + finding("denmark-health").evidence}
      refs={
        <>
          {citation("denmark-early", "Kaspersen et al. · J Infect Dis")}
          {citation("denmark-early-sup", "Tables 2–4")}
          {citation("denmark-omicron", "Erikstrup et al. · Table 3", 7)}
        </>
      }
    >
      <h3>30-day infection fatality (%) by recorded condition</h3>
      <Grid
        columns={["Age", "Hospital history", "Wave 1 · 2020", "Wave 2 · 2020–21"]}
        rows={a.rows
          .filter((r) => r.sex === "Both")
          .map((r) => [
            r.age,
            r.condition.startsWith("No ") ? "None recorded" : "At least one",
            estimate(r),
            estimate(select(b, { age: r.age, sex: "Both", condition: r.condition })),
          ])}
      />
      <p className="fp-small">
        Wave 1 covered weeks 11–42 of 2020. Wave 2 ran from week 43 to week 6 of 2021. Parentheses show
        95% confidence intervals. “Upper” gives the only disclosed limit. A printed zero reflects sparse
        events and cannot exclude risk.
      </p>
      <p>
        A hospital contact for any of 25 diagnosis groups in five years qualified. Primary care diagnoses
        could be missed. Researchers used donor antibody surveys to estimate infections, assuming the
        same prevalence in both health groups within age and region. If people with diagnoses avoided
        exposure, their fatality estimate could be too low.
      </p>
      <h3>Omicron wave · 5 January to 15 March 2022</h3>
      <p>
        Among people without recorded conditions, the same deaths produced different results per
        estimated infection (IFR) and per detected case (CFR). Percentages below use separate 30- and
        60-day windows.
      </p>
      <Grid
        columns={["Age", "30-day IFR", "30-day CFR", "60-day IFR", "60-day CFR"]}
        rows={omicron[0].rows
          .filter((r) => r.sex === "Both")
          .map((r) => [r.age, ...omicron.map((s) => fmt(select(s, { age: r.age, sex: "Both" }), s))])}
      />
      <Note title="Three reasons to avoid a direct wave comparison">
        By 2022 vaccination was widespread, the study used a new list of 12 diagnosis groups, and the
        denominator came from a different antibody survey. Deaths following a positive test may have
        unrelated causes.
      </Note>
    </Sheet>
  );
}

function Matrix() {
  const matrix = lookup("age-matrix");
  const columns = [...new Set(matrix.rows.map((r) => r.condition))];
  const base = lookup("denmark-cases-odds");
  const adjusted = lookup("denmark-cases-adjustment");
  const health = lookup("denmark-cases");
  return (
    <Sheet
      n={8}
      section="Denmark · 27 February – 19 May 2020"
      title="What does a diagnosis count tell us?"
      intro="Among the first 11,122 detected cases, 577 died. The study counted deaths from any cause between two days before and 30 days after the first positive PCR result. Early testing favoured severe disease."
      refs={
        <>
          {citation("age-cases", "Reilev et al. · Figure 3", 10)}
          {citation("denmark-cases-xml", "Tables 1–2")}
          {citation("denmark-cases-sup", "Supplementary Table 4")}
        </>
      }
    >
      <h3>Deaths among diagnosed cases by age and number of conditions</h3>
      <Grid
        columns={["Age", "None recorded", "One", "Two", "Three", "Four or more"]}
        rows={[...new Set(matrix.rows.map((r) => r.age))].map((age) => [
          age,
          ...columns.map((condition) => {
            const r = select(matrix, { age, condition });
            return r.value === null ? "—" : fmt(r, matrix);
          }),
        ])}
        dense
      />
      <p className="fp-small">
        The authors counted 17 specified conditions. A dash marks a printed zero, which can mean a value
        below 0.5% or an empty cell. The figure gives no subgroup sizes or intervals.
      </p>
      <h3>Selected diagnoses in the same patients</h3>
      <Grid
        columns={["Condition", "Deaths / cases", "Age + sex OR", "Plus count OR"]}
        rows={adjusted.rows
          .filter((r) =>
            [
              "Chronic lung diseases",
              "Hypertension",
              "Ischaemic heart disease",
              "Heart failure",
              "Stroke",
              "Diabetes",
              "Dementia",
              "Any cancer",
              "Hospital-diagnosed kidney disease",
              "Organ transplantation",
            ].includes(r.condition),
          )
          .map((r) => {
            const c = select(health, { condition: r.condition });
            return [
              r.condition,
              count(c.deaths) + " / " + count(c.base),
              estimate(select(base, { condition: r.condition })),
              estimate(r),
            ];
          })}
        dense
      />
      <p className="fp-small">
        Odds ratios (OR) compare the odds of death with and without each diagnosis. Parentheses show 95%
        confidence intervals. The last column also adjusts for total condition count.
      </p>
      <Note title="Why the hypertension estimate crosses 1">
        {finding("denmark-case-history").interpretation}
      </Note>
    </Sheet>
  );
}

function Open() {
  const full = lookup("conditions-open-full");
  const basic = lookup("conditions-open-age");
  const bp = lookup("conditions-open-bp");
  const all = lookup("conditions-open-risk").rows[0];
  return (
    <Sheet
      n={9}
      section="England · 1 February – 6 May 2020"
      title="Pre-existing conditions in primary care"
      intro={
        <>
          In OpenSAFELY, {count(all.deaths)} of {count(all.base)} registered adults had COVID-19 on their
          death certificates. This population included people who never became infected.
        </>
      }
      refs={
        <>
          {citation("conditions-open", "Williamson et al. · Nature · counts", 25)}
          {citation("conditions-open", "Models", 26)}
          {citation("conditions-open", "Kidney function", 27)}
          {citation("conditions-open", "Age interaction", 4)}
        </>
      }
    >
      <h3>Deaths and hazard ratios among adults aged 18+</h3>
      <Grid
        dense
        columns={["History before baseline", "Deaths / adults", "Age + sex HR", "Full HR (95% CI)"]}
        rows={full.rows
          .filter(
            (r) =>
              r.condition.startsWith("BMI ") ||
              [
                "High blood pressure or hypertension",
                "Chronic respiratory disease excluding asthma",
                "Asthma · no recent oral steroids",
                "Asthma · recent oral steroids",
                "Chronic heart disease",
                "Diabetes · HbA1c <58 mmol/mol",
                "Diabetes · HbA1c ≥58 mmol/mol",
                "Non-blood cancer · <1 year",
                "Blood cancer · <1 year",
                "Kidney function · eGFR 30–<60",
                "Kidney function · eGFR <30",
                "Liver disease",
                "Stroke or dementia",
                "Other neurological disease",
                "Organ transplant",
                "Rheumatoid arthritis, lupus or psoriasis",
                "Other immunosuppressive condition",
              ].includes(r.condition),
          )
          .map((r) => [
            r.condition,
            count(r.deaths) + " / " + count(r.base),
            num(select(basic, { condition: r.condition }).value),
            estimate(r),
          ])}
      />
      <p className="fp-small">
        A hazard ratio (HR) compares death rates at a given moment among those still followed. The
        comparator lacks the diagnosis or impairment, or has no recorded obesity for body mass index
        (BMI). Cancer years measure time since diagnosis. HbA1c is in mmol/mol. Kidney filtration (eGFR)
        is in mL/min/1.73 m².
      </p>
      <p>
        The full model included age, sex, BMI, smoking, deprivation and coexisting conditions, stratified
        by region. The ratios varied over follow-up, so a single number can obscure changes over time.
      </p>
      <h3>Hypertension in a separate age interaction analysis</h3>
      <Grid dense columns={bp.rows.map((r) => r.age)} rows={[bp.rows.map((r) => estimate(r))]} />
      <Note title="Within each age band">
        These HRs and 95% confidence intervals (CI) compare adults with and without high blood pressure
        or a diagnosis of hypertension. {finding("conditions-bp").limitations}
      </Note>
    </Sheet>
  );
}

function Omicron() {
  const hr = lookup("conditions-q-hr");
  const risk = lookup("conditions-q-risk");
  const names = [
    "Learning disability",
    "Down syndrome",
    "Chronic kidney disease stage 3",
    "Chronic kidney disease stage 4",
    "Chronic kidney disease stage 5 only",
    "Chronic kidney disease stage 5 with dialysis",
    "Chronic kidney disease stage 5 with transplant",
    "Blood cancer",
    "Respiratory cancer",
    "Solid organ transplant",
    "Chronic obstructive pulmonary disease",
    "Coronary heart disease",
    "Stroke",
    "Atrial fibrillation",
    "Congestive heart failure",
    "Dementia",
    "Parkinson’s disease",
    "Epilepsy",
    "Cirrhosis",
    "Type 1 diabetes",
    "Type 2 diabetes",
  ];
  return (
    <Sheet
      n={10}
      section="England · Omicron wave"
      title="Pre-existing conditions after a positive test"
      intro="QCOVID4 followed 1,297,922 adults aged 18–100 who tested positive from 11 December 2021 to 31 March 2022. Deaths included any mention of COVID-19 on a certificate or any death within 28 days of a positive test. Follow-up ended by 30 June 2022."
      refs={
        <>
          {citation("conditions-q", "Hippisley-Cox et al. · BMJ · counts", 3)}
          {citation("conditions-q", "Women", 5)}
          {citation("conditions-q", "Men", 6)}
          {citation("conditions-q-supp", "Validation", 3)}
        </>
      }
    >
      <h3>Crude fatality and adjusted hazards in the development cohort</h3>
      <Grid
        dense
        columns={["Recorded diagnosis", "Crude (%)", "Women · HR (95% CI)", "Men · HR (95% CI)"]}
        rows={names.map((condition) => {
          const group = risk.rows.find((r) => r.condition === condition);
          return [
            condition.replace("Chronic kidney disease stage", "Kidney disease · stage"),
            group ? num(group.value) : "—",
            ...["Female", "Male"].map((sex) => estimate(select(hr, { condition, sex }))),
          ];
        })}
      />
      <p className="fp-small">
        Crude percentages combine sexes. Dashes mark suppressed, missing or differently grouped counts.
        Each sex-specific model compares people with and without a diagnosis, adjusting for age, BMI,
        deprivation, ethnicity, vaccination, prior infection and clinical factors.
      </p>
      <h3>How two percentages describe the same 1,114 deaths</h3>
      <p>
        {finding("conditions-q-dementia").summary} Separate validation practices recorded 119 deaths
        among 1,630 positive testers with dementia (7.30%).
      </p>
      <Note title="Do the raw counts reconcile?">
        {finding("conditions-q-gap").summary} Page 14 shows the size of the gap. These associations
        depend on testing, age and frailty. A positive test alone cannot establish cause of death.
      </Note>
    </Sheet>
  );
}

function Certificates() {
  const years = ["2020", "2021", "2022", "2023h1"].map((y) => lookup("certificates-single-" + y));
  const rate = lookup("certificates-rates-2021");
  const early = lookup("certificates-rates-2020");
  return (
    <Sheet
      n={11}
      section="England and Wales · death registration"
      title="When was COVID-19 the underlying cause?"
      intro="The underlying cause initiates the chain of events leading to death. A death certificate can also list COVID-19 as a contributor. Counting every mention answers a broader question."
      refs={
        <>
          {citation("certificates-one-july2023", "ONS · single-year ages, July 2023 edition")}
          {citation("certificates-due-2021", "ONS · registered deaths, Tables 1a and 2a")}
        </>
      }
    >
      <Grid
        dense
        columns={["Registration period", "Any mention", "Underlying cause", "Share of mentions"]}
        rows={years.map((s) => [
          s.period,
          count(s.rows[0].base),
          count(s.rows[0].deaths),
          fmt(s.rows[0], s),
        ])}
      />
      <p className="fp-small">
        The wider definition includes the post-COVID code U09.9. A different underlying cause cannot
        establish that infection was incidental. The 2022 and 2023 counts in this edition are
        provisional.
      </p>
      <h3>Deaths due to COVID-19 per 100,000 residents</h3>
      <Grid
        dense
        columns={["Age", "2020 · both", "2021 · both", "2021 · men", "2021 · women"]}
        rows={rate.rows
          .filter((r) => r.sex === "Both")
          .map((r) => [
            r.age,
            num(select(early, { age: r.age, sex: "Both" }).value),
            num(r.value),
            ...["Male", "Female"].map((sex) => num(select(rate, { age: r.age, sex }).value)),
          ])}
      />
      <p className="fp-small">
        The all-ages rate uses the 2013 European Standard Population. Other rows give age-specific rates.
        ONS withheld rates based on fewer than 10 deaths. Registrations include non-residents.
      </p>
      <Note title="A different denominator">
        Population rates reflect both exposure and severity. Infection fatality also requires counts of
        infections.
      </Note>
    </Sheet>
  );
}

function Histories() {
  const burden = lookup("certificates-burden-2021");
  const named = lookup("certificates-named-2021");
  const previous = lookup("certificates-named-2020");
  return (
    <Sheet
      n={12}
      section="England and Wales · health histories"
      title="What does “none recorded” mean?"
      intro="In 2021, no prior condition appeared on 2,807 of 10,475 certificates below age 65 (26.8%), compared with 6,738 of 56,871 at older ages (11.8%). Overall, 9,545 of 67,346 certificates had none recorded (14.2%)."
      refs={
        <>
          {citation(
            "certificates-pre-2021final",
            "Office for National Statistics · pre-existing conditions, final 2020 and 2021 tables",
          )}
        </>
      }
    >
      <h3>Conditions recorded among deaths due to COVID-19 in 2021</h3>
      <Grid
        columns={["Number recorded", "Total deaths", "All ages", "Under 65", "65+"]}
        rows={burden.rows
          .filter((r) => r.sex === "Both" && r.age === "All ages")
          .map((r) => [
            r.condition,
            count(r.deaths),
            fmt(r, burden),
            ...["0–64", "65+"].map((age) =>
              fmt(select(burden, { age, condition: r.condition, sex: "Both" }), burden),
            ),
          ])}
      />
      <p className="fp-small">
        Each age column uses its own death total. This table excludes neonatal deaths and four
        certificates where the sequence was ambiguous. A certificate can omit prior diagnoses that did
        not contribute to death.
      </p>
      <h3>Selected pre-existing categories among deaths due to COVID-19</h3>
      <Grid
        dense
        columns={["Recorded category", "2020 deaths", "2020 share", "2021 deaths", "2021 share"]}
        rows={named.rows
          .filter((r) => r.sex === "Both" && r.age === "All ages")
          .slice(0, 10)
          .map((r) => {
            const old = select(previous, { sex: "Both", age: "All ages", condition: r.condition });
            return [r.condition, count(old.deaths), fmt(old, previous), count(r.deaths), fmt(r, named)];
          })}
      />
      <p className="fp-small">
        These are the ten most frequent categories in 2021. ONS counts qualifying Part I conditions
        preceding COVID-19 and Part II contributors. This table uses 73,766 deaths in 2020 and 67,350 in
        2021. One certificate can contribute to several rows.
      </p>
      <Note title="The diabetes count fell while its share rose">
        The total number of deaths due to COVID-19 fell faster than the number listing diabetes. To
        measure risk among people with diabetes, we would need the number of people with diabetes who
        became infected.
      </Note>
    </Sheet>
  );
}

function Audit() {
  const checks = [
    [
      "age-dates",
      "Paediatric variant dates",
      "We use full-period totals only. The study’s published counts reconcile across age groups. Its analysis code would be needed to confirm the dates used.",
    ],
    [
      "conditions-q-gap",
      "Missing kidney disease categories",
      "The model includes stages 3 and 4, while the raw counts skip both. We cannot apportion the missing totals by stage or infer that the researchers excluded patients.",
    ],
    [
      "denmark-intervals",
      "Two Danish uncertainty intervals",
      "We retain both estimates and flag the disputed intervals. The separate three-region calculation gives 478 deaths / 7,782 estimated infections, or 6.1%. It cannot settle the national interval.",
    ],
    [
      "certificates-release",
      "Different registration totals",
      "The age series was provisional. The condition series excludes neonates and, in later periods, ambiguous sequences. These differences may account for part of the gap. We keep each release’s own denominator.",
    ],
  ];
  return (
    <Sheet
      n={14}
      section="Evidence audit"
      title="Four checks that need clarification"
      intro="Published values can disagree even when the underlying analysis is sound. These checks identify where replication stops and what we can still report."
      refs={
        <>
          The links above open the original tables, reports and workbooks. A discrepancy alone cannot
          establish fraud or intent.
        </>
      }
    >
      {checks.map(([id, title, action], i) => {
        const f = finding(id);
        return (
          <div key={id} className="fp-check">
            <h3>
              <span>0{i + 1}</span> {title}
            </h3>
            <p>
              {id === "age-dates"
                ? "The methods section gives an impossible Alpha period from December 2020 to May 2020. It places Delta in June 2020. Table 3 gives May and June 2021 for the transition."
                : f.evidence}
            </p>
            <p>{action}</p>
            <div>
              {f.refs.map((r, j) => (
                <a key={j} href={refUrl(r)}>
                  {source(r.id).issuer.split(" · ")[0].replace("Office for National Statistics", "ONS")}
                  {r.id.includes("sup") ? " supplement" : ""}
                  {r.page ? " · p. " + r.page : " · " + source(r.id).date}
                </a>
              ))}
            </div>
          </div>
        );
      })}
    </Sheet>
  );
}

function Hospital() {
  const s = lookup("hospital-presence"),
    a = lookup("hospital-named"),
    b = lookup("hospital-known");
  return (
    <Sheet
      n={13}
      section="NHS England · through 29 March 2023"
      title="Which conditions did hospitals record?"
      intro={finding("hospital-age").summary}
      refs={citation("hospital-nhs", "NHS England · final hospital supplement · Tabs 3, 3a, 4 and 4a")}
    >
      <p>
        These are deaths in English hospitals among patients who tested positive. Deaths outside hospital
        are excluded. COVID-19 may have been incidental. These shares have a different denominator from
        the certificate figures on the previous pages.
      </p>
      <h3>Any recorded pre-existing condition</h3>
      <Grid
        dense
        columns={["Age", "At least one", "None", "Total", "Share with none"]}
        rows={s.rows
          .filter((r) => r.condition === "None recorded")
          .map((r) => [
            r.age,
            count(select(s, { age: r.age, condition: "At least one condition" }).deaths),
            count(r.deaths),
            count(r.base),
            fmt(r, s),
          ])}
      />
      <p className="fp-small">
        There were no unknown responses to the overall question. The three deaths with no recorded age
        are included in the total. The data cannot establish the health history of all people who were
        infected.
      </p>
      <h3>Selected fields for all ages combined</h3>
      <Grid
        dense
        columns={["Recorded group", "Deaths", "Eligible total", "Share", "Known only¹"]}
        rows={a.rows.map((r) => [
          r.condition,
          count(r.deaths),
          count(r.base),
          fmt(r, a),
          fmt(select(b, { condition: r.condition }), b),
        ])}
      />
      <p className="fp-small">
        ¹ The final percentage uses only known responses for each field. Eligibility begins on each
        field’s introduction date. Multiple conditions can be recorded for one death.
      </p>
      <Note title="What changes when incomplete histories are excluded?">
        {finding("hospital-missing").evidence} The actual prevalence among patients with missing
        information is unknown.
      </Note>
    </Sheet>
  );
}
function Sources() {
  const items = [...new Set(sources.map((s) => s.issuer))];
  return (
    <Sheet
      n={15}
      section="Methods and sources"
      title="Source register"
      intro={
        <>
          {count(sources.length)} source files support {count(series.length)} series and{" "}
          {count(findings.length)} review findings. Multiple analyses use the same participants. File and
          series counts do not measure independent replication.
        </>
      }
      refs={<>COVID Lens · historical mortality review · 28 December 2026 edition</>}
    >
      <div className="fp-register">
        {items.map((issuer) => (
          <div key={issuer}>
            <b>{issuer}</b>
            <div>
              {sources
                .filter((s) => s.issuer === issuer)
                .map((s) => (
                  <a href={s.url} key={s.id}>
                    {s.id === "certificates-due-2021"
                      ? "Rates · "
                      : s.id === "certificates-pre-2021final"
                        ? "Conditions · "
                        : s.id === "certificates-one-july2023"
                          ? "Age · "
                          : ""}
                    {s.date} · {s.file.split(".").pop()?.toUpperCase()}
                    {s.file.includes("sup") ? " supplement" : ""}
                  </a>
                ))}
            </div>
          </div>
        ))}
      </div>
      <h3>How to reproduce a result</h3>
      <p>
        Use the linked sources on each page to locate the table, figure or worksheet. In the dashboard
        export, match the series, age, sex, diagnosis and period. The export includes original locations,
        study definitions, full values, bounds and file checksums. Printed values are rounded.
      </p>
      <h3>Limits of the evidence</h3>
      <p>
        These are selected public studies and registration tables. No data set here identifies every
        diagnosis combination at each age, across all immunity histories and variants. A blank can mean
        an unpublished estimate, suppression or a missing denominator. No comparison fills gaps by
        multiplying hazard ratios by infection fatality estimates.
      </p>
      <p className="fp-small">
        Office for National Statistics data © Crown copyright, licensed under the{" "}
        <a href="https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/">
          Open Government Licence v3.0
        </a>
        . See the linked studies for access and reuse terms.
      </p>
    </Sheet>
  );
}

export default function FatalityPrint() {
  return (
    <div className="vx-print ft-print">
      <Cover />
      <Age />
      <England />
      <Children />
      <Germany />
      <Spain />
      <Denmark />
      <Matrix />
      <Open />
      <Omicron />
      <Certificates />
      <Histories />
      <Hospital />
      <Audit />
      <Sources />
    </div>
  );
}
