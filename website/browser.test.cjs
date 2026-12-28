// Standalone browser checks, including submission and moderation on a disposable server.
const { chromium } = require("../research/node_modules/playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const { spawn, execFileSync } = require("node:child_process");
const { tmpdir } = require("node:os");
const { setTimeout: pause } = require("node:timers/promises");
const store = fs.mkdtempSync(path.join(tmpdir(), "lens-browser-"));
const root = path.resolve(__dirname, "../dist");
const port = String(21000 + Math.floor(Math.random() * 20000));
const host = "127.0.0.1:" + port;
const origin = "http://" + host;
const base = origin + "/covid19/";
const env = {
  ...process.env,
  CVL_REVIEW_DIR: store,
  CVL_API: path.join(root, "covid19/challenges.php"),
};
const php = spawn("php", ["-S", host, "-t", root], { env, stdio: "ignore" });
function cli(args, comment) {
  return JSON.parse(
    execFileSync("php", [path.join(__dirname, "api/moderate.php"), ...args], {
      env,
      input: comment ? JSON.stringify({ response: comment }) : "",
    }),
  );
}
async function run() {
  for (let n = 0; n < 40; ++n) {
    if (php.exitCode !== null) throw new Error("Cannot start test server");
    if (
      await fetch(base)
        .then((r) => r.ok)
        .catch(() => false)
    )
      break;
    await pause(100);
  }
  const browser = await chromium.launch({
    executablePath: process.env.LENS_CHROME,
  });
  try {
    const errors = [];
    const page = await browser.newPage();
    page.setDefaultTimeout(5000);
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text().slice(0, 200));
    });
    page.on("request", (r) => {
      if (!r.url().startsWith(base) && r.url().startsWith("http"))
        errors.push(r.url());
    });
    const check = async (part, widths) => {
      await page.goto(base + part);
      await page.evaluate(() => document.fonts.ready);
      for (const width of widths) {
        await page.setViewportSize({ width, height: 886 });
        const excess = await page.evaluate(
          () => document.documentElement.scrollWidth - innerWidth,
        );
        assert(excess <= 1, part + " " + width + " overflow " + excess);
      }
    };
    for (const part of [
      "",
      "method/",
      "challenge/",
      "review/",
      "statements/",
      "reports/timing-and-ade/",
      "statements/jp-nhk-bereaved/",
      "statements/us-biden-infection/",
    ]) {
      await check(part, [320, 360, 390, 680, 820, 910, 1152, 1400]);
    }
    const titles = await (await page.request.get(base + "titles.json")).json();
    assert.equal(Object.keys(titles).length, 94);
    for (const [id, entry] of Object.entries(titles)) {
      const url = entry.section + "/" + id + "/";
      await check(url, [320, 920]);
      assert.equal(
        await page.locator("aside a.btn").getAttribute("href"),
        "/covid19/challenge/?finding=" + id,
      );
      if (entry.section === "reports") {
        const pdf = await page.locator(".outline").getAttribute("href");
        const doc = await page.request.get(origin + pdf);
        assert.equal(doc.status(), 200);
        assert((await doc.body()).subarray(0, 5).toString() === "%PDF-");
        await page.goto(base + "read/" + id + ".html");
        if (errors.length) throw Error(errors.slice(0, 2).join("\n"));
        await page.locator("#report h1").first().waitFor({ state: "attached" });
        assert((await page.locator("#report").innerText()).length > 100);
        assert(
          (await page.locator(".cvl-links").innerText()).includes("Challenge"),
        );
      }
    }
    console.log(
      "94 pages, 12 dashboards, 12 PDFs and responsive layouts passed",
    );
    await page.goto(base);
    assert.equal(await page.locator(".report").count(), 12);
    await page.locator("[name=q]").fill("comorbidity");
    assert.equal(await page.locator(".report:visible").count(), 1);
    await page.goto(base + "statements/");
    assert.equal(await page.locator(".statement").count(), 82);
    await page.locator("[name=q]").fill("Veran 96");
    await page
      .getByText("Olivier Véran", { exact: true })
      .filter({ visible: true })
      .first()
      .click();
    assert(page.url().includes("fr-veran"));
    await page.locator("aside a.btn").click();
    const id = await page.locator("#finding").inputValue();
    assert(id.startsWith("fr-veran"));
    await page.locator("#type").selectOption("data");
    await page.locator("#evidence").fill("https://example.org/study");
    await page
      .locator("#argument")
      .fill("This is an isolated review fixture for the numerical finding.");
    await page
      .locator("#correction")
      .fill("Please verify the dates in the denominator.");
    await page.locator(".consent input").check();
    await page.locator("#submit button").click();
    await page.locator("#confirmation").waitFor();
    const receipt = await page.locator("#code").inputValue();
    assert.match(receipt, /^[a-f0-9]{32}$/);
    assert.deepEqual(
      (await (await page.request.get(base + "challenges.php")).json()).items,
      [],
    );
    await page.locator("#follow").click();
    await page.getByText("Awaiting moderation", { exact: true }).waitFor();
    assert(!page.url().includes(receipt));
    const moderate = (action, response) =>
      cli([action, receipt, cli(["show", receipt]).reviewKey], response);
    moderate("publish", "This submission meets the publication criteria.");
    await page.goto(base + "review/");
    await page.getByText(/isolated review fixture/).waitFor();
    await page.locator(".challenge a").first().click();
    assert(page.url().includes(id));
    await page.getByText(/isolated review fixture/).waitFor();
    moderate("correct", "The correction is present in the new edition.");
    await page.reload();
    await page.getByText("Finding corrected", { exact: true }).waitFor();
    moderate("decline", "The fixture is now removed.");
    await page.reload();
    await page.getByText("No published challenges yet.").waitFor();
    assert.deepEqual(errors, []);
    console.log(
      "Search, evidence, hidden pending text, receipt, publication, correction and removal passed",
    );
  } finally {
    await browser.close();
  }
}
run()
  .catch((e) => {
    console.error(e);
    process.exitCode = 1;
  })
  .finally(() => {
    php.kill();
    fs.rmSync(store, { recursive: true, force: true });
  });
