import az from "../data/dossiers/az.json";
import moderna from "../data/dossiers/moderna.json";
import pfizer from "../data/dossiers/pfizer.json";
import additional from "../data/dossiers/registry.json";
import audit from "../data/dossiers/scan.json";
import aggregates from "../data/dossiers/aggregates.json";
import micro from "../data/dossiers/micro.json";

export const sponsors = { pfizer: "Pfizer / BioNTech", moderna: "Moderna", az: "AstraZeneca" };
export type Company = keyof typeof sponsors;
export const states = {
  issue: "Documented issue",
  question: "Open question",
  explained: "Context found",
  verified: "Check passed",
};
export type Result = keyof typeof states;
export type Finding = {
  id: string;
  area: string;
  state: Result;
  title: string;
  summary: string;
  evidence: string;
  interpretation: string;
  next: string;
  refs: { id: string; at: string; page?: number }[];
  calc?: { type: "risk" | "rate"; cases: number[]; base: number[]; reported: number };
};
export type RecordFile = {
  id: string;
  title: string;
  url: string;
  date: string;
  issuer: string;
  file: string;
  company: Company | "shared";
  sha256: string;
  bytes: number;
  pages?: number;
  archiveUrl?: string;
  member?: string;
};
export type Scan = {
  sha256: string;
  bytes: number;
  pages?: number;
  screened?: number;
  fractions?: {
    total: number;
    positive: number;
    flags: { page: number; n: number; d: number; computed: number; reported: string }[];
  };
  registry?: {
    flags: unknown[];
    stats: { rows: number; positive: number; missing?: number };
    intervals: number;
    flow: {
      period: string;
      group: string;
      label: string;
      counts: number[];
      reasons: Record<string, number | undefined>;
      balanced: boolean;
    }[];
  };
};
export const scans: Record<string, Scan> = audit.files;
export const company = (f: Finding) => f.id.split("-")[0] as Company;
const collection = [pfizer, moderna, az, additional, micro];
const first = [
  "pfizer-eu-deaths",
  "moderna-teen",
  "az-interim",
  "pfizer-crossover",
  "moderna-attended",
  "az-first-dose",
  "pfizer-episode",
  "moderna-safety-data",
  "az-hospital",
  "pfizer-record-timing",
  "pfizer-imbalance",
  "pfizer-open",
  "moderna-analysis-timing",
  "az-duplicate",
  "pfizer-oversight",
  "moderna-allocation",
  "az-tts",
];
export const findings = collection
  .flatMap((f): Finding[] => f.findings as Finding[])
  .sort(
    (a, b) =>
      (first.includes(a.id) ? first.indexOf(a.id) : 999) -
      (first.includes(b.id) ? first.indexOf(b.id) : 999),
  );
export const sources = collection
  .flatMap((x) => x.sources as RecordFile[])
  .map((item) => {
    const s = scans[item.file];
    return {
      ...item,
      company: item.company ?? (item.id.split("-")[0] as Company),
      ...(s && { sha256: s.sha256, bytes: s.bytes, pages: s.pages }),
    };
  })
  .sort((a, b) => a.date.localeCompare(b.date));
export const lookup = Object.fromEntries(sources.map((s) => [s.id, s]));
export const byFile = Object.fromEntries(sources.map((s) => [s.file, s]));
export const rasters = audit.rasters;
export const docCount = Object.keys(scans).length;
export const pages = Object.values(scans).reduce((a, s) => a + (s.pages ?? 0), 0);
export const sensitive = micro.sources.length;
export const snapshot = "27 December 2026";
export const fmt = (n: number) => n.toLocaleString("en-US", { maximumFractionDigits: 4 });
export const replay = (f: Finding) => {
  const a = f.calc!;
  return 100 * (1 - a.cases[0] / a.base[0] / (a.cases[1] / a.base[1]));
};
export const reportJSON = { snapshot, sources, findings, audit, aggregates };
