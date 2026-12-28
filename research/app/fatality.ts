import hospital from "../data/fatality/hospital.json";
import germany from "../data/fatality/germany.json";
import ages from "../data/fatality/age.json";
import denmark from "../data/fatality/denmark.json";
import conditions from "../data/fatality/conditions.json";
import certificates from "../data/fatality/certificates.json";
import manifest from "../data/fatality/manifest.json";

export type Ref = { id: string; at: string; page?: number };
export type Source = {
  id: string;
  file: string;
  url: string;
  title: string;
  issuer: string;
  date: string;
};
export type Row = {
  age: string;
  sex: string;
  condition: string;
  date?: string;
  value: number | null;
  low: number | null;
  high: number | null;
  deaths: number | null;
  base: number | null;
  at: string;
  note?: string;
  reported?: number;
  recalculated?: number;
};
export type Series = {
  id: string;
  title: string;
  study: string;
  country: string;
  period: string;
  population: string;
  numerator: string;
  denominator: string;
  measure: string;
  unit: string;
  interval: string;
  method: string;
  limitations: string;
  refs: Ref[];
  rows: Row[];
};
export type Finding = {
  id: string;
  title: string;
  summary: string;
  evidence: string;
  interpretation: string;
  limitations: string;
  seriesIds: string[];
  refs: Ref[];
};
type Collection = { sources: Source[]; series: Series[]; findings: Finding[] };
const collections: Collection[] = [ages, denmark, conditions, certificates, germany, hospital];
export const sources = collections.flatMap((d) => d.sources);
export const series = collections.flatMap((d) => d.series);
export const findings = collections.flatMap((d) => d.findings);
export const total = series.reduce((n, s) => n + s.rows.length, 0);
const files = new Map(sources.map((s) => [s.id, s]));
const byId = new Map(series.map((s) => [s.id, s]));
export function lookup(id: string): Series {
  return byId.get(id)!;
}
export function source(id: string): Source {
  return files.get(id)!;
}
export function refUrl(r: Ref) {
  const s = source(r.id);
  return s.url + (s.file.endsWith(".pdf") && r.page ? "#page=" + r.page : "");
}
export const archive = manifest as {
  id: string;
  file: string;
  url: string;
  sha256: string;
  bytes: number;
}[];
export function downloadEvidence() {
  const info = {
    title: "COVID-19 mortality by age and health history",
    edition: "2026-12-28",
    scope:
      "Selected historical estimates through March 2024. No pooled or individual risk. Percent values are on the 0–100 scale. Missing, suppressed and undefined estimates remain null. See each row's note for bounds and exceptions. Multiple series can reuse the same deaths.",
    sources,
    series,
    findings,
    manifest: archive,
  };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(info, null, 2)], { type: "application/json" }));
  a.download = "COVID-mortality.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export function num(v: number | null, digits = 4) {
  return v == null ? "—" : v.toLocaleString("en-US", { maximumSignificantDigits: digits });
}
export function count(v: number | null) {
  return v == null ? "—" : v.toLocaleString("en-US", { maximumFractionDigits: 0 });
}
export function unit(s: Series) {
  return s.unit === "%" ? "%" : s.unit === "ratio" ? "" : " " + s.unit;
}
export function fmt(r: Row, s: Series) {
  if (r.value == null) return "—";
  return num(r.value, s.id === "age-global" ? 6 : 4) + unit(s);
}
export function interval(r: Row, s: Series) {
  if (r.high == null) return "—";
  return (r.low == null ? "Upper limit " + num(r.high) : num(r.low) + "–" + num(r.high)) + unit(s);
}
export function unique(rows: Row[], key: "sex" | "age" | "condition") {
  return Array.from(new Set(rows.map((r) => r[key])));
}
export function million(r: Row) {
  return r.value == null ? "—" : num(r.value * 10000, r.value >= 1 ? 6 : 4);
}
