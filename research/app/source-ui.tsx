import { FileText, BookOpen, Database } from "lucide-react";
import { External, human } from "./common";
import type { Summary } from "./corpus";
export const labels = {
  full_text: "Full text",
  abstract: "Abstract",
  metadata: "Metadata",
  registry: "Registry",
};
export function Terms() {
  return (
    <div className="terms">
      Source terms · <External url="https://www.ncbi.nlm.nih.gov/home/about/policies/">NCBI</External>{" "}
      &nbsp; <External url="https://clinicaltrials.gov/terms-conditions">ClinicalTrials.gov</External>
    </div>
  );
}
export function Flags({ value }: { value: Summary["status"] }) {
  if (value === "indexed" || value === "registry") return null;
  return <span className={"flag " + value}>{value === "updated" ? "Update linked" : human(value)}</span>;
}
export function Coverage({ item }: { item: Summary }) {
  const Icon =
    item.coverage === "registry" ? Database : item.coverage === "full_text" ? BookOpen : FileText;
  return (
    <span className={"coverage " + item.coverage}>
      <Icon size={15} />
      {labels[item.coverage]}
    </span>
  );
}
