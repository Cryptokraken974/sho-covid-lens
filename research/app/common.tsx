import { ArrowUpRight, CircleCheck, CircleDashed, CircleOff, CircleAlert, Ban } from "lucide-react";
import type { Case, Source } from "./contract";

export const statuses = {
  corrected: { label: "Corrected", icon: CircleCheck },
  review: { label: "Needs review", icon: CircleAlert },
  outside_scope: { label: "Out of scope", icon: CircleOff },
  excluded: { label: "Excluded", icon: Ban },
  unassessed: { label: "Unassessed", icon: CircleDashed },
  clear: { label: "Clear", icon: CircleCheck },
};

export function Status({ state }: { state: Case["state"] }) {
  const { label, icon: Icon } = statuses[state];
  return (
    <span className={"status " + state}>
      <Icon size={13} />
      {label}
    </span>
  );
}
export function displayDate(iso: string) {
  return new Date(iso).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}
export function num(value: number) {
  return value.toLocaleString("en-US");
}
export function percentage(events: number, total: number) {
  const pct = (events / total) * 100;
  if (pct > 0 && pct < 0.01) return "<0.01%";
  if (pct > 99.99 && pct < 100) return ">99.99%";
  return pct.toLocaleString("en-US", { maximumFractionDigits: 2 }) + "%";
}

export function human(value: string) {
  return value[0].toUpperCase() + value.slice(1).replaceAll("_", " ");
}
export function version(doc: Source) {
  if (doc.kind === "preprint") return "Preprint";
  if (doc.status === "corrected") return "Corrected";
  if (doc.status === "superseded") return "Original";
  return doc.supersedes_id ? "Final report" : human(doc.kind);
}
export function External({ url, children }: { url: string; children: React.ReactNode }) {
  return (
    <a className="external" target="_blank" rel="noopener noreferrer" href={url}>
      {children} <ArrowUpRight size={14} />
    </a>
  );
}
