import { z } from "zod";

export const id = z.string().regex(/^(?:[1-9][0-9]{0,8}|NCT[0-9]{8})$/);
const secure = z.url({ protocol: /^https$/ });
const text = z.string();
const count = z.int().nonnegative();
export const revision = z.int().positive().max(2147483647);
const kind = z.enum(["citation", "article", "registry"]);

export const command = z.discriminatedUnion("action", [
  z.object({ action: z.literal("list") }),
  z.object({
    action: z.literal("search"),
    query: text.trim().min(1).max(500),
    page: z.int().min(1).max(1000).default(1),
  }),
  z.object({ action: z.literal("import"), id }),
  z.object({ action: z.literal("read"), id, revision: revision.optional() }),
  z.object({ action: z.literal("raw"), id, revision, kind }),
]);

const fields = z.object({
  id,
  title: text,
  authors: text,
  venue: text,
  published: text,
  doi: text,
  pmcid: text,
  url: secure,
  status: z.enum(["indexed", "updated", "retracted", "retraction", "correction", "registry"]),
});
const reference = z.object({ id, relation: text });
const meta = fields.extend({ abstract: text, related: z.array(reference) });
export const summary = fields.extend({
  coverage: z.enum(["registry", "metadata", "abstract", "full_text"]),
  section_count: count,
  table_count: count,
  revision,
  captured: text,
  checked: text,
  fingerprint: z.hash("sha256"),
});
export const detail = summary.extend({
  abstract: text,
  article_abstract: text,
  related: z.array(reference),
  license: text,
  extractor: text,
  sections: z.array(z.object({ heading: text, locator: text, text })),
  tables: z.array(z.object({ label: text, caption: text, locator: text, rows: z.array(z.array(text)) })),
  supplements: z.array(text),
  warnings: z.array(text),
  history: z.array(summary).min(1),
  assets: z.array(z.object({ kind, url: secure, hash: z.hash("sha256"), bytes: count })),
});
export const responses = {
  list: z.object({ items: z.array(summary) }),
  search: z.object({ items: z.array(meta), total: count }),
  import: z.object({ item: detail, changed: z.boolean() }),
  read: detail,
  raw: z.object({ bytes: text }),
};
export type Citation = z.infer<typeof meta>;
export type Summary = z.infer<typeof summary>;
export type DocumentRecord = z.infer<typeof detail>;
export type Command = z.infer<typeof command>;
export type SearchPage = z.infer<typeof responses.search>;
