import review from "../data/comparison/review.json";
import early from "../data/comparison/early.json";
import korea from "../data/comparison/korea.json";
import named from "../data/comparison/named.json";
import manifest from "../data/comparison/manifest.json";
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
  prior: string;
  health: string;
  product: string;
  dose: string;
  window: string;
  group?: string;
  controlBase?: number | null;
  controlEvents?: number | null;
  date?: string;
  value: number | null;
  low: number | null;
  high: number | null;
  events: number | null;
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
  outcome: string;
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
const collections: Collection[] = [review, early, korea, named];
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
    title: "COVID-19 mortality and vaccine risks",
    edition: "2026-12-28",
    scope:
      "Selected historical studies. Risk windows, comparators and populations are source-specific. No pooled or individual risk. Percent values are on the 0–100 scale. Missing, suppressed and undefined estimates remain null. See each row's note for bounds and exceptions. Multiple series can reuse the same deaths.",
    sources,
    series,
    findings,
    manifest: archive,
  };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(info, null, 2)], { type: "application/json" }));
  a.download = "COVID-vaccine-comparison.json";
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
  return num(r.value) + unit(s);
}
export function interval(r: Row, s: Series) {
  if (r.high == null) return "—";
  return (
    (r.low == null
      ? "Upper limit " + num(r.high)
      : num(r.low) + (r.low < 0 ? " to " : "–") + num(r.high)) + unit(s)
  );
}
