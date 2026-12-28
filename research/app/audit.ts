import { z } from "zod";
import { id, revision, summary, detail } from "./corpus";

const sha = z.hash("sha256");
const text = z.string();
const count = z.int().nonnegative();
const position = z.int().positive();
export const auditCommand = z.discriminatedUnion("action", [
  z.strictObject({ action: z.literal("index") }),
  z.strictObject({ action: z.literal("view"), id, revision, uid: sha.optional() }),
  z.strictObject({ action: z.literal("run"), id, revision }),
]);
const stats = z.object({
  id,
  revision,
  version: text,
  created: text,
  pubbug_revision: z.string().regex(/^[\da-f]{40}$/),
  replays: count,
  inconclusive: count,
  limited: z.boolean(),
  matched: count,
  review: count,
  unassessed: count,
});
export const saved = stats.extend({ uid: sha });
const check = z.object({
  table: position,
  row: position,
  column: position,
  row_label: text,
  column_label: text,
  raw: text,
  context: z.array(z.object({ row: position, column: position, text })),
  state: z.enum(["review", "matched", "unassessed"]),
  rule: z.enum(["percentage", "p_value", "interval"]),
  reason: text,
  reported: text.nullable(),
  computed: text.nullable(),
  basis: z.enum(["inline", "adjacent", "column", "row", "unknown"]).nullable(),
  numerator: count.nullable(),
  denominator: count.nullable(),
  proof: z
    .object({
      method: z.literal("percent"),
      inputs: z.tuple([count, position]),
      reported: text,
      operator: z.literal("="),
    })
    .nullable(),
  pubbug: z
    .object({
      result: text,
      formula: text,
      mismatch: z.boolean(),
      inconclusive: z.boolean(),
      error: text,
    })
    .nullable(),
});
const report = z.object({
  schema: z.literal("covid-lens/numerical-v1"),
  summary: stats,
  pubbug_sha256: sha,
  source: summary,
  assets: detail.shape.assets,
  extractor: text,
  warnings: z.array(text),
  tables: z.array(z.object({ label: text, caption: text, locator: text })),
  checks: z.array(check),
});
export const auditIndex = z.object({
  items: z.array(summary.extend({ audit: saved.nullable() })),
  version: text,
});
export const auditView = z.object({
  uid: sha.nullable(),
  report: report.nullable(),
  history: z.array(saved),
  source: summary,
  latest: summary,
});
export type AuditIndex = z.infer<typeof auditIndex>;
export type AuditView = z.infer<typeof auditView>;
export type AuditReport = z.infer<typeof report>;
export type Check = z.infer<typeof check>;
