import { z } from "zod";

const text = z.string().min(1);
const count = z.number().int().nonnegative();
const number = z.number().nullable();
const source = z.object({
  id: text,
  title: text,
  venue: text,
  doi: text.nullable(),
  kind: text,
  status: text,
  published_on: z.iso.date(),
  url: z.url({ protocol: /^https$/ }),
  coverage: text,
  supersedes_id: text.nullable(),
  notice_for_id: text.nullable(),
  role: text,
});
const result = z.object({
  id: text,
  comparison_id: text,
  document_id: text,
  locator: text,
  cutoff: z.iso.date().nullable(),
  treatment_n: count,
  control_n: count,
  randomized_treatment_n: count.nullable(),
  randomized_control_n: count.nullable(),
  treatment_events: count.nullable(),
  control_events: count.nullable(),
  treatment_pct: number,
  control_pct: number,
  measure: z.enum(["hazard_ratio", "rate_ratio", "odds_ratio", "risk_difference", "risk_ratio", "none"]),
  estimate: number,
  low: number,
  high: number,
  interval: z.enum(["credible", "confidence"]).nullable(),
  notes: text,
  checks: z.array(
    z.object({
      arm: z.enum(["treatment", "control"]),
      computed: number,
      state: z.enum(["matched", "review", "unassessed"]),
    }),
  ),
});
export const reviewCase = z.object({
  id: text,
  comparison_id: text,
  title: text,
  summary: text,
  explanation: text,
  rule: text,
  state: z.enum(["corrected", "review", "excluded", "outside_scope", "unassessed", "clear"]),
  study: z.object({
    id: text,
    name: text,
    registry_id: text.nullable(),
    design: text,
    intervention: text,
    comparator: text,
    population: text,
  }),
  claim: z.object({ id: text, question: text, population: text, outcome: text, horizon: text }),
  comparison: z.object({ id: text, study_id: text, claim_id: text, label: text, endpoint_role: text }),
  sources: z.array(source).min(1),
  results: z.array(result),
  evidence: z.array(z.object({ document_id: text, locator: text, detail: text })).min(1),
});
export const contract = z.object({
  schema: z.literal("covid-lens/review-v1"),
  ruleset: text,
  input_sha256: z.hash("sha256"),
  methods: z.array(z.object({ id: text, name: text, description: text })),
  cases: z.array(reviewCase).min(1),
});
export type Report = z.infer<typeof contract>;
export type Case = z.infer<typeof reviewCase>;
export type Result = z.infer<typeof result>;
export type Source = z.infer<typeof source>;
