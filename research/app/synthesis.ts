import { z } from "zod";
import { reviewCase } from "./contract";
import { summary } from "./corpus";

const key = z
  .string()
  .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/)
  .max(100);
const sha = z.hash("sha256");
const text = z.string();
const count = z.int().nonnegative();
const positive = z.int().positive();
const measure = z.enum(["rr", "rd", "reported"]);
const settings = z.strictObject({
  metric: measure,
  model: z.enum(["common", "random"]),
  primary: z.boolean(),
  omit: z.array(key).max(500),
});
const level = z.enum(["high", "moderate", "low", "very_low"]);
const rating = z.strictObject({
  reviewer: text.trim().min(1).max(100),
  rationale: text.trim().min(1).max(2500),
  level,
  domains: z
    .array(
      z.strictObject({
        id: z.enum(["bias", "inconsistency", "indirectness", "imprecision", "publication"]),
        concern: z.enum(["none", "serious", "very_serious", "unclear"]),
        reason: text.trim().min(1).max(800),
      }),
    )
    .length(5),
});
const entry = rating.extend({ uid: sha, id: positive, created: text });
const reference = z.strictObject({
  id: text.regex(/^[1-9][0-9]{0,8}$/),
  revision: positive,
  fingerprint: sha,
  nct: text.regex(/^NCT[0-9]{8}$/),
  registry: positive,
  trial_hash: sha,
});
const candidate = reference.extend({ title: text, coverage: text });
export const available = z.object({ sources: z.array(candidate) });
export const created = z.object({ claim: key, uid: sha });
const short = text.trim().min(1).max(100);
const statement = text.trim().min(1).max(500);
const arm = positive.max(100000000);
const question = z.strictObject({
  label: short,
  topic: short,
  reviewer: short,
  question: statement,
  population: statement,
  outcome: statement,
  horizon: text.trim().min(1).max(180),
  direction: z.enum(["lower", "higher"]),
  rationale: text.trim().min(1).max(1500),
  confirmed: z.literal(true),
  studies: z
    .array(
      reference.extend({
        name: short,
        comparator: text.trim().min(1).max(180),
        role: z.enum(["primary", "secondary"]),
        locator: statement,
        treatment_n: arm,
        treatment_events: arm,
        control_n: arm,
        control_events: arm,
      }),
    )
    .min(2)
    .max(12),
});
export type Candidate = z.infer<typeof candidate>;
export type QuestionInput = z.infer<typeof question>;
export const command = z.discriminatedUnion("action", [
  z.strictObject({ action: z.literal("sources") }),
  z.strictObject({ action: z.literal("create"), question }),
  z.strictObject({ action: z.literal("view"), claim: key, uid: sha.optional() }),
  z.strictObject({ action: z.literal("download"), claim: key, uid: sha }),
  z.strictObject({ action: z.literal("run"), claim: key, basis: sha, settings }),
  z.strictObject({ action: z.literal("rate"), claim: key, uid: sha, rating }),
]);
const estimate = z.object({ estimate: z.number(), low: z.number(), high: z.number(), se: z.number() });
const calculation = z.object({
  included: z.array(key),
  counts: z.array(
    z.object({
      id: key,
      treatment_n: positive,
      control_n: positive,
      control_events: count,
      treatment_events: count,
    }),
  ),
  effects: z.array(estimate.extend({ id: key, weight: z.number() })),
  skipped: z.array(z.object({ id: key, reason: text })),
  pooled: estimate.extend({ q: z.number(), df: positive, i2: z.number(), tau2: z.number() }).nullable(),
});
const study = z.object({
  // PubMed citations can give a year, a year and month, or no publication date.
  case: reviewCase.extend({
    sources: z.array(reviewCase.shape.sources.element.extend({ published_on: text })).min(1),
  }),
  result_id: key.nullable(),
  family: key.nullable(),
  local: z.array(
    summary.pick({
      id: true,
      revision: true,
      status: true,
      fingerprint: true,
      doi: true,
      coverage: true,
    }),
  ),
  blocked: text,
  reason: text,
});
const report = calculation.extend({
  schema: z.literal("covid-lens/synthesis-v1"),
  version: text,
  input_sha256: sha,
  basis: sha,
  claim: reviewCase.shape.claim,
  studies: z.array(study),
  direction: z.enum(["lower", "higher", "neutral"]),
  binary: z.boolean(),
  manual: question.optional(),
  label: text,
  topic: text,
  scope: text,
  settings,
  sensitivity: z.array(calculation.extend({ label: text, settings: settings.nullable() })),
});
export const download = z.object({ uid: sha, report, ratings: z.array(entry) });
export const synthesisView = download.extend({
  saved: z.boolean(),
  stale: z.boolean(),
  questions: z.array(z.object({ id: key, label: text, topic: text, count })),
  history: z.array(
    z.object({ uid: sha, saved: text, settings, studies: count, level: level.nullable() }),
  ),
});
export type Rating = z.infer<typeof entry>;
export type RatingInput = z.infer<typeof rating>;
export type Options = z.infer<typeof settings>;
export type Evidence = z.infer<typeof report>;
export type Study = z.infer<typeof study>;
export type SynthesisView = z.infer<typeof synthesisView>;
export type Command = z.infer<typeof command>;
