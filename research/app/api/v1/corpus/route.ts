import { bridge, local, error, headers } from "../../../server";
import { command, responses } from "../../../corpus";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
async function serve(params: unknown) {
  const parsed = command.safeParse(params);
  if (!parsed.success) return error("Check the identifier, query or version number.");
  const input = parsed.data;
  try {
    const result = await bridge("lens.corpus", input);
    if (result && typeof result === "object" && "error" in result && typeof result.error === "string")
      return error(result.error, 422);
    if (input.action === "raw") {
      const raw = responses.raw.parse(result);
      const name =
        input.id +
        "-v" +
        input.revision +
        "-" +
        input.kind +
        (input.kind === "registry" ? ".json" : ".xml");
      return new Response(Buffer.from(raw.bytes, "base64"), {
        headers: {
          ...headers,
          "Content-Type": "application/octet-stream",
          "Content-Disposition": 'attachment; filename="' + name + '"',
        },
      });
    }
    return Response.json(responses[input.action].parse(result), { headers });
  } catch {
    return error(
      "The local collection service did not finish. Check Python 3, storage and network access.",
      503,
    );
  }
}
export async function GET(request: Request) {
  if (!local(request)) return error("Local requests only.", 403);
  const p = new URL(request.url).searchParams;
  if (!p.has("id")) {
    const index = await serve({ action: "list" });
    if (index.ok && p.get("download") === "inventory")
      index.headers.set("Content-Disposition", 'attachment; filename="covid-lens-collection.json"');
    return index;
  }
  return serve({
    action: p.has("kind") ? "raw" : "read",
    id: p.get("id"),
    revision: p.has("revision") ? Number(p.get("revision")) : undefined,
    kind: p.get("kind"),
  });
}
export async function POST(request: Request) {
  if (!local(request)) return error("Local requests only.", 403);
  if (!request.headers.get("content-type")?.startsWith("application/json"))
    return error("JSON required.", 415);
  if (Number(request.headers.get("content-length")) > 8192) return error("Request too large.", 413);
  const payload = await request.json().catch(() => null);
  if (!["search", "import"].includes(payload?.action)) return error("Unsupported action.");
  return serve(payload);
}
