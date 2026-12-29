"use strict";
// This program runs on a private host. It is never copied into dist.
// A trusted HTTPS proxy must strip visitor identity headers, set its own,
// and prepend a private, random route segment when forwarding to loopback.
const http = require("node:http");
const fs = require("node:fs");
const path = require("node:path");
const { execFile } = require("node:child_process");

const allowed = new Set([
  "list",
  "save",
  "queue",
  "assess",
  "archive",
  "restore",
  "cancel",
]);
const types = {
  html: "text/html; charset=utf-8",
  js: "text/javascript; charset=utf-8",
  css: "text/css; charset=utf-8",
  svg: "image/svg+xml",
  woff2: "font/woff2",
};
function assets(publicDir) {
  const files = new Map();
  function add(dir, names) {
    for (const name of names) {
      files.set(name === "index.html" ? "/" : "/" + name, {
        type: types[name.split(".").pop()],
        data: fs.readFileSync(path.join(dir, name)),
      });
    }
  }
  add(__dirname, ["index.html", "admin.css", "admin.js"]);
  add(publicDir, [
    "mark.svg",
    "main.css",
    "inter-normal.woff2",
    "newsreader-normal.woff2",
    "newsreader-italic.woff2",
  ]);
  return files;
}
function createDesk(config) {
  const { host, identityHeader, owner, route, command, publicDir } = config;
  if (
    !/^[a-z0-9.-]+(:[0-9]+)?$/i.test(host || "") ||
    !/^[a-z0-9-]+$/i.test(identityHeader || "") ||
    typeof owner !== "string" ||
    !owner.trim() ||
    owner.includes(",") ||
    !/^[a-f0-9]{64}$/.test(route || "") ||
    !Array.isArray(command) ||
    !command.length ||
    !path.isAbsolute(command[0])
  ) {
    throw Error("Invalid private inbox configuration.");
  }
  const files = assets(publicDir);
  const prefix = "/" + route;
  let active = 0;
  return http.createServer(
    { requestTimeout: 15000, headersTimeout: 10000 },
    async (req, res) => {
      res.setHeader("Cache-Control", "no-store");
      res.setHeader(
        "Content-Security-Policy",
        "default-src 'self'; frame-ancestors 'none'; script-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'",
      );
      res.setHeader("X-Frame-Options", "DENY");
      res.setHeader("X-Robots-Tag", "noindex, nofollow");
      res.setHeader("X-Content-Type-Options", "nosniff");
      res.setHeader("Referrer-Policy", "no-referrer");
      res.setHeader("Cross-Origin-Resource-Policy", "same-origin");
      const fail = (status, error = "Access unavailable.") => {
        res.writeHead(status, { "Content-Type": "application/json" });
        res.end(JSON.stringify({ error }));
      };
      const h = req.headersDistinct;
      const one = (key, value) => h[key]?.length === 1 && h[key][0] === value;
      if (
        req.socket.remoteAddress !== "127.0.0.1" ||
        !req.url.startsWith(prefix + "/") ||
        !one("host", host) ||
        !one("x-forwarded-proto", "https") ||
        !one(identityHeader.toLowerCase(), owner)
      )
        return fail(403);
      const url = req.url.slice(prefix.length);
      if (req.method === "GET" && files.has(url)) {
        const file = files.get(url);
        res.writeHead(200, { "Content-Type": file.type });
        return res.end(file.data);
      }
      if (req.method !== "POST" || url !== "/inbox") return fail(404);
      if (
        !one("origin", "https://" + host) ||
        !one("x-inbox-request", "1") ||
        !one("content-type", "application/json") ||
        (h["sec-fetch-site"] && !one("sec-fetch-site", "same-origin"))
      )
        return fail(403);
      if (active >= 4)
        return fail(429, "Please wait for the previous request.");
      let input;
      try {
        const chunks = [];
        let size = 0;
        for await (const chunk of req) {
          size += chunk.length;
          if (size > 32768) return fail(413, "Request too large.");
          chunks.push(chunk);
        }
        input = Buffer.concat(chunks);
        if (!allowed.has(JSON.parse(input).action))
          return fail(400, "Unsupported action.");
      } catch {
        return fail(400, "Invalid request.");
      }
      if (active >= 4)
        return fail(429, "Please wait for the previous request.");
      active++;
      // The transport and arguments come exclusively from owner-controlled settings.
      const child = execFile(
        command[0],
        command.slice(1),
        {
          timeout: 30000,
          maxBuffer: 32 * 1024 * 1024,
        },
        (error, stdout) => {
          active--;
          try {
            if (error) throw error;
            const { status, body } = JSON.parse(stdout);
            if (![200, 400, 404, 409, 413, 422].includes(status) || !body)
              throw Error();
            res.writeHead(status, {
              "Content-Type": "application/json; charset=utf-8",
            });
            res.end(JSON.stringify(body));
          } catch {
            fail(
              503,
              "The private queue is unavailable. Refresh before retrying.",
            );
          }
        },
      );
      child.stdin.on("error", () => {});
      child.stdin.end(input);
    },
  );
}
module.exports = { createDesk };
if (require.main === module) {
  const config = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
  if (
    !Number.isInteger(config.port) ||
    config.port < 1024 ||
    config.port > 65535
  )
    throw Error("Invalid private port.");
  createDesk(config).listen(config.port, "127.0.0.1");
}
