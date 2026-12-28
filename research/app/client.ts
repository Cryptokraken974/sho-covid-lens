import type { Command, DocumentRecord, Summary, SearchPage } from "./corpus";

const api = "/api/v1/corpus";
export function rawLink(id: string, revision: number, kind: string) {
  return api + "?" + new URLSearchParams({ id, revision: String(revision), kind });
}
async function request<T>(command: Command, signal?: AbortSignal): Promise<T> {
  const params = new URLSearchParams();
  const post = command.action === "search" || command.action === "import";
  if (command.action === "read") {
    params.set("id", command.id);
    if (command.revision) params.set("revision", String(command.revision));
  }
  const result = await fetch(api + (params.size ? "?" + params : ""), {
    signal,
    cache: "no-store",
    ...(post
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(command),
        }
      : {}),
  });
  const value = await result.json();
  if (!result.ok) throw new Error(value.error || "Unable to load sources.");
  return value as T;
}
// Responses are validated by the Node boundary before serialization.
export const corpus = {
  list: (signal?: AbortSignal) => request<{ items: Summary[] }>({ action: "list" }, signal),
  search: (query: string, page: number) => request<SearchPage>({ action: "search", query, page }),
  read: (id: string, revision?: number, signal?: AbortSignal) =>
    request<DocumentRecord>({ action: "read", id, revision }, signal),
  collect: (id: string) => request<{ item: DocumentRecord; changed: boolean }>({ action: "import", id }),
};

export function auditURL(id: string, revision: number, uid?: string | null, cell?: number) {
  const params = new URLSearchParams({ view: "audits", source: id, v: String(revision) });
  if (uid) params.set("run", uid);
  if (cell) params.set("cell", String(cell));
  return "?" + params;
}
