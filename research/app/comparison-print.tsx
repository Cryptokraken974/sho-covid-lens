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
} from "./comparison";

function finding(id: string) {
  const f = findings.find((item) => item.id === id);
  if (!f) throw new Error("Missing comparison finding " + id);
  return f;
}
function select(s: Series, fields: Partial<Row>) {
  const result = s.rows.find((r) => Object.entries(fields).every(([k, v]) => r[k as keyof Row] === v));
  if (!result) throw new Error("Missing row in " + s.id + " " + JSON.stringify(fields));
  return result;
}
function bounds(r: Row) {
  return r.low !== null && r.high !== null ? num(r.low) + (r.low < 0 ? " to " : "–") + num(r.high) : "—";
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
        <span>Risk comparison</span>
        <strong>{section}</strong>
      </div>
      {n === 1 ? <h1>{title}</h1> : <h2>{title}</h2>}
      <p className="fp-intro">{intro}</p>
      {children}
      <div className="fp-foot">
        <div>{refs}</div>
        <b>{String(n).padStart(2, "0")} / 16</b>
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

function rs(id: string) {
  return lookup(id).rows;
}
function pick(id: string, fields: Partial<Row>) {
  return select(lookup(id), fields);
}
function refs(...ids: string[]) {
  const seen = new Set<string>();
  return ids
    .flatMap((id) => lookup(id).refs)
    .filter((r) => {
      if (seen.has(r.id) || (r.id.endsWith("-xml") && !r.id.includes("vax"))) return false;
      seen.add(r.id);
      return true;
    })
    .map((r) => (
      <span key={r.id}>
        {citation(
          r.id,
          source(r.id).issuer.split(" · ")[0] +
            (r.id.endsWith("sup")
              ? " supplement"
              : r.id.endsWith("figure")
                ? " figure"
                : " · " + source(r.id).date.slice(0, 4)),
          r.page,
        )}
      </span>
    ));
}
function pair(r: Row) {
  return count(r.events) + " / " + count(r.controlEvents ?? null);
}
function matched(a: string, b: string) {
  return rs(a).map((r) => [r.age, r.sex, estimate(r), estimate(pick(b, { age: r.age, sex: r.sex }))]);
}

export default function ComparisonPrint() {
  const w1 = "review-ifr-wave1-30",
    w2 = "review-ifr-wave2-30",
    omi = "review-ifr-omicron-30",
    kids = "review-ifr-children";
  const french = "review-fr-death",
    admissions = "review-fr-admit";
  const products = ["Pfizer", "Moderna", "AstraZeneca"];
  const doses = ["1", "2", "Booster"];
  const heart = "early-excess",
    history = "early-prior",
    infection = "early-infection",
    canada = "early-canada";
  const sudden = "korea-sudden",
    fatal = "korea-deaths",
    cases = "korea-cases",
    allergic = "korea-anaphylaxis";
  const io = "named-ioannidis",
    older = "named-elderly";
  const cc = "named-cleveland-dose",
    update = "named-updated-dose",
    delta = "named-cleveland-delta",
    omicron = "named-cleveland-omicron";
  return (
    <div className="vx-print ft-print cp-print">
      <Sheet
        n={1}
        section="Research brief"
        title="COVID-19 mortality and vaccine risks"
        intro="What can the evidence tell us about people with no recorded medical conditions? The answer depends on the event, the time at risk and who enters each comparison."
        refs={refs(w2, french, fatal)}
      >
        <div className="fp-leads">
          <div>
            <b>252 vs 739</b>
            <span>
              Deaths per million estimated infections in women and men aged 51–60 without recorded
              conditions in Denmark’s second wave. These are 30-day estimates.
            </span>
          </div>
          <div>
            <b>Day 0</b>
            <span>
              French records count the injection date for all three products. The first week already
              shows fewer COVID-19 deaths in hospital among vaccine recipients. Selection could explain
              part of that early difference.
            </span>
          </div>
          <div>
            <b>8 of 21</b>
            <span>
              South Korea identified eight sudden deaths by autopsy among 21 deaths in adjudicated
              myocarditis cases. All eight occurred on days 1–6. The review included people of varied
              health status.
            </span>
          </div>
        </div>
        <h3>How to read the comparisons</h3>
        <dl className="fp-key">
          <dt>02–03 · Infection</dt>
          <dd>
            Compare age, sex, period and definitions of health. The denominator includes estimated
            infections missed by testing.
          </dd>
          <dt>04–06 · Death</dt>
          <dd>
            Follow mortality from the day of vaccination where possible. Keep separate the first weeks,
            late survivors and causes of death.
          </dd>
          <dt>07–11 · Safety</dt>
          <dd>
            Distinguish modelled excess events from observed diagnoses, fatal cases and spontaneous
            reports.
          </dd>
          <dt>12–14 · Immunity</dt>
          <dd>
            Compare prior doses and prior infections. Test the hypothesis of more severe illness after
            vaccination.
          </dd>
          <dt>15–16 · Verification</dt>
          <dd>Trace discrepancies and inspect the underlying articles and supplements.</dd>
        </dl>
        <Note title="No defensible single risk ratio">
          None of these studies simultaneously matches age, sex, health history, previous infection,
          product, dose and calendar period for both outcomes. A death per infection and a diagnosis per
          dose answer different questions. Dividing them would produce a misleading ranking.
        </Note>
      </Sheet>

      <Sheet
        n={2}
        section="Infection fatality"
        title="No recorded comorbidity"
        intro="Estimated deaths per million infections. Parentheses show source 95% confidence intervals (CIs). An upper limit means the source withheld a point estimate."
        refs={refs(w1, omi, kids)}
      >
        <h3>Denmark · 30-day definitions in the first two waves</h3>
        <Grid
          dense
          columns={["Age", "Sex", "2020 · weeks 11–42", "2020 week 43 to 2021 week 6"]}
          rows={matched(w1, w2)}
        />
        <p>
          These estimates use blood donor antibodies to infer infections. The study looked for hospital
          contacts covering 25 diagnosis groups over five years. Primary care alone could be missed. It
          assumed the same prevalence of infection in both health groups within age and region. The
          bounds mainly reflect uncertainty in antibody measurements.
        </p>
        <h3>Denmark · Omicron, 5 January to 15 March 2022</h3>
        <Grid
          dense
          columns={["Age", "Sex", "Within 30 days", "Within 60 days"]}
          rows={matched(omi, "review-ifr-omicron-60")}
        />
        <p>
          Deaths after a positive PCR may include unrelated causes. The later study used a different
          condition list and included a highly vaccinated population. Sex and age are separate
          breakdowns. Changes in testing and immunity prevent attributing the difference between waves
          solely to the variant.
        </p>
        <h3>Germany · physician-attributed deaths, March 2020 to May 2021</h3>
        <Grid
          dense
          columns={["Age", "Deaths", "Estimated infections", "Deaths per million"]}
          rows={rs(kids).map((r) => [r.age, count(r.events), count(r.base), estimate(r)])}
        />
        <p className="fp-small">
          The German registry and antibody survey drew on hospital populations. The intervals reflect
          uncertainty in antibody prevalence alone. Observing zero deaths in an age band leaves
          uncertainty about its true risk.
        </p>
      </Sheet>

      <Sheet
        n={3}
        section="Age and vulnerability"
        title="How much does age explain?"
        intro="Pezzullo, Ioannidis and colleagues compared pre-vaccine surveys through February 2021. Their estimates include people with medical conditions."
        refs={refs(io, older, "review-open-prior")}
      >
        <h3>Deaths per million infections · country medians</h3>
        <Grid
          dense
          columns={["Age", "Median IFR", "Per million", "Middle 50% of countries", "Omit zero deaths¹"]}
          rows={rs(io).map((r) => {
            const alt = rs(io + "-nonzero").find((a) => a.age === r.age);
            return [
              r.age,
              fmt(r, lookup(io)),
              perMillion(r),
              num((r.low ?? 0) * 10000) + "–" + num((r.high ?? 0) * 10000),
              alt ? perMillion(alt) : "—",
            ];
          })}
        />
        <p className="fp-small">
          ¹ The final column excludes country–age combinations with zero observed deaths. The two
          broadest ages overlap the preceding rows. The interquartile range (IQR) describes variation
          across countries.
        </p>
        <Note title="Why the youngest estimate changes">
          In ages 0–19 the median rises from 3 to 10 per million when zero-death observations are
          removed. A zero can arise from small numbers. Removing it also preferentially removes low
          observed rates.
        </Note>
        <h3>Older adults · Axfors and Ioannidis</h3>
        <Grid
          columns={["Residence", "Median IFR", "Country range", "Antibody loss scenario"]}
          rows={rs(older).map((r) => [
            r.group,
            num(r.value) + "%",
            bounds(r) + "%",
            num(pick(older + "-waning", { group: r.group }).value) + "%",
          ])}
        />
        <p>
          Thresholds varied between 60+, 65+ and 70+. Community residents may still have chronic
          conditions. Some residence counts were imputed. Assuming 5% monthly antibody loss raises the
          implied number of previous infections, lowering the estimated infection fatality rate (IFR).
        </p>
        <h3>Pfizer · English children without clinical vulnerability</h3>
        <Grid
          dense
          columns={["Age", "Dose", "COVID-19 admission", "Pericarditis", "Non-COVID death"]}
          rows={rs("review-open")
            .filter((r) => r.group === "COVID-19 hospitalisation")
            .map((r) => [
              r.age,
              r.dose,
              estimate(r),
              ...["Pericarditis", "Non-COVID death"].map((group) =>
                estimate(pick("review-open", { age: r.age, dose: r.dose, group })),
              ),
            ])}
        />
        <p className="fp-small">
          OpenSAFELY differences per million over 20 weeks from assignment (95% CIs). Negative means
          fewer events. Dose 1 compares with no vaccine at entry and allows later doses. Dose 2 compares
          with one dose. No COVID-19 deaths were recorded. Dashes mean no estimate. The study excluded
          recent infection and clinical vulnerability, allowing other conditions.
        </p>
        <p className="fp-small">
          For dose 1 at ages 12–15, admission differences were{" "}
          {estimate(pick("review-open-prior", { prior: "No known infection" }))} per million without
          known infection and {estimate(pick("review-open-prior", { prior: "Previous infection" }))}{" "}
          after prior infection. Both intervals include zero. Each subgroup used its own risk set.
        </p>
      </Sheet>

      <Sheet
        n={4}
        section="France · adults 50+"
        title="COVID-19 outcomes from injection day"
        intro="Bouillon and colleagues matched each vaccinated adult to an unvaccinated control. Follow-up ran from December 2020 to August 2021. These analyses include people with medical conditions."
        refs={refs(french)}
      >
        <h3>Adjusted hazard ratios (HRs) and 95% CIs · model 2</h3>
        <Grid
          dense
          columns={["Product", "Dose", "Days", "Deaths · V / C", "Death HR", "Admission HR"]}
          rows={rs(french).map((r) => [
            r.product,
            r.dose,
            r.window,
            pair(r),
            compact(r),
            compact(pick(admissions, { product: r.product, dose: r.dose, window: r.window })),
          ])}
        />
        <p className="fp-small">
          V / C gives in-hospital COVID-19 deaths among vaccine recipients and controls. A plus sign
          means follow-up from that day. Windows overlap and should never be summed. Day 0 is the
          injection date.
        </p>
        <Note title="A very early difference needs scrutiny">
          {finding("review-fr-early").evidence} {finding("review-fr-early").interpretation}
        </Note>
        <h3>How far the results travel</h3>
        <p>
          Each product has its own comparison group and schedule. A hazard ratio below one indicates a
          lower modelled hazard in that comparison. These estimates cannot rank products head to head,
          identify vaccine-caused deaths or isolate people without comorbidities.
        </p>
      </Sheet>

      <Sheet
        n={5}
        section="Early mortality"
        title="Deaths in the first two and four weeks"
        intro="The US Vaccine Safety Datalink examined deaths from December 2020 through August 2021. Xu and colleagues compared each person’s time after vaccination with their other observation time."
        refs={refs("early-allcause", "review-youth")}
      >
        <h3>US · ages 12 and over, incidence rate ratios (IRRs) and 95% CIs</h3>
        <Grid
          dense
          columns={["Product", "Dose", "Days", "All causes", "Non-COVID", "Cardiac¹"]}
          rows={rs("early-allcause").map((r) => [
            r.product,
            r.dose,
            r.window,
            compact(r),
            ...["early-noncovid", "early-cardiac"].map((id) =>
              compact(pick(id, { product: r.product, dose: r.dose, window: r.window })),
            ),
          ])}
        />
        <p className="fp-small">
          ¹ Six sites supplied cause-of-death information. Each 14-day period falls inside the
          corresponding 28-day period. Dose 1 follow-up ends at dose 2 if sooner. Older adults account
          for most deaths.
        </p>
        <p>
          The investigators adjusted for calendar month and the possibility that a death prevented
          another dose. Patients who become ill can postpone vaccination. The resulting drop in deaths
          around injection dates may mask rare harms. A sensitivity analysis excluded prior cancer or
          heart disease, leaving other conditions possible.
        </p>
        <Youth />
      </Sheet>

      <Sheet
        n={6}
        section="France · adults 18–59"
        title="Two clocks for all-cause mortality"
        intro="Semenzato and colleagues used separate methods before and after month six. The later study includes a group with no recorded comorbidity. That estimate pools mRNA products."
        refs={refs("review-long", "review-short")}
      >
        <h3>Later cohort · from month 6 through March 2025</h3>
        <Grid
          dense
          columns={["Group", "Deaths / mRNA recipients", "Deaths / controls", "Weighted HR (95% CI)"]}
          rows={rs("review-long")
            .filter((r) => !r.group?.includes("hospitalisation"))
            .map((r) => [
              r.group,
              count(r.events) + " / " + count(r.base),
              count(r.controlEvents ?? null) + " / " + count(r.controlBase ?? null),
              estimate(r),
            ])}
        />
        <p className="fp-small">
          The same unvaccinated controls appear in both product comparisons. Groups overlap. Comorbidity
          history included psychiatric illness and psycholeptic use. Health status, age, sex and product
          are separate breakdowns.
        </p>
        <h3>Earlier analysis · May 2021 to July 2022</h3>
        <Grid
          columns={["mRNA dose", "Months 0–3¹ · IRR (95% CI)", "Months 3–6 · IRR (95% CI)"]}
          rows={["1", "2", "3", "Any"].map((dose) => [
            dose,
            ...rs("review-short")
              .filter((r) => r.dose === dose)
              .map(estimate),
          ])}
        />
        <p>
          ¹ The authors handled injection day separately. This analysis compared time after vaccination
          with baseline time for the same individuals. The table gives no individual product estimates.
        </p>
        <Note title="Reconstructing missing days">
          The source tables account for 60,979 of 60,997 deaths.{" "}
          {finding("review-long-clock").interpretation} Imputing this difference as vaccine-attributable
          mortality would require evidence the study does not supply.
        </Note>
        <p>
          Surviving to month six is a condition for entering the long-term analysis. Selection and
          residual differences between recipients and controls limit causal interpretation of the
          apparent reduction.
        </p>
      </Sheet>

      <Sheet
        n={7}
        section="Cardiac inflammation"
        title="Hospital admissions and excess events"
        intro="The largest signals in these tables occur after dose 2 in young people. A hospital admission for myocarditis and a death from myocarditis are separate outcomes."
        refs={refs(heart, "early-vsd", canada)}
      >
        <h3>England · myocarditis admissions, ages 16–39, 2021–22</h3>
        <Grid
          dense
          columns={["Product", "Dose", "IRR · days 0–6", "IRR · days 7–13", "Excess / million¹"]}
          rows={rs("early-myocarditis")
            .filter((r) => r.age === "16–39" && r.sex === "Both" && r.window === "0–6")
            .map((r) => {
              const excess = rs(heart).find(
                (e) => e.age === r.age && e.product === r.product && e.dose === r.dose,
              );
              return [
                r.product,
                r.dose,
                estimate(r),
                estimate(
                  pick("early-myocarditis", {
                    age: r.age,
                    sex: r.sex,
                    dose: r.dose,
                    product: r.product,
                    window: "7–13",
                  }),
                ),
                excess ? estimate(excess) : "—",
              ];
            })}
        />
        <p className="fp-small">
          ¹ Modelled excess per million doses, days 0–6. Only selected raised estimates met the paper’s
          threshold. Bounds hold the event count fixed. A dash means no estimate. The same study
          estimated {num(pick(infection, { age: "16–39", window: "0" }).value)} excess admissions per
          million confirmed infections on the test date and{" "}
          {num(pick(infection, { age: "16–39", window: "1–27" }).value)} on days 1–27. Testing at
          admission may affect timing.
        </p>
        <h3>Dose 2 · myocarditis or pericarditis per million doses</h3>
        <Grid
          dense
          columns={["Study", "Product", "Age", "Male (95% CI)", "Female (95% CI)"]}
          rows={["early-vsd", canada].flatMap((id) =>
            rs(id)
              .filter((r) => r.sex === "Male" && r.dose === "2")
              .map((r) => [
                id === canada ? "Canada · excess" : "US · observed",
                r.product,
                r.age,
                estimate(r),
                estimate(pick(id, { age: r.age, product: r.product, sex: "Female", dose: r.dose })),
              ]),
          )}
        />
        <p>
          <b>US · days 0–7.</b> Clinicians verified emergency or inpatient diagnoses. Recent infections
          identified within 30 days were excluded. These rates include cases that might have occurred
          without vaccination.
        </p>
        <p>
          <b>Canada · onset within seven days.</b> Investigators subtracted expected rates from 2015–19
          from qualified reports. Hospital coding and passive reporting can capture different cases. The
          paper gives no separate day-zero count.
        </p>
        <p className="fp-small">
          The studies included people with varied health histories. Differences in case definitions,
          schedules and reference populations preclude pooling their estimates.
        </p>
      </Sheet>

      <Sheet
        n={8}
        section="Prior infection"
        title="What changes after a previous infection?"
        intro="One study examined heart inflammation after a dose. Another measured severe COVID-19 during Omicron. Both rely on recorded infection history, which misses some previous infections."
        refs={refs(history, "review-hybrid")}
      >
        <h3>England · myocarditis or pericarditis admissions, ages 16–39</h3>
        <Grid
          dense
          columns={["Product", "Dose", "Prior · 0–6", "Prior · 7–13", "None · 0–6", "None · 7–13"]}
          rows={products.flatMap((product) =>
            doses
              .filter((d) => d !== "Booster" || product !== "AstraZeneca")
              .map((dose) => [
                product,
                dose,
                ...["Previous infection", "No known infection"].flatMap((prior) =>
                  ["0–6", "7–13"].map((window) =>
                    estimate(pick(history, { prior, dose, window, product })),
                  ),
                ),
              ]),
          )}
        />
        <p className="fp-small">
          IRRs (95% CIs) relative to each person’s baseline time. “None” means no known infection. Dashes
          mark missing estimates. The tables use days 7–13 despite the abstract’s wording. Both sexes and
          health groups are combined.
        </p>
        <p>
          First-week rates rose after each mRNA product’s second dose in both groups. The smaller
          estimates in those with previous infection would need a formal interaction test to establish a
          difference.
        </p>
        <h3>Qatar · severe, critical or fatal COVID-19, December 2021 to February 2022</h3>
        <Grid
          dense
          columns={["Analysis", "Prior infection", "Doses", "Days", "Cases", "Effectiveness % (95% CI)"]}
          rows={rs("review-hybrid").map((r) => [
            r.group?.replace(" study", ""),
            r.prior === "Previous infection" ? "Yes" : "None known",
            r.dose,
            r.window,
            count(r.events),
            estimate(r),
          ])}
        />
        <p>
          Each product analysis compares with people who had neither documented infection nor
          vaccination. Prior infection required a positive test at least 90 days earlier. Cases include
          people who survived.
        </p>
        <Note title="What the exclusions cost">
          The investigators excluded days 0–13 after dose 2 and 0–6 after dose 3. These estimates cannot
          measure early harm. Sparse events give broad intervals, even when the point estimate is 100%.
          The incremental effect of another dose after recovery requires a direct comparison between
          recovered groups.
        </Note>
      </Sheet>

      <Sheet
        n={9}
        section="Clotting and platelets"
        title="AstraZeneca and rare clotting reports"
        intro="The UK regulator received 445 reports of major thrombosis with thrombocytopenia (TTS) after AstraZeneca through 23 November 2022. Of these, 81 had a fatal outcome."
        refs={refs("early-tts", "early-wales")}
      >
        <h3>UK · Yellow Card counts and rates per million doses</h3>
        <Grid
          columns={["Dose", "Reports", "All ages", "18–49", "50+", "Fatal reports", "Fatal / million"]}
          rows={rs("early-tts-fatal").map((r) => {
            const s = pick("early-tts", { dose: r.dose, age: "All ages" });
            return [
              r.dose,
              count(s.events),
              num(s.value),
              ...["18–49", "50+"].map((age) => num(pick("early-tts", { age, dose: r.dose }).value)),
              count(r.events),
              num(r.value, 3),
            ];
          })}
        />
        <p>
          {finding("early-clots").evidence} Reporting can be incomplete or include unrelated events. The
          source supplies no fixed onset window or matched background rate.
        </p>
        <p className="fp-small">
          Among the AstraZeneca reports, 36 of 219 in men and 44 of 221 in women were fatal. One
          additional fatal report lacked sex information. The regulator also received 33 reports after
          Pfizer (four fatal) and eight after Moderna (one fatal). These counts lack comparable
          sex-specific exposure totals.
        </p>
        <h3>Wales · first diagnoses by time since dose 1, ages 16+</h3>
        <Grid
          dense
          columns={["Diagnosis", "Days", "AstraZeneca IRR (95% CI)", "Pfizer IRR (95% CI)"]}
          rows={["Thrombocytopenia", "Venous thromboembolic (VTE)", "Arterial Thrombosis"].flatMap(
            (group) =>
              ["0–7", "8–14", "15–21", "22–28"].map((window) => [
                group.startsWith("Venous") ? "Venous clot" : group,
                window,
                ...["AstraZeneca", "Pfizer"].map((product) =>
                  estimate(pick("early-wales", { product, dose: "1", window, group })),
                ),
              ]),
          )}
        />
        <p className="fp-small">
          Linked Welsh records from December 2020 through December 2021. The reference includes each
          person’s baseline time before vaccination and from day 29 onward. The authors modelled the 14
          days before injection separately. A dash means no estimate.
        </p>
        <Note title="The diagnoses differ">
          TTS requires both a clot and a low platelet count. A change in one broad diagnostic category
          cannot establish the rate of that combination. Conversely, an average across all venous clots
          could hide a small increase in a specific syndrome.
        </Note>
      </Sheet>

      <Sheet
        n={10}
        section="South Korea · 2021"
        title="Deaths among myocarditis cases"
        intro="Korean experts classified 480 cases as vaccine-related among 44,276,704 recipients. Of those, 21 died. Investigators considered onset on days 0–42 and excluded reports with a positive COVID-19 test."
        refs={refs(fatal, sudden)}
      >
        <h3>Per million recipients · all ages and health histories combined</h3>
        <Grid
          dense
          columns={["Product", "Dose", "Recipients", "Cases / million¹", "Deaths", "Deaths / million²"]}
          rows={rs(fatal)
            .filter((r) => r.product !== "Pooled" || r.dose === "Any")
            .map((r) => [
              r.product,
              r.dose,
              count(r.base),
              estimate(pick(cases, { product: r.product, dose: r.dose })),
              count(r.events),
              compact(r),
            ])}
        />
        <p className="fp-small">
          ¹ The published incidence includes survivors and deaths. Kaplan–Meier estimates can differ from
          raw quotients. ² Observed fatal cases divided by recipients, with Wilson 95% CIs. The pooled
          figure includes Janssen. Dose 2 product totals are provisional because of conflicting schedule
          counts (p. 15).
        </p>
        <h3>Sudden deaths · myocarditis confirmed at autopsy</h3>
        <Grid
          dense
          columns={["Case", "Product", "Dose", "Age", "Sex", "Day of death"]}
          rows={rs(sudden).map((r, i) => [i + 1, r.product, r.dose, r.age, r.sex, r.window])}
        />
        <h3>Thirteen in-hospital deaths · day symptoms began</h3>
        <Grid
          dense
          columns={["Product", "Symptom onset days, one per patient"]}
          rows={products.map((product) => [
            product,
            rs("korea-fulminant")
              .filter((r) => r.group?.startsWith("Fatal") && r.product === product)
              .map((r) => Number(r.window))
              .sort((a, b) => a - b)
              .join(", "),
          ])}
        />
        <p>
          Two people who later died in hospital developed symptoms on vaccination day. Ten of the
          thirteen developed symptoms by day 13. The supplement gives onset dates here, so the dates of
          those deaths cannot be inferred. No unvaccinated comparison or joint product, age, sex and
          health denominators are available.
        </p>
      </Sheet>

      <Sheet
        n={11}
        section="South Korea · surveillance"
        title="Four different safety and mortality records"
        intro="Age and sex provide context for the Korean findings. The reporting system, expert reviews and population forecasts each count different events."
        refs={refs("korea-age", allergic, "korea-all", "korea-covid-history")}
      >
        <h3>Myocarditis · reported incidence per million people, February–December 2021</h3>
        <Grid
          dense
          columns={["Age", "Cases", "Both (95% CI)", "Male (95% CI)", "Female (95% CI)"]}
          rows={rs("korea-age")
            .filter((r) => r.sex === "Both")
            .map((r) => [
              r.age,
              count(r.events),
              estimate(r),
              ...["Male", "Female"].map((sex) => estimate(pick("korea-age", { age: r.age, sex }))),
            ])}
        />
        <p className="fp-small">
          The male and female denominators do not sum to the combined denominator within any age band.
          The table retains each published estimate. Age groups combine products and schedules.
        </p>
        <h3>Anaphylaxis · confirmed reports per million doses through October 2021</h3>
        <Grid
          dense
          columns={["Age", "Pfizer", "Moderna", "AstraZeneca"]}
          rows={rs(allergic)
            .filter((r) => r.product === "Pfizer" && r.sex === "Both")
            .map((r) => [
              r.age,
              ...products.map((product) =>
                num(pick(allergic, { age: r.age, product, sex: "Both" }).value, 3),
              ),
            ])}
        />
        <p>
          All 454 confirmed reactions began within 20 hours of injection. Of these, 309 began within 15
          minutes. Clinicians separately reported 835 deaths as suspected adverse events after 78,416,802
          doses without a fixed window. These might overlap the myocarditis cases and cannot establish
          causation.
        </p>
        <h3>All-cause deaths compared with a forecast</h3>
        <p>
          {finding("korea-forecast").summary} {finding("korea-forecast").evidence} There is no individual
          vaccination linkage here.
        </p>
        <h3>COVID-19 deaths without a recorded condition</h3>
        <p>
          From January 2020 through August 2023, 1,521 of 35,605 deaths (4.27%) had no underlying
          condition recorded. This describes the share among deaths. An infection fatality calculation
          would require counts of infected people without those conditions.
        </p>
      </Sheet>

      <Sheet
        n={12}
        section="Cleveland Clinic · staff"
        title="Prior doses and the current formulation"
        intro="Ohio employees contributed two potentially overlapping cohorts. Both examined positive nucleic acid tests. Neither study separated severe disease, mortality or employees free of medical conditions."
        refs={refs(cc, update)}
      >
        <h3>Prior doses versus zero at entry · adjusted infection HR (95% CI)</h3>
        <Grid
          columns={["Previous doses", "2022–23 · 51,017 staff", "2023–24 · 48,210 staff"]}
          rows={rs(cc).map((r) => [r.dose, estimate(r), estimate(pick(update, { dose: r.dose }))])}
        />
        <p>
          Higher prior dose counts were associated with higher detected infection hazards. The later
          study adjusted for previous testing, yet differences in recent exposure, testing behaviour and
          undetected prior infections may remain. One person can have many prior doses and also receive
          the current vaccine.
        </p>
        <h3>Current formulation versus no current dose · within each period</h3>
        <Grid
          dense
          columns={["Formulation", "Circulating variant period", "Adjusted infection HR (95% CI)"]}
          rows={["named-cleveland-boost", "named-updated-boost"].flatMap((id) =>
            rs(id).map((r) => [r.dose, r.group, estimate(r)]),
          )}
        />
        <p>
          Both studies counted the current dose from day 7. People in days 0–6 after the injection
          remained in the comparison group for current vaccination. The published ratios cannot
          reconstruct the first week.
        </p>
        <h3>Previous infection · the reference group changes</h3>
        <Grid
          dense
          columns={["Study", "Most recent infection", "Reference", "Adjusted HR (95% CI)"]}
          rows={["named-cleveland-history", "named-updated-history"].flatMap((id, i) =>
            rs(id).map((r) => [i ? "2023–24" : "2022–23", r.prior, r.group?.slice(3), estimate(r)]),
          )}
        />
        <Note title="What this tests">
          The prior-dose and current-dose results can coexist because they compare different groups. A
          rise in detected infections merits investigation. Antibody-dependent enhancement requires
          evidence about how immunity influences subsequent disease. These data measure neither the
          mechanism nor clinical severity.
        </Note>
      </Sheet>

      <Sheet
        n={13}
        section="Cleveland Clinic · patients"
        title="Death after a positive test"
        intro="Wang and colleagues followed 76,350 PCR-positive patients. Calendar periods approximate Delta and Omicron. Deaths came from linked records without individual cause adjudication described in the main methods."
        refs={refs(delta)}
      >
        <h3>28-day mortality after diagnosis · Kaplan–Meier estimates</h3>
        <Grid
          columns={["Period", "Testing dates", "Positive patients", "Mortality % (95% CI)"]}
          rows={rs("named-cleveland-28").map((r, i) => [
            r.group,
            i ? "19 Dec 2021 – 31 Jan 2022" : "1 Oct – 11 Dec 2021",
            i ? "47,352" : "28,998",
            estimate(r),
          ])}
        />
        <p className="fp-small">
          The transition week was excluded. The estimates condition on detection and include all health
          histories. The longer follow-up below runs through 10 June 2022.
        </p>
        <h3>Adjusted death HRs (95% CIs) among those testing positive</h3>
        <Grid
          dense
          columns={["Comparison", "Delta period", "Omicron period"]}
          rows={rs(delta).map((r, i) => [
            [
              "mRNA dose 2 · ≥180 days vs unvaccinated",
              "mRNA dose 2 · 14–179 days vs unvaccinated",
              "mRNA dose 3 · ≥180 days vs unvaccinated",
              "mRNA dose 3 · 14–179 days vs unvaccinated",
              "Other vaccination vs unvaccinated",
              "Infection >90 days earlier vs none recorded",
              "Age 65+ vs under 65",
              "Male vs female",
              "Respiratory condition¹",
              "Nonrespiratory condition¹",
              "Immunocompromised¹",
            ][i],
            estimate(r),
            estimate(rs(omicron)[i]),
          ])}
        />
        <p className="fp-small">
          ¹ Each condition is compared with absence of that particular category. Adjustment cannot
          recreate a subgroup in which all conditions are absent. Days 0–13 after doses 2 and 3 have no
          separate estimates.
        </p>
        <h3>Comparing periods</h3>
        <Grid
          dense
          columns={["Comparison", "Adjusted death HR (95% CI)"]}
          rows={rs("named-cleveland-period").map((r) => [r.group, estimate(r)])}
        />
        <p className="fp-small">
          Table 1 repeats the death counts 1,613 and 152 for both location and age. The counts need
          verification against the source records.
        </p>
        <Note title="Why the results can differ from the employee studies">
          This study begins after a positive test. Getting tested and infected can both depend on
          immunity, behaviour and health. Associations within this selected group cannot identify
          all-cause risk from the day of vaccination. Multiplying the subgroup HRs would create an
          unsupported personal forecast.
        </Note>
      </Sheet>

      <Sheet
        n={14}
        section="Enhanced disease"
        title="Testing the enhancement hypothesis"
        intro="Antibody-dependent enhancement (ADE) is one possible mechanism of vaccine-associated enhanced disease (VAED). The clinical question is whether a subsequent infection causes more severe disease after vaccination."
        refs={refs("review-vaed", french, cc)}
      >
        <h3>US Vaccine Safety Datalink · March–October 2021</h3>
        <p>
          Boyce and colleagues reviewed 400 sampled hospital records and retained 215 adults with
          COVID-19. The 92 vaccinated patients had received Pfizer (50), Moderna (19) or Janssen (23).
          There was no AstraZeneca arm.
        </p>
        <Grid
          columns={["Outcome", "Vaccinated / 92", "Unvaccinated / 123", "Adjusted risk ratio (95% CI)"]}
          rows={rs("review-vaed").map((r) => [
            r.group,
            count(r.events),
            count(r.controlEvents ?? null),
            estimate(r),
          ])}
        />
        <p>
          Severe illness meant a WHO score of at least 6. Intensive care and severe illness were primary
          outcomes. Researchers added death and the combined outcome afterwards. The adjusted analysis
          accounted for clinical factors and previous infection.
        </p>
        <Note title="The study did not detect increased severity">
          The investigators looked for a ratio above one with its entire 95% interval above one. None met
          that criterion. The design selected patients already in hospital and excluded partial
          vaccination, including the first 14 days after completion. It cannot quantify the incidence of
          ADE or rule out a rare subgroup effect.
        </Note>
        <h3>What would strengthen the test?</h3>
        <dl className="fp-key">
          <dt>Include every day</dt>
          <dd>
            Compare equally eligible groups starting on injection day. Separate day 0, days 1–6, 7–13 and
            later periods. Record symptom onset and test dates to identify infections underway before
            vaccination.
          </dd>
          <dt>Match immune history</dt>
          <dd>
            Use documented infections and serology where available. Align age, sex, underlying
            conditions, product, dose, time since exposure and circulating variant.
          </dd>
          <dt>Test clinical outcomes</dt>
          <dd>
            Measure severe disease and deaths across the whole eligible population as well as among
            infected people. Check differences in testing, access to care and treatment.
          </dd>
          <dt>Estimate absolute risk</dt>
          <dd>
            Compare cumulative deaths over the same period in each group. Include the chance of infection
            under each strategy. A fatality rate conditional on infection cannot give the number of
            deaths prevented on its own.
          </dd>
          <dt>Assess mechanism</dt>
          <dd>
            Look for independent clinical and immunological evidence linking antibodies to worse disease.
            Positive tests or noninfectious vaccine reactions alone cannot establish that link.
          </dd>
        </dl>
      </Sheet>

      <Sheet
        n={15}
        section="Verification"
        title="Where the source records diverge"
        intro="These checks distinguish reporting discrepancies from differences in study design. Each item warrants clarification. A mismatch alone cannot establish intent or fabrication."
        refs={refs(cases, heart, canada, cc, "review-long", "review-open-prior")}
      >
        {[
          "review-long-eight",
          "korea-age-check",
          "korea-schedule",
          "early-bounds",
          "early-canada",
          "named-bivalent-counts",
          "review-open",
        ].map((id, i) => {
          const f = finding(id);
          return (
            <div className="fp-check" key={id}>
              <h3>
                <span>0{i + 1}</span>
                {f.title}
              </h3>
              <p>{f.evidence}</p>
            </div>
          );
        })}
        <Note title="A difference that may follow from the method">
          The Korean study reports 1.9 myocarditis cases per million third Moderna doses. Simple division
          gives 11 / 6,930,450, or 1.59 per million. Kaplan–Meier estimates can account for unequal
          follow-up. Resolving the difference requires the risk sets over time.
        </Note>
      </Sheet>

      <Sheet
        n={16}
        section="Sources and scope"
        title="Evidence register"
        intro={
          <>
            Selected historical studies and guidance. The accompanying dashboard contains{" "}
            {count(series.length)} sets of estimates, {count(findings.length)} review notes and{" "}
            {count(sources.length)} source records. Some papers contribute to multiple sections.
          </>
        }
        refs="COVID Lens · Historical evidence review · 28 December 2026"
      >
        <div className="cp-register">
          {sources
            .filter((s) => !s.id.endsWith("-xml") || s.id === "early-vax-xml")
            .filter(
              (s) =>
                !s.id.endsWith("-sup") &&
                !s.id.endsWith("-figure") &&
                !(s.file.endsWith(".json") && s.id !== "named-updated") &&
                !s.id.endsWith("-s2"),
            )
            .map((s) => (
              <div key={s.id}>
                <a href={s.url}>
                  {s.issuer.split(" · ")[0]} · {s.date.slice(0, 4)}
                </a>
                <span>{s.title}</span>
              </div>
            ))}
        </div>
        <p className="fp-small">
          Links open original records where available. Page footers also link to selected supplements.
          The local archive for the later Cleveland Clinic employee study holds the abstract and
          metadata. The reviewer consulted the published table separately.
        </p>
        <p className="fp-small">
          The evidence reflects the products, schedules, testing practices and populations of each
          historical period. This selection cannot determine a current personal risk or replace clinical
          evaluation. Tables round for display. Repeated analyses may include the same people.
        </p>
      </Sheet>
    </div>
  );
}

function Youth() {
  return (
    <>
      <h3>England · ages 12–29, December 2020 to May 2022</h3>
      <Grid
        dense
        columns={["Platform", "Dose", "Sex", "Death", "Period", "IRR (95% CI)"]}
        rows={rs("review-youth").map((r) => [r.product, r.dose, r.sex, r.group, r.window, estimate(r)])}
      />
      <p className="fp-small">
        The authors compared each person with time beyond 12 weeks. Exact handling of vaccination day is
        unclear. The non-mRNA or unknown group was largely AstraZeneca. The subgroup estimate cannot be
        assigned solely to AstraZeneca or to women without underlying conditions.
      </p>
      <Note title="Women aged 12–29 after dose 1 of non-mRNA or unknown type">
        {finding("review-youth").interpretation} After a positive test, separate models found 12-week
        all-cause IRRs of 2.50 in unvaccinated and 1.94 in vaccinated people. Eligibility and follow-up
        differ, so these estimates cannot be divided to estimate vaccine effects.
      </Note>
    </>
  );
}
