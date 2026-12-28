import type { Command, Edition, Plan } from "./protocol";
import { rawLink } from "./client";

export const api = "/api/v1/protocols";
export function pairURL(pmid: string, nct: string, uid?: string | null) {
  const p = new URLSearchParams({ pmid, nct });
  if (uid) p.set("uid", uid);
  return p.toString();
}
export async function fetchReview<T>(params: string | Command, signal?: AbortSignal): Promise<T> {
  const response = await fetch(api + (typeof params === "string" && params ? "?" + params : ""), {
    cache: "no-store",
    signal,
    ...(typeof params === "string"
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(params),
        }),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Could not load protocol records.");
  return data;
}
export function fileURL(nct: string, edition: Edition) {
  return edition.token.startsWith("v")
    ? rawLink(nct, Number(edition.token.slice(1)), "registry")
    : api + "?kind=file&nct=" + nct + "&digest=" + edition.hash;
}
export function docURL(nct: string, registry: number, plan: Plan, kind = "pdf") {
  return new URLSearchParams({
    kind,
    nct,
    registry: String(registry),
    filename: plan.filename,
  }).toString();
}
export function version(e: Edition) {
  return (
    (e.posted || "Undated") +
    " · " +
    (e.token.startsWith("v") ? "Local " + e.token : "Imported " + e.hash.slice(0, 7))
  );
}
