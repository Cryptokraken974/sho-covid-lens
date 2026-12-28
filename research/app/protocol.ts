import { z } from "zod";
import { summary, revision, detail } from "./corpus";

const text = z.string(),
  sha = z.hash("sha256"),
  pmid = text.regex(/^[1-9][0-9]{0,8}$/),
  nct = text.regex(/^NCT[0-9]{8}$/);
const token = z.union([sha, text.regex(/^v[1-9][0-9]{0,8}$/)]);
const integer = z.int().positive();
const decision = z.enum(["confirm", "dismiss", "defer"]);
const attachment = {
  nct,
  registry: revision,
  filename: text.regex(/^(?:Prot|SAP|Prot_SAP)_[0-9]{3}\.pdf$/),
};
export const command = z.discriminatedUnion("action", [
  z.strictObject({ action: z.literal("index") }),
  z.strictObject({ action: z.literal("view"), pmid, nct, uid: sha.optional() }),
  z.strictObject({
    action: z.literal("save"),
    pmid,
    nct,
    article: revision,
    registry: revision,
    selection: token,
    baseline: z.union([token, z.literal("")]),
  }),
  z.strictObject({
    action: z.literal("decide"),
    pmid,
    nct,
    uid: sha,
    position: integer,
    decision,
    reviewer: text.trim().min(1).max(100),
    rationale: text.trim().min(1).max(3000),
  }),
  z.strictObject({ action: z.literal("history"), nct, data: z.base64().min(4).max(5592408) }),
  z.strictObject({ action: z.literal("file"), nct, digest: sha }),
  z.strictObject({ action: z.literal("collect"), ...attachment }),
  z.strictObject({ action: z.literal("pdf"), ...attachment }),
  z.strictObject({ action: z.literal("pages"), ...attachment }),
]);
const saved = z.object({ uid: sha, pmid, nct, article: revision, registry: revision, saved: text });
export const entry = z.object({ paper: summary, trial: summary, link: text, saved: saved.nullable() });
export const protocolIndex = z.object({
  items: z.array(entry),
  missing: z.array(z.object({ paper: summary, nct })),
  sources: z.int(),
  trials: z.int(),
  version: text,
});
const topic = z.enum(["outcome", "masking", "exclusions", "population"]);
const excerpt = z.object({ locator: text, text });
export const finding = z.object({
  topic,
  title: text,
  state: z.enum(["aligned", "review", "unclear", "documented"]),
  summary: text,
  detail: text,
  publication: z.array(excerpt),
  registry: z.array(excerpt),
});
const edition = z.object({ token, posted: text, submitted: text, hash: sha });
const measure = z.object({ role: text, measure: text, time: text, description: text, locator: text });
const doc = z.object({
  filename: text,
  label: text,
  date: text,
  uploaded: text,
  bytes: z.int(),
  url: z.url({ protocol: /^https$/ }),
  saved: z
    .object({
      hash: sha,
      text_hash: sha,
      captured: text,
      extractor: text,
      pages: integer,
      readable: z.int(),
      versions: z
        .array(z.object({ page: integer, version: text, date: z.iso.date(), endpoint: text }))
        .optional(),
      passages: z.array(
        z.object({ topic: z.union([topic, z.literal("changes")]), page: integer, text }),
      ),
    })
    .nullable(),
});
export const review = z.object({
  schema: z.literal("covid-lens/protocol-v1"),
  version: text,
  paper: summary,
  trial: summary,
  link: text,
  assets: detail.shape.assets,
  selected: edition,
  baseline: edition.nullable(),
  differences: z.array(z.object({ field: text, before: measure.nullable(), after: measure.nullable() })),
  registered: z.array(measure),
  checks: z.array(finding),
  plans: z.array(doc),
  first_posted: text,
  started: text,
  completed: text,
});
export const note = z.object({
  uid: sha,
  id: integer,
  position: integer,
  decision,
  reviewer: text,
  rationale: text,
  created: text,
});
export const protocolView = z.object({
  uid: sha.nullable(),
  report: review.nullable(),
  runs: z.array(saved),
  decisions: z.array(note),
  editions: z.array(edition),
  articles: z.array(summary),
  trial: summary,
  available: z.array(doc),
});
export const pageText = z.object({ hash: sha, pages: z.array(text) });
export type ProtocolIndex = z.infer<typeof protocolIndex>;
export type ProtocolView = z.infer<typeof protocolView>;
export type Review = z.infer<typeof review>;
export type Edition = z.infer<typeof edition>;
export type Plan = z.infer<typeof doc>;
export type Finding = z.infer<typeof finding>;
export type Decision = z.infer<typeof decision>;
export type Command = z.infer<typeof command>;
