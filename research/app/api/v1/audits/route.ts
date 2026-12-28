import { bridge, local, error, headers } from "../../../server";
import { auditCommand, auditIndex, auditView } from "../../../audit";
export const runtime = "nodejs";
export const dynamic = "force-dynamic";

async function serve(params: unknown, download = false) {
  const parsed = auditCommand.safeParse(params);
  if (!parsed.success) return error("Choose a saved source version and a valid audit.");
  const input = parsed.data;
  if (download && (input.action !== "view" || !input.uid)) return error("Choose a saved run to export.");
  try {
    const data = await bridge("lens.audit", input);
    if (data && typeof data === "object" && "error" in data && typeof data.error === "string")
      return error(data.error, 422);
    if (input.action === "index") return Response.json(auditIndex.parse(data), { headers });
    const result = auditView.parse(data);
    if (download && result.report && result.uid) {
      return Response.json(
        { uid: result.uid, report: result.report },
        {
          headers: {
            ...headers,
            "Content-Disposition":
              'attachment; filename="audit-' +
              input.id +
              "-v" +
              input.revision +
              "-" +
              result.uid.slice(0, 10) +
              '.json"',
          },
        },
      );
    }
    return Response.json(result, { headers });
  } catch {
    return error(
      "The local audit could not finish. Check the stored source and Python and Node installations.",
      503,
    );
  }
}
export async function GET(request: Request) {
  if (!local(request)) return error("Local requests only.", 403);
  const p = new URL(request.url).searchParams;
  const detail = p.has("id") || p.has("revision") || p.has("uid");
  return serve(
    detail
      ? {
          action: "view",
          id: p.get("id"),
          revision: Number(p.get("revision")),
          uid: p.get("uid") ?? undefined,
        }
      : { action: "index" },
    p.has("download"),
  );
}
export async function POST(request: Request) {
  if (!local(request)) return error("Local requests only.", 403);
  if (!request.headers.get("content-type")?.startsWith("application/json"))
    return error("JSON required.", 415);
  if (Number(request.headers.get("content-length")) > 1024) return error("Request too large.", 413);
  const data = await request.json().catch(() => null);
  if (data?.action !== "run") return error("Unsupported action.");
  return serve(data);
}
