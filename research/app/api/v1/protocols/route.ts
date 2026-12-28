import { z } from "zod";
import { bridge, local, error, headers } from "../../../server";
import { command, protocolIndex, protocolView, pageText } from "../../../protocol";
export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const ok = z.object({ ok: z.literal(true) });
async function serve(params: unknown, download = false) {
  const parsed = command.safeParse(params);
  if (!parsed.success) return error("Check the trial ID, source version and requested operation.");
  const input = parsed.data;
  if (download && (input.action !== "view" || !input.uid))
    return error("Choose a saved review for export.");
  try {
    const result = await bridge("lens.protocol", input);
    if (result && typeof result === "object" && "error" in result && typeof result.error === "string")
      return error(result.error, 422);
    switch (input.action) {
      case "index":
        return Response.json(protocolIndex.parse(result), { headers });
      case "file":
      case "pdf": {
        const file = z.object({ bytes: z.string() }).parse(result);
        const name =
          input.nct +
          "-" +
          (input.action === "pdf" ? input.filename : input.digest.slice(0, 12) + ".json");
        return new Response(Buffer.from(file.bytes, "base64"), {
          headers: {
            ...headers,
            "Content-Type": "application/octet-stream",
            "Content-Disposition": 'attachment; filename="' + name + '"',
          },
        });
      }
      case "pages":
        return Response.json(pageText.parse(result), { headers });
      case "collect":
      case "history":
        return Response.json(ok.parse(result), { headers });
      default: {
        const data = protocolView.parse(result);
        if (download && data.report && data.uid) {
          return Response.json(
            { uid: data.uid, report: data.report, decisions: data.decisions },
            {
              headers: {
                ...headers,
                "Content-Disposition":
                  'attachment; filename="protocol-' +
                  data.trial.id +
                  "-" +
                  data.uid.slice(0, 10) +
                  '.json"',
              },
            },
          );
        }
        return Response.json(data, { headers });
      }
    }
  } catch {
    return error(
      "Could not complete the local protocol review. Check the source files and storage.",
      503,
    );
  }
}
export async function GET(request: Request) {
  if (!local(request)) return error("Local requests only.", 403);
  const p = new URL(request.url).searchParams;
  const kind = p.get("kind"),
    nct = p.get("nct");
  if (kind === "file") return serve({ action: "file", nct, digest: p.get("digest") });
  if (kind === "pdf" || kind === "pages")
    return serve({
      action: kind,
      nct,
      registry: Number(p.get("registry")),
      filename: p.get("filename"),
    });
  if (kind) return error("Unknown document type.");
  return serve(
    p.size
      ? { action: "view", pmid: p.get("pmid"), nct, uid: p.get("uid") ?? undefined }
      : { action: "index" },
    p.has("download"),
  );
}
export async function POST(request: Request) {
  if (!local(request)) return error("Local requests only.", 403);
  if (!request.headers.get("content-type")?.startsWith("application/json"))
    return error("JSON required.", 415);
  if (Number(request.headers.get("content-length")) > 5600000)
    return error("Use a study file up to 4 MiB.", 413);
  const data = await request.json().catch(() => null);
  if (!["save", "decide", "history", "collect"].includes(data?.action))
    return error("Unsupported command.");
  return serve(data);
}
