import { z } from "zod";
import { summary, revision, detail } from "./corpus";
const text = z.string(),
  sha = z.hash("sha256"),
  count = z.int().nonnegative(),
  positive = z.int().positive();
const pmid = text.regex(/^[1-9][0-9]{0,8}$/);
const decision = z.enum(["confirm", "dismiss", "defer"]);
export const command = z.discriminatedUnion("action", [
  z.strictObject({ action: z.literal("view"), uid: sha.optional() }),
  z.strictObject({ action: z.literal("image"), hash: sha }),
  z.strictObject({ action: z.literal("download"), uid: sha }),
  z.strictObject({
    action: z.literal("collect"),
    id: pmid,
    revision,
    filename: text.regex(/^[a-zA-Z0-9][a-zA-Z0-9_().-]{0,156}\.(?:png|jpe?g)$/i),
  }),
  z.strictObject({ action: z.literal("run"), basis: sha, ai: z.boolean() }),
  z.strictObject({
    action: z.literal("decide"),
    uid: sha,
    finding: sha,
    decision,
    reviewer: text.trim().min(1).max(100),
    rationale: text.trim().min(1).max(3000),
  }),
]);
export const picture = z.object({ mime: z.enum(["image/png", "image/jpeg"]), data: z.base64() });
const source = { id: pmid, revision };
const evidence = z.object({
  ...source,
  locator: text,
  text,
  image: sha.optional(),
  box: z.object({ x: count, y: count, width: positive, height: positive }).optional(),
  sourceWidth: positive.optional(),
  sourceHeight: positive.optional(),
});
const media = z.object({
  ...source,
  label: text,
  caption: text,
  filename: text,
  url: z.union([z.literal(""), z.url({ protocol: /^https$/ })]),
  hash: z.union([sha, z.literal("")]),
  captured: text,
  size: count,
});
const manifest = z.object({
  papers: z.array(summary.extend({ assets: detail.shape.assets, warnings: z.array(text) })),
  media: z.array(media),
  omitted: count,
  version: text,
  calculator: text,
  calculator_hash: sha,
});
const set = z.object({ checked: count, limited: z.boolean() });
const coverage = z.object({
  arithmetic: set.extend({ unassessed: count, replays: count, failed: count }),
  coherence: set,
  reuse: set,
  identifiers: set,
  figures: set.extend({ scanned: count, decoder: text }),
});
const finding = z.object({
  topic: z.enum(["arithmetic", "coherence", "reuse", "figures"]),
  key: sha,
  rule: text,
  state: z.enum(["review", "context"]),
  title: text,
  summary: text,
  detail: text,
  evidence: z.array(evidence),
});
const ai = z.object({
  model: text,
  digest: sha,
  prompt_sha256: sha,
  entries: z.array(
    z.object({ name: text, finding: sha, question: text, passages: z.array(evidence), choice: count }),
  ),
});
const report = z.object({
  schema: z.literal("covid-lens/forensics-v1"),
  basis: sha,
  manifest,
  coverage,
  findings: z.array(finding),
  ai: ai.nullable(),
});
const decisions = z.array(
  z.object({
    id: positive,
    uid: sha,
    finding: sha,
    decision,
    reviewer: text,
    rationale: text,
    created: text,
  }),
);
export const download = z.object({ report, uid: sha, decisions });
export const forensicView = z.object({
  report: report.nullable(),
  manifest,
  uid: sha.nullable(),
  basis: sha,
  stale: z.boolean(),
  history: z.array(z.object({ uid: sha, basis: sha, created: text, model: text.nullable() })),
  decisions,
});
export type ForensicView = z.infer<typeof forensicView>;
export type Finding = z.infer<typeof finding>;
export type Reference = z.infer<typeof evidence>;
export type Media = z.infer<typeof media>;
export type Command = z.infer<typeof command>;
