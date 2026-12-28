import { bridge, local, error, headers } from "../../../server";
import { command, download, integrityIndex, integrityView } from "../../../integrity";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
async function serve(params: unknown) {
  const check = command.safeParse(params);
  if (!check.success) return error("Check the paper, registration and required review fields.");
  const input = check.data;
  try {
    const data = await bridge("lens.integrity", input);
    if (data && typeof data === "object" && "error" in data && typeof data.error === "string")
      return error(data.error, 422);
    if (input.action === "index") return Response.json(integrityIndex.parse(data), { headers });
    if (input.action === "download") {
      if (!data || typeof data !== "object" || !("payload" in data) || typeof data.payload !== "string")
        throw Error();
      const saved = download.parse(JSON.parse(data.payload));
      if (
        saved.uid !== input.uid ||
        saved.report.source.paper.id !== input.pmid ||
        saved.report.source.trial.id !== input.nct
      )
        throw Error();
      return new Response(data.payload, {
        headers: {
          ...headers,
          "Content-Type": "application/json",
          "Content-Disposition":
            'attachment; filename="integrity-' + input.pmid + "-" + input.uid.slice(0, 12) + '.json"',
        },
      });
    }
    return Response.json(integrityView.parse(data), { headers });
  } catch {
    return error("Could not read the integrity screen. Check the local archive.", 503);
  }
}
export async function GET(request: Request) {
  if (!local(request)) return error("Local requests only.", 403);
  const p = new URL(request.url).searchParams;
  if (!p.size) return serve({ action: "index" });
  if (
    [...p.keys()].some(
      (k) => !["pmid", "nct", "uid", "comparison", "download"].includes(k) || p.getAll(k).length !== 1,
    ) ||
    (p.has("comparison") && p.has("uid")) ||
    (p.has("download") && (p.get("download") !== "1" || !p.has("uid")))
  )
    return error("Choose a single screen or source comparison.");
  const { download: exported, ...params } = Object.fromEntries(p);
  return serve({ action: exported ? "download" : "view", ...params });
}
export async function POST(request: Request) {
  if (!local(request)) return error("Local requests only.", 403);
  if (request.headers.get("content-type")?.split(";")[0].trim() !== "application/json")
    return error("JSON required.", 415);
  if (Number(request.headers.get("content-length")) > 65536) return error("Request too large.", 413);
  const raw = await request.text();
  if (Buffer.byteLength(raw) > 65536) return error("Request too large.", 413);
  let body;
  try {
    body = JSON.parse(raw);
  } catch {
    return error("Invalid JSON.");
  }
  if (!["run", "decide"].includes(body?.action)) return error("Unsupported command.");
  return serve(body);
}
