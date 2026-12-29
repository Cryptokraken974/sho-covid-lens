// Exercise a private, disposable inbox with a link-only fixture. No external requests.
const { chromium } = require("../research/node_modules/playwright");
const fs = require("node:fs"),
  path = require("node:path"),
  os = require("node:os"),
  assert = require("node:assert/strict");
const { randomBytes } = require("node:crypto"),
  { spawn, execFileSync } = require("node:child_process");
const store = fs.mkdtempSync(path.join(os.tmpdir(), "cvl-admin-"));
const port = String(21000 + Math.floor(Math.random() * 20000));
const site = "http://127.0.0.1:" + port + "/covid19/";
const root = path.resolve(__dirname, "../dist");
const env = {
  ...process.env,
  CVL_API: path.join(root, "covid19/papers.php"),
  CVL_PAPERS_DIR: store,
};
const http = require("node:http");
const { createDesk } = require("./desk/server.cjs");
const cfg = {
  host: "private.example.org",
  identityHeader: "X-Verified-User",
  owner: "owner@example.org",
  route: randomBytes(32).toString("hex"),
  publicDir: path.join(root, "covid19"),
  command: [
    execFileSync("which", ["php"], { encoding: "utf8" }).trim(),
    path.resolve(__dirname, "api/queue.php"),
    "manage",
  ],
};
process.env.CVL_API = env.CVL_API;
process.env.CVL_PAPERS_DIR = env.CVL_PAPERS_DIR;
const desk = createDesk(cfg);
const verified = {
  Host: cfg.host,
  "X-Forwarded-Proto": "https",
  [cfg.identityHeader]: cfg.owner,
};
function listen(server) {
  return new Promise((resolve) =>
    server.listen(0, "127.0.0.1", () =>
      resolve("http://127.0.0.1:" + server.address().port),
    ),
  );
}
let privateSite;
const proxy = http.createServer((req, res) => {
  const headers = {
    ...req.headers,
    host: cfg.host,
    "x-forwarded-proto": "https",
    "x-verified-user": cfg.owner,
  };
  if (headers.origin === privateSite) headers.origin = "https://" + cfg.host;
  const forward = http.request(
    {
      hostname: "127.0.0.1",
      port: desk.address().port,
      method: req.method,
      path: "/" + cfg.route + req.url,
      headers,
    },
    (response) => {
      res.writeHead(response.statusCode, response.headers);
      response.pipe(res);
    },
  );
  req.pipe(forward);
});
async function check(path, headers, expected, method = "GET", action = "list") {
  return new Promise((resolve, reject) => {
    const req = http.request(
      {
        hostname: "127.0.0.1",
        port: desk.address().port,
        path,
        method,
        headers,
      },
      (res) => {
        res.resume();
        try {
          assert.equal(res.statusCode, expected);
          assert.equal(res.headers["cache-control"], "no-store");
          assert.equal(res.headers["set-cookie"], undefined);
          assert.equal(res.headers["access-control-allow-origin"], undefined);
          resolve();
        } catch (e) {
          reject(e);
        }
      },
    );
    req.on("error", reject);
    req.end(method === "POST" ? JSON.stringify({ action }) : undefined);
  });
}
const php = spawn("php", ["-S", "127.0.0.1:" + port, "-t", root], {
  env,
  stdio: "ignore",
});
(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.LENS_CHROME,
  });
  try {
    await listen(desk);
    privateSite = await listen(proxy);
    const prefix = "/" + cfg.route + "/";
    const owner = {
      ...verified,
      "Content-Type": "application/json",
      "X-Inbox-Request": "1",
      Origin: "https://" + cfg.host,
    };
    await check("/", verified, 403);
    await check(prefix, { Host: cfg.host, "X-Forwarded-Proto": "https" }, 403);
    await check(prefix, { ...verified, Host: "other.example.org" }, 403);
    await check(
      prefix,
      { ...verified, [cfg.identityHeader]: "guest@example.org" },
      403,
    );
    await check(
      prefix,
      { ...verified, [cfg.identityHeader]: [cfg.owner, cfg.owner] },
      403,
    );
    await check(prefix, { ...verified, "X-Forwarded-Proto": "http" }, 403);
    await check(prefix + "server.cjs", verified, 404);
    await check(
      prefix + "inbox",
      { ...owner, Origin: "https://other.example.org" },
      403,
      "POST",
    );
    await check(
      prefix + "inbox",
      { ...owner, [cfg.identityHeader]: "unknown" },
      403,
      "POST",
    );
    await check(
      prefix + "inbox",
      { ...owner, "Sec-Fetch-Site": "cross-site" },
      403,
      "POST",
    );
    await check(
      prefix + "inbox",
      { ...owner, "X-Inbox-Request": "" },
      403,
      "POST",
    );
    for (const action of [
      "queue",
      "requeue",
      "claim",
      "finish",
      "cancel",
      "run",
    ]) {
      await check(prefix + "inbox", owner, 400, "POST", action);
    }
    // PHP's development server can return the parent index for missing directories.
    assert.equal(fs.existsSync(path.join(root, "covid19/admin")), false);
    const home = await (await fetch(site)).text();
    for (const name of [
      "admin/",
      "admin/index.php",
      "admin.css",
      "admin.js",
      "queue.php",
    ]) {
      assert.equal(fs.existsSync(path.join(root, "covid19", name)), false);
      const response = await fetch(site + name);
      assert(response.status === 404 || (await response.text()) === home, name);
    }
    const p = await browser.newPage({ viewport: { width: 1366, height: 940 } });
    p.setDefaultTimeout(5500);
    const errors = [];
    p.on("pageerror", (err) => errors.push(err.message));
    p.on("request", (r) => {
      if (!r.url().startsWith(site) && !r.url().startsWith(privateSite + "/"))
        errors.push("Unexpected request");
    });
    p.on("dialog", (d) => d.accept());
    const shot = async (n) => {
      if (process.env.CVL_SHOTS)
        await p.screenshot({
          path: path.join(process.env.CVL_SHOTS, n + ".png"),
        });
    };
    await p.goto(site + "papers/?report=timing-and-ade");
    await p.waitForSelector("#paper-results a");
    await shot("papers");
    await p.fill("#paper-source", "https://example.org/studies/abc");
    await p.click("#paper-send");
    await p.fill(
      "#paper-title",
      "Follow-up after vaccination and prior infection",
    );
    await p.fill("#paper-reason", "Check the subgroup definitions and timing.");
    await p.check("#paper-consent");
    await p.click("#paper-send");
    await p.getByText("Paper submitted", { exact: true }).waitFor();
    await p.goto(privateSite + "/");
    assert.equal(await p.locator("input[type=password]").count(), 0);
    await p.waitForSelector("#record");
    await shot("inbox");
    assert.equal(
      await p.innerText("#status").then((x) => x.toLowerCase()),
      "new",
    );
    await p.click("#reports summary");
    await p.check("#reportList [value=flu]");
    await p.click("#reports summary");
    assert.equal(
      await p
        .locator("[data-action=queue], [data-action=cancel], #worker, #targets")
        .count(),
      0,
    );
    await p.click("[data-action=assess]");
    assert.match(await p.innerText("#alert"), /private assessment/);
    await p.fill("#notes", "Private draft");
    await p.click("[data-action=save]");
    await p.waitForFunction(() =>
      document.getElementById("loadInfo").textContent.startsWith("Saved"),
    );
    await p.reload();
    await p.waitForSelector("#record");
    assert.equal(await p.inputValue("#notes"), "Private draft");
    assert.equal(await p.locator("#reportList [value=flu]").isChecked(), true);
    assert.equal(
      await p.innerText("#status").then((x) => x.toLowerCase()),
      "new",
    );
    await shot("review");
    for (const width of [1440, 820, 560, 390, 320]) {
      await p.setViewportSize({ width, height: 890 });
      const actual = await p.evaluate(
        () => document.documentElement.scrollWidth,
      );
      assert.equal(actual, width);
    }
    await p.fill(
      "#notes",
      "PRIVATE editorial assessment of the linked evidence.",
    );
    await p.click("[data-action=assess]");
    await p.waitForFunction(
      () => document.getElementById("status").textContent === "Assessed",
    );
    const publicData = await (await p.request.get(site + "papers.php")).text();
    assert(
      publicData.includes("Follow-up after vaccination and prior infection"),
    );
    assert(
      !publicData.includes("PRIVATE editorial") &&
        !publicData.includes("Check the subgroup definitions") &&
        !publicData.includes("Private draft"),
    );
    await p.click("[data-action=archive]");
    await p.waitForSelector("[data-action=restore]");
    assert(
      !(await (await p.request.get(site + "papers.php")).text()).includes(
        "Follow-up after vaccination and prior infection",
      ),
    );
    assert.deepEqual(errors, []);
    console.log(
      "Public isolation, identity checks, disabled processing, manual review, private notes, publish, archive and widths passed",
    );
  } finally {
    await browser.close();
  }
})()
  .catch((err) => {
    console.error(err.stack);
    process.exitCode = 1;
  })
  .finally(() => {
    php.kill();
    proxy.close();
    desk.close();
    fs.rmSync(store, { recursive: true, force: true });
  });
