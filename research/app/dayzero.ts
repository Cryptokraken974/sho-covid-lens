import az from "../data/dayzero/az.json";
import trialData from "../data/dayzero/trials.json";
import exactData from "../data/dayzero/daily.json";
import weekData from "../data/dayzero/weekly.json";
import germany from "../data/dayzero/germany.json";
import revisions from "../data/dayzero/revisions.json";

export type Ref = { id: string; at: string };
export type Source = {
  id: string;
  title: string;
  issuer: string;
  date: string;
  url: string;
  file: string;
  sha256?: string;
  bytes?: number;
  download?: string;
  csvSHA256?: string;
};
export type Section = {
  id: string;
  location: string;
  period: string;
  title: string;
  summary: string;
  method: string;
  limitations: string;
  columns: string[];
  rows: (string | number | null)[][];
  refs: Ref[];
};
export type TrialRow = {
  age: string;
  sex: string;
  prior: string;
  health: string;
  window: string;
  group: string;
  vN: number;
  cN: number;
  vDays: number;
  cDays: number;
  vDeaths: number;
  cDeaths: number;
};
export type Cohort = {
  id: string;
  product: string;
  trial: string;
  period: string;
  summary: string;
  method: string;
  limitations: string;
  healthDefinition: string;
  priorDefinition: string;
  refs: Ref[];
  rows: TrialRow[];
};
export type PopRow = {
  product: string;
  age: string;
  sex: string;
  period: string;
  window: string;
  dose: string;
  vDeaths: number;
  vTime: number;
  cDeaths: number;
  cTime: number;
  R: number;
  S: number;
  varianceTerm: number;
  vExcludedTime: number;
  vExcludedDeaths: number;
};
export type Population = { stats: Record<string, number>; rows: PopRow[]; sources: Source[] };
function inflate(
  data: { stats: Record<string, number>; columns: string[]; rows: (string | number)[][] },
  sources: Source[],
): Population {
  return {
    stats: data.stats,
    sources,
    rows: data.rows.map(
      (values) => Object.fromEntries(data.columns.map((k, i) => [k, values[i]])) as PopRow,
    ),
  };
}
export const trials: Cohort[] = trialData.cohorts;
export const daily = inflate(exactData, exactData.sources);
export const weekly = inflate(weekData, weekData.sources);
export const sensitivity = inflate(weekData.sensitivity, weekData.sources);
export const preRollout = inflate(weekData.preRollout, weekData.sources);
export const sections: Section[] = [...germany.sections, ...revisions.sections, ...az.sections];
export const sources: Source[] = [
  ...trialData.sources,
  ...daily.sources,
  ...weekly.sources,
  ...germany.sources,
  ...revisions.sources,
  ...az.sources,
  {
    id: "cz-meta",
    file: "cz-meta.json",
    title: "NZIP weekly file · 53 fields",
    issuer: "Czech Ministry of Health",
    date: "2024-10-10",
    url: "https://data.mzcr.cz/data/schemata/402/Otevrena-data-NR-26-30-COVID-19-prehled-populace-2024-01.csv-metadata.json",
    sha256: "5360454d6f211e5afe3ad08ddff2e4d6bff7fd3dda162c8b6505d86df23a5b6d",
    bytes: 15036,
  },
];
export function source(id: string) {
  return sources.find((s) => s.id === id)!;
}
export function num(v: number | null, digits = 4) {
  return v == null ? "—" : v.toLocaleString("en-US", { maximumSignificantDigits: digits });
}
export function count(v: number | null) {
  return v == null ? "—" : v.toLocaleString("en-US", { maximumFractionDigits: 0 });
}
export type Estimate = { value: number | null; low: number | null; high: number | null };
const missing = { value: null, low: null, high: null };
// Solve Pr[X <= k] = target for X ~ Binomial(n,p), small observed trial totals.
function invert(n: number, k: number, target: number) {
  let lo = 0,
    hi = 1;
  for (let step = 0; step < 60; step++) {
    const p = (lo + hi) / 2;
    let cdf = 0,
      bin = 1;
    for (let j = 0; j <= k; j++) {
      cdf += bin * p ** j * (1 - p) ** (n - j);
      bin *= (n - j) / (j + 1);
    }
    if (cdf > target) lo = p;
    else hi = p;
  }
  return (lo + hi) / 2;
}
export function trialRate(r: TrialRow): Estimate {
  const { vDeaths: a, cDeaths: b, vDays: x, cDays: y } = r,
    n = a + b;
  if (!n || !x || !y) return missing;
  const transform = (p: number) => ((p / (1 - p)) * y) / x;
  return {
    value: b ? (a * y) / (b * x) : null,
    low: a ? transform(invert(n, a - 1, 0.975)) : 0,
    high: b ? transform(invert(n, a, 0.025)) : null,
  };
}
export function popRate(r: PopRow): Estimate {
  if (!r.S || !r.vTime || !r.cTime) return missing;
  const value = r.R / r.S;
  if (!r.R || r.vDeaths < 10 || r.cDeaths < 10) return { ...missing, value };
  const factor = Math.exp(1.95996398454 * Math.sqrt(r.varianceTerm / (r.R * r.S)));
  return { value, low: value / factor, high: value * factor };
}
export function interval(e: Estimate) {
  if (e.low == null) return "—";
  return num(e.low, 3) + "–" + (e.high == null ? "∞" : num(e.high, 3));
}
export function downloadEvidence() {
  const info = {
    title: "All-cause mortality from day zero",
    edition: "2026-12-28",
    scope:
      "Aggregate exposures only. Risk sets overlap across windows and comparisons. First follows the first brand through later doses. Weekly is the previous-year analysis. Sensitivity permits same-year vaccination. PreRollout requires a first positive test before the week of 21 December 2020.",
    methods:
      "Trial rate ratio = vaccine deaths / vaccine days divided by placebo deaths / placebo days. Exact conditional Poisson intervals. Czech MH ratio = R / S. Variance of log ratio = varianceTerm / (R × S), approximate intervals shown for 10+ deaths in each arm. vTime and cTime are person-days in daily and person-weeks in weekly. Excluded time is unmatched exposed time.",
    sources,
    sections,
    trials: trials.map((c) => ({ ...c, rows: c.rows.map((r) => ({ ...r, ratio: trialRate(r) })) })),
    daily: exactData,
    weekly: weekData,
  };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(info)], { type: "application/json" }));
  a.download = "Day-zero-mortality.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
