import { bridge, local, error, headers } from "../../../server";
import { command, download, timelineView, added } from "../../../timeline";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
async function serve(params: unknown) {
  const check = command.safeParse(params);
  if (!check.success) return error("Check the question, date and required review fields.");
  const input = check.data;
  try {
    const data = await bridge("lens.timeline", input);
    if (data && typeof data === "object" && "error" in data && typeof data.error === "string")
      return error(data.error, 422);
    if (input.action === "add" || input.action === "date")
      return Response.json(added.parse(data), { headers });
    if (input.action === "download") {
      if (!data || typeof data !== "object" || !("payload" in data) || typeof data.payload !== "string")
        throw Error();
      const saved = download.parse(JSON.parse(data.payload));
      if (saved.uid !== input.uid || saved.report.claim.id !== input.claim) throw Error();
      return new Response(data.payload, {
        headers: {
          ...headers,
          "Content-Type": "application/json",
          "Content-Disposition":
            'attachment; filename="timeline-' +
            input.claim +
            "-" +
            saved.report.as_of +
            "-" +
            input.uid.slice(0, 12) +
            '.json"',
        },
      });
    }
    return Response.json(timelineView.parse(data), { headers });
  } catch {
    return error("Could not read the timeline. Check the release records and local archive.", 503);
  }
}
export async function GET(request: Request) {
  if (!local(request)) return error("Local requests only.", 403);
  const p = new URL(request.url).searchParams;
  if (
    [...p.keys()].some(
      (k) => !["claim", "as_of", "uid", "download"].includes(k) || p.getAll(k).length !== 1,
    ) ||
    (p.has("as_of") && p.has("uid")) ||
    (p.has("download") && (p.get("download") !== "1" || !p.has("uid")))
  )
    return error("Use a single cutoff date or a saved snapshot.");
  const { download: exported, ...params } = Object.fromEntries(p);
  return serve({ action: exported ? "download" : "view", claim: "hcq-mortality", ...params });
}
export async function POST(request: Request) {
  if (!local(request)) return error("Local requests only.", 403);
  if (request.headers.get("content-type")?.split(";")[0].trim() !== "application/json")
    return error("JSON required.", 415);
  if (Number(request.headers.get("content-length")) > 65536) return error("Request too large.", 413);
  const body = await request.json().catch(() => null);
  if (!["add", "date", "save", "appraise"].includes(body?.action)) return error("Unsupported command.");
  return serve(body);
}
