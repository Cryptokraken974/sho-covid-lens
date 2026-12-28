import { execFile } from "node:child_process";

export const headers = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" };
export function error(message: string, status = 400) {
  return Response.json({ error: message }, { status, headers });
}

export function local(request: Request) {
  const host = request.headers.get("host") ?? "";
  const origin = request.headers.get("origin");
  return (
    /^(localhost|127\.0\.0\.1|\[::1\])(:[0-9]+)?$/i.test(host) &&
    (!origin || origin === "http://" + host || origin === "https://" + host) &&
    !["cross-site", "same-site"].includes(request.headers.get("sec-fetch-site") ?? "")
  );
}

// No shell interpolation or arbitrary file arguments. One JSON request per short-lived process.
export function bridge(
  module:
    | "lens.corpus"
    | "lens.audit"
    | "lens.protocol"
    | "lens.synthesis"
    | "lens.timeline"
    | "lens.forensics"
    | "lens.integrity",
  input: object,
): Promise<unknown> {
  return new Promise((resolve, reject) => {
    const child = execFile(
      "python3",
      ["-m", module, "bridge"],
      {
        timeout: 85000,
        maxBuffer: 32 * 1024 * 1024,
        encoding: "utf8",
        env: { ...process.env, PYTHONUTF8: "1" },
      },
      (failure, stdout) => {
        if (failure) return reject(failure);
        try {
          resolve(JSON.parse(stdout));
        } catch (e) {
          reject(e);
        }
      },
    );
    child.stdin?.on("error", reject);
    child.stdin?.end(JSON.stringify(input));
  });
}
