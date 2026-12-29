// Exercise a private, disposable queue with a link-only fixture. No external requests.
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
  LENS_DATA_DIR: store,
  CVL_QUEUE_COMMAND: "php website/api/queue.php",
};
const pw = randomBytes(24).toString("hex");
execFileSync("php", ["website/api/queue.php", "init"], { env, input: pw });
const php = spawn("php", ["-S", "127.0.0.1:" + port, "-t", root], {
  env,
  stdio: "ignore",
});
(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.LENS_CHROME,
  });
  try {
    const p = await browser.newPage({ viewport: { width: 1366, height: 940 } });
    p.setDefaultTimeout(5500);
    const errors = [];
    p.on("pageerror", (err) => errors.push(err.message));
    p.on("request", (r) => {
      if (!r.url().startsWith(site)) errors.push("Unexpected request");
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
    await p.goto(site + "admin/");
    await p.waitForLoadState("networkidle");
    await shot("signin");
    await p.fill("#password", pw);
    await p.click("#login button");
    await p.waitForSelector("#record");
    await shot("inbox");
    assert.equal(
      await p.innerText("#status").then((x) => x.toLowerCase()),
      "new",
    );
    await p.click("#reports summary");
    await p.check("#reportList [value=flu]");
    await p.click("#reports summary");
    await p.click("[data-action=queue]");
    await p.waitForSelector("[data-action=cancel]");
    execFileSync("python3", ["website/api/worker.py"], { env, timeout: 30000 });
    await p.click("#refresh");
    await p.waitForSelector("#analysis");
    assert.match(await p.innerText("#result"), /Manual source review required/);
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
        !publicData.includes("Manual source review required"),
    );
    await p.click("[data-action=archive]");
    await p.waitForSelector("[data-action=restore]");
    assert(
      !(await (await p.request.get(site + "papers.php")).text()).includes(
        "Follow-up after vaccination and prior infection",
      ),
    );
    await p.click("#logout");
    await p.waitForSelector("#login");
    assert.deepEqual(errors, []);
    console.log(
      "Admin sign-in, scope, analysis, private notes, publish, archive, logout and widths passed",
    );
  } finally {
    await browser.close();
  }
})()
  .catch((err) => {
    console.error(err.message);
    process.exitCode = 1;
  })
  .finally(() => {
    php.kill();
    fs.rmSync(store, { recursive: true, force: true });
  });
