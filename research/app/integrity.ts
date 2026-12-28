import { z } from "zod";
import { summary, revision } from "./corpus";
import { saved } from "./audit";
import { entry, review, finding, note, protocolIndex } from "./protocol";

const text = z.string(),
  sha = z.hash("sha256"),
  count = z.int().nonnegative();
const pair = { pmid: text.regex(/^[1-9][0-9]{0,8}$/), nct: text.regex(/^NCT[0-9]{8}$/) };
const code = text.regex(/^[a-z][a-z0-9-]{0,60}$/);
export const command = z.discriminatedUnion("action", [
  z.strictObject({ action: z.literal("index") }),
  z.strictObject({
    action: z.literal("view"),
    ...pair,
    uid: sha.optional(),
    comparison: sha.optional(),
  }),
  z.strictObject({ action: z.literal("download"), ...pair, uid: sha }),
  z.strictObject({
    action: z.literal("run"),
    ...pair,
    basis: sha,
    ai: z.boolean(),
    comparison: sha.optional(),
  }),
  z.strictObject({
    action: z.literal("decide"),
    ...pair,
    uid: sha,
    code,
    decision: note.shape.decision,
    reviewer: text.trim().min(1).max(100),
    rationale: text.trim().min(1).max(3000),
  }),
]);
const history = z.object({
  uid: sha,
  comparison: sha,
  created: text,
  version: text,
  model: text.nullable(),
  article: revision,
  registry: revision,
});
export const integrityIndex = z.object({
  version: text,
  model: text,
  items: z.array(entry.extend({ screen: history.nullable() })),
  missing: protocolIndex.shape.missing,
  extra: z.array(summary.extend({ audit: saved.nullable() })),
});
const plan = z.object({ filename: text, page: z.int().positive(), text });
const check = finding.extend({
  code,
  role: text,
  listed: z.boolean(),
  topic: z.union([finding.shape.topic, z.literal("registration"), z.literal("allocation")]),
  plans: z.array(plan),
});
const lead = z.object({
  code,
  plan: count,
  paper: count,
  planned: z.enum(["masked", "access", "exception", "unknown"]),
  reported: z.enum(["masked", "aware", "exception", "unknown"]),
  timing: z.enum(["before_outcome", "after_assessment", "unclear"]),
  attention: z.boolean(),
});
const ai = z.object({
  version: text,
  model: text,
  digest: sha,
  prompt_sha256: sha,
  inputs: z.object({ paper: finding.shape.publication, plan: z.array(plan) }),
  leads: z.array(lead).length(5),
  discarded: count,
});
const report = z.object({
  schema: z.literal("covid-lens/integrity-v1"),
  version: text,
  comparison: sha,
  source: review,
  checks: z.array(check),
  ai: ai.nullable(),
  numerical: saved.nullable(),
});
const decisions = z.array(note.omit({ position: true }).extend({ code }));
export const download = z.object({ report, uid: sha, decisions });
export const integrityView = z.object({
  report,
  uid: sha.nullable(),
  stale: z.boolean(),
  history: z.array(history),
  decisions,
});
export type IntegrityIndex = z.infer<typeof integrityIndex>;
export type IntegrityView = z.infer<typeof integrityView>;
export type Check = z.infer<typeof check>;
export type Command = z.infer<typeof command>;
