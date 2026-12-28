import { z } from "zod";
import { reviewCase } from "./contract";
import { summary } from "./corpus";

const key = z
  .string()
  .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/)
  .max(100);
const day = z.iso.date();
const sha = z.hash("sha256");
const text = z.string().trim().min(1);
const url = z.url({ protocol: /^https$/ }).max(1000);
const reviewer = text.max(90);
const statementInput = z.strictObject({
  institution: text.max(90),
  date: day,
  kind: z.enum(["recommendation", "regulatory", "trial", "statement"]),
  title: text.max(130),
  summary: text.max(1200),
  scope: text.max(600),
  url,
  locator: text.max(350),
  claims: z.array(key).min(1).max(100),
  previous: key.nullable(),
  reviewer,
  confirmed: z.literal(true),
});
const statement = statementInput
  .omit({ confirmed: true })
  .extend({ reviewer: reviewer.nullable(), id: key, series: key });
const appraisalInput = z.strictObject({
  reviewer,
  fit: z.enum(["supports", "challenges", "mixed", "insufficient", "different_scope"]),
  strength: z.enum(["high", "moderate", "low", "very_low", "unassessed"]),
  reason: text.max(1400),
  counterpoint: text.max(1000),
  sources: z.array(key).max(100),
});
const appraisal = appraisalInput.extend({
  id: z.int().positive(),
  created: text,
  statement: key,
  uid: sha,
});
const publication = z.strictObject({
  source: key,
  fingerprint: sha,
  url,
  locator: text.max(350),
  date: day,
  reviewer,
  confirmed: z.literal(true),
});
const point = { claim: key, as_of: day, basis: sha };
export const command = z.discriminatedUnion("action", [
  z.strictObject({ action: z.literal("view"), claim: key, as_of: day.optional(), uid: sha.optional() }),
  z.strictObject({ action: z.literal("download"), claim: key, uid: sha }),
  z.strictObject({ action: z.literal("save"), ...point }),
  z.strictObject({ action: z.literal("add"), claim: key, statement: statementInput }),
  z.strictObject({ action: z.literal("date"), claim: key, publication }),
  z.strictObject({ action: z.literal("appraise"), ...point, statement: key, appraisal: appraisalInput }),
]);
const record = z.object({
  id: key,
  case_id: key,
  study: text,
  design: text,
  role: text,
  registry_id: text.nullable(),
  date: day,
  kind: z.enum([
    "announcement",
    "article",
    "preprint",
    "correction",
    "retraction",
    "concern",
    "erratum",
  ]),
  title: text,
  venue: text,
  url,
  date_url: url,
  locator: text,
  note: text,
  replaces: key.nullable(),
  applies_to: key.nullable(),
  result: reviewCase.shape.results.element.nullable(),
  pin: summary
    .pick({ id: true, revision: true, doi: true, status: true, coverage: true, fingerprint: true })
    .nullable(),
});
const claim = reviewCase.shape.claim.extend({ topic: text, label: text });
const report = z.object({
  schema: z.literal("covid-lens/timeline-v1"),
  version: text,
  claim,
  as_of: day,
  records: z.array(record),
  active: z.array(key),
  statements: z.array(statement),
});
export const download = z.object({ uid: sha, report, appraisals: z.array(appraisal) });
export const timelineView = download.extend({
  saved: z.boolean(),
  stale: z.boolean(),
  today: day,
  claims: z.array(claim),
  all_statements: z.array(statement),
  later: z.array(record),
  undated: z.array(
    z.object({
      id: key,
      title: text,
      revision: z.int().nullable(),
      fingerprint: sha.nullable(),
      reason: text,
      can_date: z.boolean(),
    }),
  ),
  history: z.array(z.object({ uid: sha, as_of: day, saved: text, appraisals: z.array(appraisal) })),
});
export const added = z.object({ id: key, date: day });
export type TimelineView = z.infer<typeof timelineView>;
export type Statement = z.infer<typeof statement>;
export type TimelineRecord = z.infer<typeof record>;
export type StatementInput = z.infer<typeof statementInput>;
export type AppraisalInput = z.infer<typeof appraisalInput>;
export type Publication = z.infer<typeof publication>;
export type Command = z.infer<typeof command>;
