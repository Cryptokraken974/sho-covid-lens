import effectiveness from "../data/outcomes/effectiveness.json";
import severe from "../data/outcomes/severe.json";
import pcr from "../data/outcomes/pcr.json";
import safety from "../data/outcomes/safety.json";
import index from "../data/outcomes/index.json";
import ons from "../data/outcomes/ons.json";

export { index, ons };
export const labels: Record<string, string> = {
  pfizer: "Pfizer",
  moderna: "Moderna",
  az: "AstraZeneca",
  infection: "Infection",
  mixed: "Mixed products",
};
export type Product = keyof typeof index.france;
export const products = Object.keys(index.france) as Product[];
export type Ref = { id: string; at: string; page?: number };
export type Estimate = Omit<(typeof severe.estimates)[number], "refs" | "high" | "low"> & {
  refs: Ref[];
  low: number | null;
  high: number | null;
};
export type Finding = Omit<(typeof severe.findings)[number], "refs"> & {
  refs: Ref[];
  month?: string;
  cause?: string;
};
const groups = [effectiveness, pcr, severe, safety];
export const estimates: Estimate[] = groups.flatMap((g): Estimate[] => g.estimates);
export const byId: Record<string, Estimate> = Object.fromEntries(estimates.map((e) => [e.id, e]));
export const sources = Object.fromEntries(index.sources.map((s) => [s.id, s]));
export const fmt = (n: number) => n.toLocaleString("en-US", { maximumFractionDigits: 2 });
export const percent = (n: number) => fmt(n) + "%";
export const value = (e: Estimate) =>
  fmt(e.value) + (e.unit === "%" ? "%" : e.unit === "ratio" ? "×" : " / million");
export const interval = (e: Estimate) =>
  e.low === null || e.high === null ? "Unavailable" : fmt(e.low) + " to " + fmt(e.high);
export const name = (e: Estimate) => e.products.map((p) => labels[p]).join(" + ");
export const eng = (p: string, v: string, t: number) => byId[`effectiveness-eng-${p}-${v}-${t}`];
export const weeks = [2, 5, 10, 15, 20, 25];
export const titleDate = "27 December 2026";
export const monthName = (s: string) =>
  new Date(s + "-01T12:00Z").toLocaleDateString("en-GB", {
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });

type Cell = [
  row: number,
  deaths: number | string,
  personYears: number,
  rate: number | null,
  low: number | null,
  high: number | null,
  unreliable: number,
  previous?: Cell,
];
const series = ons.series as unknown as Record<string, Cell[]>;
export const getSeries = (sex: string, age: string, cause: string, dose: string) =>
  series[[sex, age, cause, dose].join("|")];
export const original = (r: Cell) => r[7] ?? r;
// Never infer a suppressed count or divide by rounded zero person-time.
export const crude = (r: Cell) => (typeof r[1] === "number" && r[2] > 0 ? (100000 * r[1]) / r[2] : null);
export const rates = (cause: string, dose: string) => getSeries("Both", "All", cause, dose);
export const onsRefs: Ref[] = [
  { id: "ons.html", at: "Correction, main points and §4" },
  { id: "ons-bulletin-v1.html", at: "Original main points and §4" },
  { id: "ons-versions.html", at: "29 August correction history" },
];
const versionRefs = (at: string) => [
  ...onsRefs,
  ...["ons.xlsx", "ons-v1.xlsx"].map((id) => ({ id, at: "Table 1 · " + at })),
];
export const audit = ons.audit;
const share = (dose: string, version: (r: Cell) => Cell) => {
  const time = (d: string) => version(rates("all", d).at(-1)!)[2];
  return percent((100 * time(dose)) / (time("none") + time("ever")));
};
const july = ons.months.indexOf("2022-07");
const nonCovid = rates("other", "3plus")
  .slice(july)
  .filter((r, i) => {
    const b = rates("other", "none")[july + i];
    return r[4] !== null && b[5] !== null && r[4] > b[5];
  }).length;
const mortality: Finding[] = [
  {
    id: "ons-correction",
    title: "A correction changed the third-dose comparison",
    month: "2022-11",
    cause: "covid",
    summary:
      "The ONS bulletin says the third-dose group had lower COVID-19 mortality every month. The corrected tables have three exceptions for the published third-dose category, at least 21 days after vaccination.",
    evidence: `Of ${audit.booster.months} comparable months, the third-dose rate was lower than the unvaccinated rate in ${audit.booster.originalLower} before correction and ${audit.booster.lower} after. The exceptions were ${audit.booster.exceptions.map(monthName).join(", ")}. In November the estimate rose from 10.0 to 100.0 per 100,000 person-years (95% CI 88.7–111.4) versus 64.6 (49.8–82.4) unvaccinated. The 358 deaths were unchanged.`,
    interpretation: `ONS acknowledged a person-time error when incorporating fourth doses. The revised third-dose category lost ${fmt(audit.removed)} person-years. The two fourth-dose categories total ${fmt(audit.fourth)}. They match within ${audit.largestResidual} person-year each month, consistent with time counted twice before correction.`,
    limitations:
      "The intervals overlap in September and October. Fourth-dose recipients move out of the third-dose group. Combining categories would need age-specific denominators. These exceptions contradict the literal monthly wording and cannot show causation or intent.",
    estimateIds: [],
    refs: versionRefs("rows 478, 485, 489, 496, 500, 507 and all 26 months"),
  },
  {
    id: "ons-shares",
    title: "May’s exposure shares still match the old file",
    month: "2023-05",
    cause: "all",
    summary:
      "Section 4 of the revised bulletin still assigns 49% and 26% of May 2023 person-time to the third and fourth doses at least 21 days earlier.",
    evidence: `Those two shares were ${share("3plus", original)} and ${share("4plus", original)} in the original file. They are ${share("3plus", (r) => r)} and ${share("4plus", (r) => r)} after correction. The corrected denominator is 615,599 unvaccinated plus 3,300,755 ever-vaccinated person-years.`,
    interpretation:
      "The text appears to retain the original arithmetic. The fourth-dose share changes even though its numerator stays at 1,401,959 person-years.",
    limitations:
      "The shares describe time in each status during May, not the percentage of people who ever received a dose. Published person-years are rounded.",
    estimateIds: [],
    refs: versionRefs("May 2023 rows 280, 287, 289, 290"),
  },
  {
    id: "ons-other",
    title: "Other causes of death moved in the opposite direction",
    month: "2022-11",
    cause: "other",
    summary:
      "The ONS describes slightly lower non-COVID mortality after a third dose in late 2022 and 2023. The corrected ≥21-day category has higher rates than the unvaccinated group throughout that period.",
    evidence: `From July 2022 through May 2023, the third-dose lower confidence limit exceeds the unvaccinated upper limit in ${nonCovid} of 11 months. November 2022 shows 1,971.5 versus 1,129.4 deaths per 100,000 person-years.`,
    interpretation:
      "This challenges the bulletin’s description of this specific category. Health, frailty, care access and eligibility for further doses can change who remains in each group.",
    limitations:
      "Other-cause mortality is a check on group comparability. It cannot isolate harm or benefit from vaccination. This is a descriptive review of repeated monthly comparisons.",
    estimateIds: [],
    refs: versionRefs("rows 786 and 793, July 2022 – May 2023"),
  },
  {
    id: "ons-counts",
    title: "The answer flips when age and exposure time enter the calculation",
    month: "2022-01",
    cause: "covid",
    summary:
      "In every month, the ever-vaccinated group recorded more deaths involving COVID-19 and a lower age-standardised rate than unvaccinated people.",
    evidence: `Across 26 months the ever-vaccinated crude rate was higher in ${audit.ever.higherCrude}, but the age-standardised rate was lower in ${audit.ever.lower}. In January 2022 there were 4,207 vs 790 deaths and 3,303,001 vs 594,245 person-years. Age-standardised rates were 109.8 vs 649.0 per 100,000 person-years.`,
    interpretation: `For all causes, crude mortality was higher in ${audit.all.higherCrude} months and the age-standardised rate lower in ${audit.all.lower}. The different age profiles matter. In the fourth-dose ≥21-day group, COVID-19 rates were below unvaccinated rates in ${audit.fourthDose.lower} of ${audit.fourthDose.months} comparable months.`,
    limitations:
      "These categories overlap. Do not add ever-vaccinated to individual doses. Age standardisation cannot remove differences in health status, infection history or the timing of vaccination.",
    estimateIds: [],
    refs: versionRefs("rows 104, 114, 390, 400, and all 26 months"),
  },
];
export const findings: Finding[] = [...mortality, ...groups.flatMap((g): Finding[] => g.findings)];
export const focus = [
  "ons-correction",
  "severe-fr-age-gap",
  "effectiveness-delta-rows",
  "ons-other",
  "effectiveness-moderna-model",
  "safety-sensitivity",
];
export const byFinding = Object.fromEntries(findings.map((f) => [f.id, f]));
export const report = {
  ...index,
  counts: { ...index.counts, findings: findings.length },
  estimates,
  findings,
  mortality: ons,
  franceColumns: ["vaccinated events", "comparison events", "people per arm"],
};
