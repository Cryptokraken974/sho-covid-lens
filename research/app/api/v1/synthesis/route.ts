import { bridge, local, error, headers } from "../../../server";
import { command, download, synthesisView, available, created } from "../../../synthesis";
export const runtime = "nodejs";
export const dynamic = "force-dynamic";
async function serve(body: unknown) {
  const parsed = command.safeParse(body);
  if (!parsed.success) return error("Check the selected question, analysis and reviewer fields.");
  const input = parsed.data;
  try {
    const result = await bridge("lens.synthesis", input);
    if (result && typeof result === "object" && "error" in result && typeof result.error === "string")
      return error(result.error, 422);
    if (input.action === "sources") return Response.json(available.parse(result), { headers });
    if (input.action === "create") return Response.json(created.parse(result), { headers });
    if (input.action === "download") {
      if (
        !result ||
        typeof result !== "object" ||
        !("payload" in result) ||
        typeof result.payload !== "string"
      )
        throw Error();
      const file = download.parse(JSON.parse(result.payload));
      if (file.uid !== input.uid || file.report.claim.id !== input.claim) throw Error();
      // Preserve the Python representation of floats so the report digest is reproducible.
      return new Response(result.payload, {
        headers: {
          ...headers,
          "Content-Type": "application/json",
          "Content-Disposition":
            'attachment; filename="synthesis-' + input.claim + "-" + input.uid.slice(0, 12) + '.json"',
        },
      });
    }
    return Response.json(synthesisView.parse(result), { headers });
  } catch {
    return error("Could not read the synthesis. Check the input files and local archive.", 503);
  }
}
export async function GET(request: Request) {
  if (!local(request)) return error("Local requests only.", 403);
  const p = new URL(request.url).searchParams;
  if (p.size === 1 && p.get("sources") === "1") return serve({ action: "sources" });
  if ([...p.keys()].some((k) => !["claim", "uid", "download"].includes(k) || p.getAll(k).length !== 1))
    return error("Unknown or duplicate parameter.");
  return serve({
    action: p.has("download") ? "download" : "view",
    claim: p.get("claim") ?? "hcq-mortality",
    uid: p.get("uid") ?? undefined,
  });
}
export async function POST(request: Request) {
  if (!local(request)) return error("Local requests only.", 403);
  if (request.headers.get("content-type")?.split(";")[0].trim() !== "application/json")
    return error("JSON required.", 415);
  if (Number(request.headers.get("content-length")) > 65536) return error("Request too large.", 413);
  const data = await request.json().catch(() => null);
  if (!["run", "rate", "create"].includes(data?.action)) return error("Unsupported command.");
  return serve(data);
}
