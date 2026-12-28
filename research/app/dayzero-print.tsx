import type { ReactNode } from "react";
import {
  trials,
  daily,
  weekly,
  sensitivity,
  preRollout,
  sections,
  sources,
  source,
  num,
  count,
  trialRate,
  popRate,
  type Cohort,
  type TrialRow,
  type Population,
  type PopRow,
  type Section,
} from "./dayzero";

const products = ["Pfizer", "Moderna", "AstraZeneca"];
const all = "All three";
const pooled = [...products, all];
const trialIds = trials.flatMap((t) => t.refs.map((r) => r.id));
const exact = "cz-day";
const week = "cz-week";
const part = (id: string) => sections.find((s) => s.id === id)!;
function citations(...ids: string[]) {
  const seen = new Set<string>();
  return ids
    .flatMap((id) => (sections.some((s) => s.id === id) ? part(id).refs.map((r) => r.id) : [id]))
    .map((id) => {
      const s = source(id);
      if (seen.has(id)) return null;
      seen.add(id);
      const title =
        id === "cz-day"
          ? "ÚZIS · daily records"
          : id === "cz-week"
            ? "NZIP · weekly records"
            : id.startsWith("az-")
              ? id.replace("az-", "AstraZeneca ")
              : id.startsWith("rev-ma")
                ? "Massachusetts · " + s.date
                : id.startsWith("trial-")
                  ? id.slice(6).replaceAll("-", " ")
                  : id.startsWith("de-PD")
                    ? "Destatis · " + id.split("_")[1]
                    : id.startsWith("de-rki")
                      ? "RKI · " + id.slice(7)
                      : id === "de-destatis-2026"
                        ? "Destatis · 2026 tables"
                        : id === "de-munich"
                          ? "Gleich et al. · 2026"
                          : s.issuer.split(" · ")[0] + " · " + s.date;
      return (
        <a key={id} href={s.url}>
          {title}
        </a>
      );
    });
}
const show = (v: number | null) => (v == null ? "—" : num(v, 3));
function estimate(rate: { value: number | null; low: number | null; high: number | null }) {
  const { value, low, high } = rate;
  if (low == null && high == null) return show(value);
  return (
    (value == null ? "∞" : show(value)) +
    " (" +
    show(low) +
    "–" +
    (high == null ? "∞" : show(high)) +
    ")"
  );
}
function selectTrial(c: Cohort, fields: Partial<TrialRow> = {}) {
  const q = {
    age: "All",
    sex: "All",
    prior: "All",
    window: "Blinded",
    health: "None recorded",
    group: "Main",
    ...fields,
  };
  const r = c.rows.find((row) => Object.entries(q).every(([k, v]) => row[k as keyof TrialRow] === v));
  if (!r) throw new Error("Missing " + c.id + " " + JSON.stringify(q));
  return r;
}
function pop(p: Population, product = all, fields: Partial<PopRow> = {}) {
  const q = { product, age: "All", sex: "All", period: "All", window: "0+", dose: "First", ...fields };
  const r = p.rows.find((row) => Object.entries(q).every(([k, v]) => row[k as keyof PopRow] === v));
  if (!r) throw new Error("Missing population " + JSON.stringify(q));
  return r;
}
function pair(v: number, c: number) {
  return count(v) + " / " + count(c);
}
function deaths(r: TrialRow | PopRow) {
  return pair(r.vDeaths, r.cDeaths);
}
function rateRows(p: Population, windows: string[]) {
  return windows.map((window) => {
    const r = pop(p, all, { window });
    return [
      window,
      count(r.vDeaths),
      count(r.vTime),
      count(r.cDeaths),
      count(r.cTime),
      estimate(popRate(r)),
    ];
  });
}
function matrix(data: Section) {
  return (
    <Grid
      dense
      columns={data.columns}
      rows={data.rows.map((rr) =>
        rr.map((v) => (v == null ? "—" : typeof v === "number" ? v.toLocaleString("en-US") : v)),
      )}
    />
  );
}
function profile(data: Population) {
  return (
    <Grid
      dense
      columns={["Age in 2021", "Deaths V / U", "RR (95% CI)", "Female RR", "Male RR"]}
      rows={data.rows
        .filter(
          (r) =>
            r.product === all &&
            r.window === "0+" &&
            r.dose === "First" &&
            r.period === "All" &&
            r.sex === "All",
        )
        .map((r) => [
          r.age,
          deaths(r),
          estimate(popRate(r)),
          ...["Female", "Male"].map((sex) => show(popRate(pop(data, all, { age: r.age, sex })).value)),
        ])}
    />
  );
}
function periods(data: Population) {
  return (
    <Grid
      dense
      columns={["Half-year", "Pfizer", "Moderna", "AstraZeneca"]}
      rows={data.rows
        .filter(
          (r) =>
            r.product === all &&
            r.window === "0+" &&
            r.dose === "First" &&
            r.age === "All" &&
            r.period !== "All" &&
            r.sex === "All",
        )
        .map((r) => [
          r.period,
          ...products.map((product) => estimate(popRate(pop(data, product, { period: r.period })))),
        ])}
    />
  );
}
function byProduct(data: Population, span: string) {
  return (
    <Grid
      dense
      columns={["First product", "V deaths", "V " + span, "U deaths", "U " + span, "RR (95% CI)"]}
      rows={pooled.map((p) => {
        const r = pop(data, p);
        return [
          p,
          count(r.vDeaths),
          count(r.vTime),
          count(r.cDeaths),
          count(r.cTime),
          estimate(popRate(r)),
        ];
      })}
    />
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
        <span>Day-zero review</span>
        <strong>{section}</strong>
      </div>
      {n === 1 ? <h1>{title}</h1> : <h2>{title}</h2>}
      <p className="fp-intro">{intro}</p>
      {children}
      <div className="fp-foot">
        <div>{refs}</div>
        <b>{String(n).padStart(2, "0")} / 14</b>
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

function trialData(c: Cohort, group: string, filters: Partial<TrialRow> = {}) {
  const row = selectTrial(c, filters);
  return [
    group,
    pair(row.vDeaths, row.vN),
    pair(row.cDeaths, row.cN),
    count(row.vDays),
    count(row.cDays),
    estimate(trialRate(row)),
  ];
}
const trialCols = ["Group", "V deaths / N", "P deaths / N", "V days", "P days", "RR (95% CI)"];
function rate(deaths: number, time: number) {
  return num((deaths * 365.25 * 100000) / time, 4);
}
export default function DayzeroPrint() {
  const [pf, mo] = trials;
  const rki = part("de-rki"),
    final = part("de-final"),
    provisional = part("de-provisional"),
    causes = part("de-causes"),
    munich = part("de-munich"),
    canada = part("rev-canada"),
    ma = part("rev-massachusetts"),
    mn = part("rev-minnesota"),
    nz = part("rev-new-zealand");
  const day = pop(daily),
    first = pop(daily, all, { window: "0" }),
    wk = pop(weekly);
  const low = trials.map((c) => selectTrial(c));
  const windows = ["0", "1–6", "7–13", "0–13", "14–27", "28+", "Blinded"];
  return (
    <div className="vx-print ft-print dz-print">
      <Sheet
        n={1}
        section="Research brief · 28 Dec 2026"
        title="All-cause mortality from vaccination day"
        intro="We counted deaths and follow-up time in two placebo-controlled trials and two Czech releases. The closest comparison for people without recorded conditions comes from the trials."
        refs={citations("trial-pfizer-s6", "trial-moderna-adsl", exact, week)}
      >
        <div className="fp-leads">
          {trials.map((c, i) => (
            <div key={c.id}>
              <b>
                {low[i].vDeaths} vs {low[i].cDeaths}
              </b>
              <span>
                <strong>{c.product} trial.</strong> Deaths among {count(low[i].vN)} people assigned
                vaccine and {count(low[i].cN)} assigned placebo after screening. Blinded rate ratio (95%
                CI) {estimate(trialRate(low[i]))}.
              </span>
            </div>
          ))}
          <div>
            <b>{first.vDeaths} deaths</b>
            <span>
              <strong>Injection day.</strong> Czech records include {count(first.vDeaths)} deaths on the
              first-dose date for the three products and {count(daily.stats.threeEarlyDeaths)} across
              days 0–13. The dates alone cannot establish cause.
            </span>
          </div>
        </div>
        <h3>Which evidence answers which question?</h3>
        <dl className="fp-key">
          <dt>02–04 · Trial data</dt>
          <dd>
            Compare assignment, age, sex, baseline tests and different definitions of health. The
            intervals are wide enough to allow meaningful benefit or harm.
          </dd>
          <dt>05–07 · Population</dt>
          <dd>
            Count time by product from the first dose for Pfizer, Moderna and AstraZeneca. The daily
            release lacks medical history.
          </dd>
          <dt>08–09 · Prior infection</dt>
          <dd>
            Restrict a second release to people with a previous positive test and a zero comorbidity
            score. Check the effect of changing cohort entry.
          </dd>
          <dt>10–13 · Death coding</dt>
          <dd>
            Compare historical releases and linked clinical reviews. Changing a recorded cause alone
            leaves the all-cause count unchanged.
          </dd>
          <dt>14 · Reproduction</dt>
          <dd>Trace each calculation to source fields, methods and preserved inputs.</dd>
        </dl>
        <Note title="What remains unresolved">
          No reviewed source jointly identifies the exact injection day, complete medical and infection
          histories and comparable controls for all three products. These are historical group estimates.
          They cannot establish current personal risk or determine whether antibody-dependent enhancement
          occurred.
        </Note>
      </Sheet>

      <Sheet
        n={2}
        section="Randomized trials"
        title="Who entered the comparison?"
        intro="Both arms start on the first injection date. The vaccine group retains the day of vaccination. The placebo group starts on the day of its placebo injection."
        refs={citations(...trialIds)}
      >
        <h3>Blinded follow-up · all causes of death</h3>
        <Grid
          columns={trialCols}
          rows={trials.flatMap((c) => [
            trialData(c, c.product + " · all", { health: "All" }),
            trialData(c, c.product + " · screened"),
          ])}
        />
        <p className="fp-small">
          V = assigned vaccine. P = assigned placebo. N counts participants under observation. Each day
          through the earlier of death or the end of blinded follow-up is included. Each screened row is
          a subset of its all-recipient row.
        </p>
        {trials.map((c) => (
          <div key={c.id} className="dz-trial">
            <h3>
              {c.product} · {c.trial} · {c.period}
            </h3>
            <p>{c.summary}</p>
            <p>
              <strong>Screen.</strong> {c.healthDefinition}
            </p>
            <p>
              <strong>Infection history.</strong> {c.priorDefinition}
            </p>
          </div>
        ))}
        <h3>Calculating the rate ratio</h3>
        <p>
          Divide vaccine deaths by vaccine person-days, then divide that rate by placebo deaths per
          placebo person-day. A ratio of 1 means equal observed rates. We use 95% exact intervals
          conditional on the total number of deaths and observed time in each arm.
        </p>
        <Note title="Why the result remains uncertain">
          Only {low.reduce((n, r) => n + r.vDeaths + r.cDeaths, 0)} deaths occurred across both screened
          trial populations. Combining their rates would obscure different eligibility criteria. No
          comparable participant-level AstraZeneca trial calculation is available in this review.
        </Note>
      </Sheet>

      <Sheet
        n={3}
        section="Trial subgroups"
        title="Age, sex and baseline infection status"
        intro="Each table uses the lower-risk screen on page 2. Compare deaths within the same row. Age, sex, test results and calendar years are different breakdowns of the same participants."
        refs={citations("trial-pfizer-s6", "trial-moderna-adsl", "trial-moderna-dm")}
      >
        <h3>Deaths and participants by age · vaccine versus placebo</h3>
        <Grid
          dense
          columns={["Trial", "Age", "V deaths / N", "P deaths / N", "Female V / P", "Male V / P"]}
          rows={trials.flatMap((c) =>
            c.rows
              .filter(
                (r) =>
                  r.group === "Main" &&
                  r.health === "None recorded" &&
                  r.window === "Blinded" &&
                  r.sex === "All" &&
                  r.prior === "All" &&
                  r.age !== "All",
              )
              .map((r) => [
                c.product,
                r.age,
                pair(r.vDeaths, r.vN),
                pair(r.cDeaths, r.cN),
                ...["Female", "Male"].map((sex) => deaths(selectTrial(c, { age: r.age, sex }))),
              ]),
          )}
        />
        <p className="fp-small">
          The last two columns give deaths only. In each pair, the first count is assigned vaccine and
          the second is assigned placebo. The dashboard includes person-days for reported subgroups.
        </p>
        <h3>Baseline tests and calendar periods</h3>
        <Grid
          dense
          columns={trialCols}
          rows={trials.flatMap((c) => [
            trialData(c, c.product + " · negative", { prior: "Baseline negative" }),
            trialData(c, c.product + " · positive", { prior: "Baseline positive" }),
            trialData(c, c.product + " · 2020", { window: "2020" }),
            trialData(c, c.product + " · 2021", { window: "2021" }),
          ])}
        />
        <p className="fp-small">
          Unknown tests remain in the overall totals. Calendar rows use observed time in each year. Some
          participants span both years and the 2021 comparison ends in March.
        </p>
        <Note title="Zero deaths in both baseline-positive groups">
          No rate ratio can be estimated when neither arm records a death. Small group sizes and brief
          follow-up leave the underlying risk uncertain. We omit trial cells with fewer than 100 people
          at risk in either arm.
        </Note>
      </Sheet>

      <Sheet
        n={4}
        section="Trial sensitivity"
        title="The early days and the analysis rules"
        intro="The first two weeks remain visible. Follow-up starts on day zero. Other tables can disagree because of eligibility, censoring or the distinction between an event’s onset and the date of death."
        refs={citations(...trialIds)}
      >
        <h3>Screened recipients · deaths in each arm</h3>
        <Grid
          dense
          columns={["Days", "Pfizer V / P", "V / P person-days", "Moderna V / P", "V / P person-days"]}
          rows={windows.map((window) => [
            window,
            ...trials.flatMap((c) => {
              const r = selectTrial(c, { window });
              return [deaths(r), pair(r.vDays, r.cDays)];
            }),
          ])}
        />
        <p className="fp-small">
          Days 0–13 include the first three rows. Blinded covers all windows once. Days refer to time
          after the first injection, including the day of any subsequent trial dose.
        </p>
        <h3>Sensitivity to cohort definitions</h3>
        <Grid
          dense
          columns={["Trial", "Rule", "Health screen", "V deaths / N", "P deaths / N", "RR (95% CI)"]}
          rows={trials.flatMap((c) =>
            [
              "Main",
              "As received",
              "Trial flags only",
              c === pf ? "SAF1FL" : "Censor outside doses",
            ].map((group) => {
              const primary = group === "SAF1FL" || group === "Censor outside doses";
              const r = selectTrial(c, { group, health: primary ? "All" : "None recorded" });
              return [
                c.product,
                group,
                primary ? "All" : "Screened",
                pair(r.vDeaths, r.vN),
                pair(r.cDeaths, r.cN),
                estimate(trialRate(r)),
              ];
            }),
          )}
        />
        <p className="fp-small">
          Main follows random assignment among recipients. “As received” uses Pfizer’s first injection
          and Moderna’s Part A treatment flag. “Trial flags only” omits our separate obesity screen.
        </p>
        <h3>Reconciling the published populations</h3>
        <p>
          <strong>Pfizer.</strong> {pf.limitations}
        </p>
        <p>
          <strong>Moderna.</strong> {mo.limitations}
        </p>
      </Sheet>

      <Sheet
        n={5}
        section="Comparators"
        title="What can the wider records add?"
        intro="AstraZeneca’s registry results supply aggregate trial counts. The Czech releases instead allow follow-up to move with each person’s vaccination date. These comparisons have different controls."
        refs={citations(...sections.filter((x) => x.id.startsWith("az-")).map((s) => s.id), exact, week)}
      >
        <Astra />
        <h3>Czechia · accounting for every eligible death</h3>
        <Grid
          columns={["Exposure at death", "Exact dates", "Weekly · screened"]}
          rows={[
            [
              "Unvaccinated to date",
              count(daily.stats.unvaccinatedDeaths),
              count(weekly.stats.unvaccinatedDeaths),
            ],
            ["Three first products", count(daily.stats.threeDeaths), count(weekly.stats.threeDeaths)],
            [
              "Other or unknown first product",
              count(daily.stats.otherDeaths),
              count(weekly.stats.otherDeaths),
            ],
            ["All eligible deaths", count(daily.stats.deaths), count(weekly.stats.deaths)],
          ]}
        />
        <p>
          These counts precede the restriction to comparable time. Anyone still unvaccinated contributes
          unvaccinated time until dose one, death or the end of observation. After dose one, the main
          analysis tracks the first product through later doses. Death day or week counts toward observed
          time.
        </p>
        <h3>Why the denominators change</h3>
        <p>
          For each comparison we require vaccinated and unvaccinated time in the same stratum. Exact-date
          strata match the day, sex and birth year. Weekly strata match the week, sex, five-year birth
          band and 13-week block of first infection. Unvaccinated time can contribute to several
          comparisons. Never add those control counts.
        </p>
        <Note title="Time without a comparison group">
          For the pooled three-product estimates the restriction removes {count(day.vExcludedTime)}{" "}
          vaccinated person-days and {count(day.vExcludedDeaths)} vaccinated deaths from the exact
          records, and {count(wk.vExcludedTime)} person-weeks and {count(wk.vExcludedDeaths)} deaths from
          the weekly analysis. The unvaccinated pool shrinks to {count(day.cDeaths)} and{" "}
          {count(wk.cDeaths)} comparable deaths respectively.
        </Note>
      </Sheet>

      <Sheet
        n={6}
        section="Czechia · daily"
        title="The first fourteen days stay in view"
        intro={
          "The daily release lacks health histories. We included " +
          count(daily.stats.cohort) +
          " eligible records, following people born by 2016 from 27 December 2020 through 31 December 2022."
        }
        refs={citations(exact)}
      >
        <h3>From day 0 through follow-up · first product</h3>
        {byProduct(daily, "days")}
        <p className="fp-small">
          V = vaccinated. U = still unvaccinated. Days are person-days in shared strata. RR compares
          all-cause death rates after stratification. The populations eligible for comparison vary across
          rows.
        </p>
        <h3>Days since first dose · all three products</h3>
        <Grid
          dense
          columns={["Days", "V deaths", "V days", "U deaths", "U days", "RR (95% CI)"]}
          rows={rateRows(daily, ["0", "1–6", "7–13", "0–13", "14–27", "28–89", "90–179", "180+"])}
        />
        <p className="fp-small">
          Days 0–13 sum the first three vaccinated death counts. The control population changes with the
          window. Calendar dates do not resolve the order of two events on the same day.
        </p>
        <h3>Restarting the clock at each dose · all three products</h3>
        <Grid
          dense
          columns={["Latest dose", "Day 0 deaths V / U", "Days 0–13 deaths V / U", "0–13 RR (95% CI)"]}
          rows={["Dose 1", "Dose 2", "Dose 3", "Dose 4"].map((dose) => {
            const r = pop(daily, all, { dose, window: "0–13" });
            return [
              dose,
              deaths(pop(daily, all, { dose, window: "0" })),
              deaths(r),
              estimate(popRate(r)),
            ];
          })}
        />
        <p className="fp-small">
          Follow each numbered dose until the next dose or exit. These rows overlap the first-product
          analysis and use unvaccinated people as controls. They cannot isolate the effect of one
          additional dose.
        </p>
        <Note title="The same-day difference is a warning">
          The first-dose day has a rate ratio of {show(popRate(first).value)}. People near death may
          postpone vaccination, and recipients generally need to survive long enough that day to receive
          it. Reading the entire gap as protection would be misleading.
        </Note>
      </Sheet>

      <Sheet
        n={7}
        section="Czechia · daily"
        title="Age, sex and calendar period"
        intro="The daily data contain neither pre-existing conditions nor prior infection. Comparing people on the same date and within the same birth year and sex cannot remove those differences."
        refs={citations(exact)}
      >
        <h3>From first dose · all three products, all periods</h3>
        {profile(daily)}
        <p className="fp-small">
          Age is the age reached in 2021. V / U gives vaccinated and still-unvaccinated deaths. Female
          and male columns give separate rate ratios. The age bands display summaries of the finer
          birth-year comparisons.
        </p>
        <h3>First product · rate ratios by calendar half-year (95% CI)</h3>
        {periods(daily)}
        <p className="fp-small">
          The first half of 2021 includes the last five days of 2020. A calendar row includes people
          whose first dose was earlier and who were still under observation. Product rows share control
          time.
        </p>
        <h3>Crude rates and calendar stratification</h3>
        <Grid
          dense
          columns={[
            "First product",
            "V per 100,000 years",
            "U per 100,000 years",
            "Crude RR",
            "Stratified RR",
          ]}
          rows={pooled.map((p) => {
            const r = pop(daily, p);
            return [
              p,
              rate(r.vDeaths, r.vTime),
              rate(r.cDeaths, r.cTime),
              show((r.vDeaths * r.cTime) / (r.vTime * r.cDeaths)),
              show(popRate(r).value),
            ];
          })}
        />
        <p className="fp-small">
          Crude rates are deaths per 100,000 person-years, converting person-days with 365.25 days per
          year. Both calculations use the same overlapping strata. Crude rates ignore the distribution of
          person-time across them.
        </p>
        <Note title="Who is left in the comparator?">
          As uptake changes, the still-unvaccinated group can differ in frailty, recent illness,
          eligibility, exposure or access to care. Changes across half-years can also reflect infection
          waves and time since vaccination.
        </Note>
      </Sheet>

      <Sheet
        n={8}
        section="Czechia · weekly"
        title="Prior infection and a zero risk score"
        intro={
          "We identified " +
          count(weekly.stats.cohort) +
          " eligible first-infection records with a zero DCCI comorbidity score. Dates are available by week. The week containing vaccination is exposed in full."
        }
        refs={citations(week)}
      >
        <h3>Entry before first vaccination</h3>
        <p>
          For birth cohorts 1920–2014, require a first positive test and a zero score. Start at the later
          of two dates, four weeks after the test week or the first Monday in the calendar year following
          the test’s ISO year. This waits for the potential diagnosis window to close. Participants must
          survive to entry and be unvaccinated before that week. Follow-up ends on death or 31 December
          2023.
        </p>
        <p>
          Of {count(weekly.stats.rows)} input rows, {count(weekly.stats.infectionOne)} marked a first
          infection. All {count(weekly.stats.noRecord)} rows with no infection record carried zero DCCI.
          That pattern is consistent with a placeholder, so those rows cannot establish health status. A
          measured zero also misses conditions outside the score.
        </p>
        <h3>All follow-up from the first dose week</h3>
        {byProduct(weekly, "weeks")}
        <h3>Weeks since first dose · all three products</h3>
        <Grid
          dense
          columns={["Week", "V deaths", "V weeks", "U deaths", "U weeks", "RR (95% CI)"]}
          rows={rateRows(weekly, ["0", "1", "0–1", "2–3", "4–12", "13–25", "26+"])}
        />
        <p className="fp-small">
          The first two calendar weeks can include pre-injection days and omit part of the 14 days after
          injection. Counts use person-weeks. The 0–1 row overlaps the first two rows. Ratios without
          intervals use sparse data.
        </p>
        <Note title="How much does waiting change the result?">
          Allowing entry four week indices after the test, even within the same year, increases the
          cohort to {count(sensitivity.stats.cohort)}. The pooled rate ratio shifts from{" "}
          {estimate(popRate(wk))} to {estimate(popRate(pop(sensitivity)))}. Same-year diagnosis
          information may reflect events after vaccination.
        </Note>
      </Sheet>

      <Sheet
        n={9}
        section="Czechia · weekly"
        title="Does the association hold across groups?"
        intro="This analysis concerns people with a previous positive test who met the DCCI screen before vaccination. Their measured death rates depend on calendar period and who remains eligible."
        refs={citations(week)}
      >
        <h3>From first dose week · all three products</h3>
        {profile(weekly)}
        <p className="fp-small">
          Ages are inferred from five-year birth bands and refer to 2021. Female and male results use the
          same score and prior-infection screen. Pair counts give vaccinated and unvaccinated deaths in
          overlapping strata.
        </p>
        <h3>First product · rate ratios by calendar half-year (95% CI)</h3>
        {periods(weekly)}
        <p className="fp-small">
          Each week belongs to the half-year containing its Monday. Some periods contain very few deaths.
          Each product is compared with people still unvaccinated in shared strata. Brand groups can
          differ in age, medical history and rollout timing.
        </p>
        <h3>Sensitivity to same-year inclusion · all periods</h3>
        <Grid
          dense
          columns={[
            "First product",
            "Later entry RR (95% CI)",
            "Earlier entry RR (95% CI)",
            "Earlier V / U deaths",
          ]}
          rows={products.map((p) => [
            p,
            estimate(popRate(pop(weekly, p))),
            estimate(popRate(pop(sensitivity, p))),
            deaths(pop(sensitivity, p)),
          ])}
        />
        <Note title="An exploratory signal in the oldest group">
          For ages 77–101, the pooled crude ratio was 1.05. The stratified ratio was{" "}
          {estimate(popRate(pop(weekly, all, { age: "77–101" })))}. The follow-up audit found 206
          conflicting death dates before entry. Excluding those records gives 1.38. Also requiring a
          known test type gives 1.16 (0.95–1.42). See the ages 77–101 report.
        </Note>
      </Sheet>

      <Sheet
        n={10}
        section="Germany · revisions"
        title="What changed years after reporting?"
        intro="A retrospective decline can represent many changes. We compared the same surveillance weeks across successive files, then separately checked final death certificates by year of death."
        refs={citations("de-rki", "de-final")}
      >
        <h3>Robert Koch Institute · deaths by week of transmission</h3>
        <p>{rki.summary}</p>
        {matrix(rki)}
        <p className="fp-small">
          {rki.method} {rki.limitations}
        </p>
        <h3>Destatis · underlying COVID-19 on death certificates</h3>
        <p>{final.summary}</p>
        {matrix(final)}
        <p className="fp-small">{final.method}</p>
        <Note title="What republication can establish">
          {final.limitations} The laboratory-confirmed and clinically identified counts on this page
          refer only to underlying causes.
        </Note>
      </Sheet>

      <Sheet
        n={11}
        section="Germany · certification"
        title="Provisional reports and final causes"
        intro="The first national certificate release was incomplete. A certificate can also list COVID-19 as a secondary condition when another disease is selected as the underlying cause."
        refs={citations("de-provisional", "de-causes")}
      >
        <h3>2020 deaths · provisional July versus final December 2021</h3>
        <p>{provisional.summary}</p>
        {matrix(provisional)}
        <p className="fp-small">
          Coverage is the percentage of all deaths processed. Three states initially lacked secondary
          reporting. Late submissions and coding changes cannot be separated. January and February lack
          numeric counts. The year uses published totals.
        </p>
        <h3>Final annual totals · deaths in 2020–25</h3>
        <p>
          Secondary entries refer to a different underlying cause. They do not measure subsequent
          corrections.
        </p>
        {matrix(causes)}
        <p className="fp-small">{causes.method}</p>
        <Note title="Counting all causes">
          Cause recoding alone leaves all-cause deaths unchanged. U12.9 lacks a vaccination denominator.
          Disclosure controls can change small monthly counts, so the annual totals take precedence.
        </Note>
      </Sheet>

      <Sheet
        n={12}
        section="Clinical review"
        title="Did the assessment change for a person?"
        intro="The strongest evidence on classification comes from records reviewed against clinical information. The two examples below use different selection rules and definitions."
        refs={citations("de-munich", "rev-minnesota")}
      >
        <h3>Munich · deaths from 17 March 2020 through 31 May 2023</h3>
        <p>{munich.summary}</p>
        {matrix(munich)}
        <p className="fp-small">
          Autopsies covered only 5.2% of these certificates. Six fewer causal assessments is a net
          difference. The 2026 publication date does not establish when any certificate changed.
        </p>
        <h3>Minnesota · {mn.period}</h3>
        <p>{mn.summary}</p>
        {matrix(mn)}
        <p className="fp-small">
          Candidates met either definition. Mentions include contributory causes. State review used
          laboratory results and certificates plus clinical or autopsy evidence when needed. These
          differences do not prove later amendments. Age, sex and condition rows overlap. Vaccine status
          is unavailable.
        </p>
        <Note title="Opposing changes can cancel">
          The net difference in Minnesota is just 70, yet the definitions disagreed on 896 deaths. The
          direction also differs by age. National net revisions alone cannot reveal this pattern.
        </Note>
      </Sheet>

      <Sheet
        n={13}
        section="International revisions"
        title="Three reasons counts can differ"
        intro="Compare the original and revised totals for the same dates, then identify what each release counts."
        refs={citations("rev-ca-2022", "rev-ca-2023", "rev-ca-2026", "rev-ma-11", "rev-ma-14", "rev-nz")}
      >
        <h3>Canada · updated coverage and underlying causes</h3>
        <p>{canada.summary}</p>
        {matrix(canada)}
        <p className="fp-small">
          The two 2020 rows overlap. The earlier 2021 figure already reflected a revision. The first 2023
          all-cause and COVID-19 totals came from different release dates. Earlier 2020–22 counts lacked
          Yukon deaths. Removing Yukon residents from the later series still leaves a 2020 decline and
          2021–22 increases. Nova Scotia had missing records in 2023.
        </p>
        <h3>Massachusetts · revised surveillance definition in March 2022</h3>
        <p>{ma.summary}</p>
        {matrix(ma)}
        <p className="fp-small">
          The common dates run from 10 March 2020 to 10 March 2022. The report totals instead use
          publication date. These comparisons overlap and can include routine reporting updates. No
          deletion from the all-cause total follows from this recoding.
        </p>
        <h3>New Zealand · test window versus medical attribution</h3>
        <p>{nz.summary}</p>
        {matrix(nz)}
        <p className="fp-small">
          March 2023 snapshot. Unrelated deaths beyond 28 days were removed from the announced total.
          Zero in that cell reflects this rule. This snapshot cannot identify subsequent certificate
          changes.
        </p>
      </Sheet>

      <Sheet
        n={14}
        section="Reproduction"
        title="How to verify the calculations"
        intro="The dashboard contains the aggregate rows, source register and access details. The following steps reproduce the comparisons without publishing individual records."
        refs={citations(exact, week, "trial-pfizer-s6", "trial-moderna-adsl")}
      >
        <h3>Trial dates and ascertainment</h3>
        <p>
          <strong>Pfizer.</strong> {pf.method}
        </p>
        <p>
          <strong>Moderna.</strong> {mo.method}
        </p>
        <h3>Czech data and source checks</h3>
        <p>
          <a href={source(exact).url}>Palacký University copy of ÚZIS daily data</a> ·{" "}
          {count(daily.stats.rows)} rows. Use DatumUmrti for death. Restrict to valid sex, age and
          follow-up with consistent first-dose presence. Later vaccinations enter only when reached. The
          death date gives no cause or time of day.
        </p>
        <p>
          <a href={source(week).url}>Czech Ministry of Health weekly release</a> · The official transfer
          stopped early. The <a href={source(week).download}>compressed skirsch/KCOR mirror</a> matched
          all 506,614,933 bytes sampled in the first 40% of the official file and its advertised
          uncompressed size of 1,417,858,285 bytes. The 53 columns match the{" "}
          <a href={source("cz-meta").url}>official schema</a>. The technical report lists 12,580,942 rows
          versus {count(weekly.stats.rows)} here. Different releases could explain this. Full official
          byte verification remains open.
        </p>
        <p>
          Use DatumUmrtiLPZ for all-cause death. In the full weekly input,{" "}
          {count(weekly.stats.missingLPZ)} rows have a COVID death field without the all-cause death
          field and {count(weekly.stats.differentWeeks)} have discordant weeks. Repeat infections carry{" "}
          {count(weekly.stats.repeatDeaths)} death entries. Use only first episodes. No shared ID permits
          linking across releases.
        </p>
        <h3>Recompute the Czech rate ratio</h3>
        <p>
          For each overlapping stratum, let w equal vaccinated time divided by total time. Add vaccinated
          deaths weighted by 1 − w to obtain R. Sum still-unvaccinated deaths weighted by w to obtain S.
          The Mantel–Haenszel rate ratio is R / S. Each comparison uses its own set of strata.
        </p>
        <Grid
          dense
          columns={["Cohort · all three", "R", "S", "RR (95% CI)"]}
          rows={[
            ["Exact dates", num(day.R, 7), num(day.S, 7), estimate(popRate(day))],
            ["Prior infection · weekly", num(wk.R, 7), num(wk.S, 7), estimate(popRate(wk))],
          ]}
        />
        <p className="fp-small">
          For the approximate log-rate-ratio variance, sum w × (1 − w) × total deaths across strata and
          divide by R × S. Use ±1.96 standard errors before exponentiating. Intervals require at least
          ten Czech deaths per arm and ignore selection bias. A dash means no estimate. An infinite
          endpoint is unbounded.
        </p>
        <Note title="Scope of the audit">
          {sources.length} source entries ·{" "}
          {trials.reduce((n, t) => n + t.rows.length, 0).toLocaleString("en-US")} trial rows ·{" "}
          {count(daily.rows.length + weekly.rows.length + sensitivity.rows.length)} Czech comparison
          rows. Repeated windows and overlapping subgroups describe many of the same deaths. This report
          does not determine individual causation.
        </Note>
      </Sheet>
    </div>
  );
}
function Astra() {
  const trial = part("az-time");
  if (!trial) return null;
  return (
    <>
      <h3>AstraZeneca · AZD1222 versus placebo</h3>
      <p>{trial.summary}</p>
      {matrix(trial)}
      <p className="fp-small">
        PY = person-years. The before and after rows follow adverse-event timing. Missing dates defaulted
        to before. Overlap was possible. {trial.limitations}
      </p>
      <p>
        The safety groups included 8,646 AZD1222 recipients and 4,294 placebo recipients without listed
        conditions. The public tables lack deaths linked to that classification, leaving the subgroup
        comparison unresolved.
      </p>
    </>
  );
}
