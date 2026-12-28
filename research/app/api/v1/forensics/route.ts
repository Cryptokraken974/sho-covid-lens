import { bridge, local, error, headers } from "../../../server";
import { command, download, forensicView, picture } from "../../../forensics";
import { createHash } from "node:crypto";
export const runtime = "nodejs";
export const dynamic = "force-dynamic";
async function serve(params: unknown) {
  const check = command.safeParse(params);
  if (!check.success) return error("Check the source, report and required review fields.");
  const input = check.data;
  try {
    const data = await bridge("lens.forensics", input);
    if (data && typeof data === "object" && "error" in data && typeof data.error === "string")
      return error(data.error, 422);
    if (input.action === "image") {
      const img = picture.parse(data),
        bytes = Buffer.from(img.data, "base64");
      if (createHash("sha256").update(bytes).digest("hex") !== input.hash) throw Error();
      return new Response(bytes, { headers: { ...headers, "Content-Type": img.mime } });
    }
    if (input.action === "collect") {
      if (!data || typeof data !== "object" || !("ok" in data) || data.ok !== true) throw Error();
      return Response.json({ ok: true }, { headers });
    }
    if (input.action === "download") {
      if (!data || typeof data !== "object" || !("payload" in data) || typeof data.payload !== "string")
        throw Error();
      const saved = download.parse(JSON.parse(data.payload));
      if (saved.uid !== input.uid) throw Error();
      return new Response(data.payload, {
        headers: {
          ...headers,
          "Content-Type": "application/json",
          "Content-Disposition": 'attachment; filename="forensics-' + input.uid.slice(0, 12) + '.json"',
        },
      });
    }
    return Response.json(forensicView.parse(data), { headers });
  } catch {
    return error("Could not verify the forensic report. Check the local archive.", 503);
  }
}
export async function GET(request: Request) {
  if (!local(request)) return error("Local requests only.", 403);
  const p = new URL(request.url).searchParams;
  if (
    [...p.keys()].some((k) => !["hash", "uid", "download"].includes(k) || p.getAll(k).length !== 1) ||
    (p.has("download") && (p.get("download") !== "1" || !p.has("uid")))
  )
    return error("Choose a single report or image.");
  const { download: exported, ...params } = Object.fromEntries(p);
  return serve({ action: exported ? "download" : p.has("hash") ? "image" : "view", ...params });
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
  if (!["run", "decide", "collect"].includes(body?.action)) return error("Unsupported command.");
  return serve(body);
}
