// Standalone browser checks, including the public study inbox on a disposable server.
const { chromium } = require("../research/node_modules/playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const { spawn } = require("node:child_process");
const { tmpdir } = require("node:os");
const { setTimeout: pause } = require("node:timers/promises");
const store = fs.mkdtempSync(path.join(tmpdir(), "lens-browser-"));
const root = path.resolve(__dirname, "../dist");
const port = String(21000 + Math.floor(Math.random() * 20000));
const host = "127.0.0.1:" + port;
const origin = "http://" + host;
const base = origin + "/covid19/";
fs.chmodSync(store, 0o700);
const env = { ...process.env, CVL_PAPERS_DIR: store };
const php = spawn("php", ["-S", host, "-t", root], { env, stdio: "ignore" });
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
      if (part === "papers/")
        await page.locator("#paper-results article").first().waitFor();
      assert.equal(
        await page.locator('header a[href="/covid19/papers/#submit"]').count(),
        1,
      );
      assert.equal(
        await page
          .locator('a[href*="/covid19/challenge/"],a[href*="/covid19/review/"]')
          .count(),
        0,
      );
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
      "papers/",
      "statements/",
      "reports/timing-and-ade/",
      "statements/jp-nhk-bereaved/",
      "statements/us-biden-infection/",
    ]) {
      await check(part, [320, 360, 390, 680, 820, 910, 1152, 1400]);
    }
    const catalogue = await (
      await page.request.get(base + "catalogue.json")
    ).json();
    const checkSources = async (id) => {
      const expected = catalogue.papers.filter((p) => p.reports.includes(id));
      assert(expected.length);
      const list = page.locator("#source-list li");
      assert.deepEqual(
        await list
          .locator("a")
          .evaluateAll((links) => links.map((a) => a.getAttribute("href"))),
        expected.map((p) => p.url),
      );
      assert.equal(
        await page.locator("#source-list li:visible").count(),
        Math.min(5, expected.length),
      );
      const scoped = new URL(
        await page.locator("#sources-library").getAttribute("href"),
        origin,
      );
      assert.equal(scoped.searchParams.get("report"), id);
      assert.equal(scoped.hash, "#library");
      const q = page.locator('#source-filters [name="q"]');
      await q.fill("nonexistent-lens-reference-84943");
      assert.equal(await page.locator("#source-list li:visible").count(), 0);
      await page.locator("#source-filters button[type=reset]").click();
      await page.locator("#source-list li").first().waitFor();
      if (expected.length > 5) {
        await page.locator("#source-more").click();
        assert.equal(
          await page.locator("#source-list li:visible").count(),
          expected.length,
        );
      }
    };
    for (const id of ["mortality", "flu"]) {
      await check(id + "/", [320, 920]);
      await checkSources(id);
    }
    const titles = await (await page.request.get(base + "titles.json")).json();
    assert.equal(Object.keys(titles).length, 94);
    for (const [id, entry] of Object.entries(titles)) {
      const url = entry.section + "/" + id + "/";
      await check(url, [320, 920]);
      assert.equal(
        await page.locator("aside a.btn").getAttribute("href"),
        "/covid19/papers/?report=" +
          (entry.section === "reports" ? id : "public-statements") +
          "#submit",
      );
      if (entry.section === "reports") {
        await checkSources(id);
        const pdf = await page.locator(".outline").getAttribute("href");
        const doc = await page.request.get(origin + pdf);
        assert.equal(doc.status(), 200);
        assert((await doc.body()).subarray(0, 5).toString() === "%PDF-");
        await page.goto(base + "read/" + id + ".html");
        if (errors.length) throw Error(errors.slice(0, 2).join("\n"));
        await page.locator("#report h1").first().waitFor({ state: "attached" });
        assert((await page.locator("#report").innerText()).length > 100);
        assert.equal(
          await page.locator('.cvl-links a[href*="/papers/"]').count(),
          1,
        );
      }
    }
    console.log(
      "94 pages, 12 dashboards, 12 PDFs and responsive layouts passed",
    );
    // Each tab should preserve its data in every representation and on small screens.
    let chartCount = 0;
    for (const [id, r] of Object.entries(titles)) {
      if (r.section !== "reports") continue;
      await page.goto(base + "reports/" + id + "/");
      const panel = page.locator(".chart-panel");
      const charts = JSON.parse(await panel.getAttribute("data-views"));
      for (const [i, v] of charts.entries()) {
        await panel.locator("[data-view]").nth(i).click();
        assert.equal(
          await panel.locator(".chart-caption h2").textContent(),
          v.title,
        );
        assert.equal(
          await panel.locator(".takeaway").textContent(),
          v.sentence,
        );
        assert(v.sentence.length > 30);
        const rows = panel.locator(".plot-row,.line-zones button");
        assert.equal(await rows.count(), v.rows.length);
        // Park the pointer so scrolling to keyboard focus cannot hover another row.
        await page.mouse.move(1, 1);
        await rows.last().focus();
        assert(
          (await panel.locator(".chart-focus").textContent()).includes(
            v.rows.at(-1).label,
          ),
        );
        for (const width of [320, 390, 800, 1024, 1410]) {
          await page.setViewportSize({ width, height: 780 });
          const overflow = await page.evaluate(() => [
            document.documentElement.scrollWidth - innerWidth,
            ...Array.from(
              document.querySelectorAll(
                ".segments button,.plot-row,.chart-guide,.card-bottom",
              ),
              (el) => el.scrollWidth - el.clientWidth,
            ),
          ]);
          assert(
            Math.max(...overflow) <= 1,
            id + " " + v.tab + " at " + width + " " + overflow,
          );
        }
        if (await panel.locator(".unit-toggle").count()) {
          const toggle = panel.locator(".unit-toggle"),
            before = await toggle.getAttribute("aria-pressed");
          await toggle.click();
          assert.notEqual(await toggle.getAttribute("aria-pressed"), before);
        }
        await panel.locator("[data-display=table]").click();
        assert.equal(await panel.locator("tbody tr").count(), v.rows.length);
        const download = page.waitForEvent("download");
        await panel.locator(".csv").click();
        const csv = fs.readFileSync(await (await download).path(), "utf8");
        assert(
          csv.includes(v.title) &&
            csv.includes(v.url) &&
            csv.includes(v.rows[0].label),
        );
        await panel.locator("[data-display=plot]").click();
        chartCount++;
      }
    }
    assert.equal(chartCount, 38);
    console.log("38 chart panels, data, CSVs and controls passed");
    // A single query works from the site search, a report and the whole library.
    const paper = catalogue.papers.find(
      (p) => p.doi && p.year && p.reports.length > 1,
    );
    assert(paper);
    const reportId = paper.reports[0];
    await page.goto(base + "reports/" + reportId + "/");
    await page.locator('#source-filters [name="q"]').fill(paper.doi);
    await page.locator("#sources-library").click();
    await page.locator("#paper-results article").first().waitFor();
    assert.equal(await page.inputValue("#paper-filter-report"), reportId);
    assert.equal(await page.inputValue("#paper-search"), paper.doi);
    await page.selectOption("#paper-year", paper.year);
    await page.reload();
    await page.locator("#paper-results article").first().waitFor();
    assert.equal(await page.inputValue("#paper-year"), paper.year);
    await page.click("#paper-all");
    assert.equal(await page.inputValue("#paper-filter-report"), "");
    assert.equal(await page.inputValue("#paper-search"), paper.doi);
    await page.goto(base);
    await page.keyboard.press("/");
    await page.locator("#find-text").fill(paper.doi);
    await page
      .locator("#hits a")
      .filter({ hasText: paper.title })
      .first()
      .click();
    await page
      .locator("#paper-results article")
      .filter({ hasText: paper.title })
      .first()
      .waitFor();
    console.log(
      "14 source lists, search, shared filters and global paper lookup passed",
    );
    await page.goto(base);
    assert.equal(await page.locator("#rateNow").textContent(), "100.0");
    const file = page.waitForEvent("download");
    await page.locator(".ons-download").click();
    const lines = fs
      .readFileSync(await (await file).path(), "utf8")
      .split("\r\n");
    assert.equal(lines.length, 21);
    assert.equal(
      lines[14],
      "2022-11,COVID-19,358,1300249,100,88.7,111.4,2521832,10,8.9,11,507",
    );
    await page.locator('[data-option="Safety"]').click();
    assert.equal(await page.locator(".report:visible").count(), 3);
    await page.locator('.topic-tabs [data-option=""]').click();
    assert.equal(await page.locator(".report:visible").count(), 12);
    await page.selectOption("#cause", "all");
    assert.equal(await page.locator("#rateNow").textContent(), "2,071.5");
    await page.locator("#month").press("ArrowLeft");
    assert.equal(await page.locator("#period").textContent(), "Oct 2022");
    await page.locator('[data-slice="Contradicted"]').click();
    assert.equal(await page.locator(".statement:visible").count(), 10);
    await page.locator('[data-slice="Contradicted"]').click();
    assert.equal(await page.locator(".statement:visible").count(), 82);
    await page.locator('[data-dimension="country"]').click();
    await page.locator('[data-option="France"]').click();
    assert.equal(await page.locator(".statement:visible").count(), 7);
    await page.locator(".launch").click();
    await page.locator("#find-text").fill("skerritt");
    await page.locator("#hits a").first().waitFor();
    await page.locator("#find-text").press("Enter");
    await page.waitForURL(/au-skerritt-infection/);
    console.log(
      "Search shortcut, clickable charts and multi-filter navigation passed",
    );

    await page.goto(base);
    assert.equal(await page.locator(".report").count(), 12);
    await page.locator("[name=q]").fill("comorbidity");
    assert.equal(await page.locator(".report:visible").count(), 2);
    await page.locator("[name=q]").fill("comorbidity Charlson");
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
    await page.waitForURL(/papers\/\?report=public-statements#submit/);
    await testPapers(page);
    await check("request-45/", [320, 375, 700, 931, 1280]);
    await checkSources("request-45");
    await page.goto(base + "request-45/");
    assert.equal(await page.locator(".ir-in").count(), 19);
    assert.equal(await page.locator(".ir-out").count(), 29);
    assert.match(await page.innerText("[data-scope]:visible"), /29 events in 26/);
    await page.locator('.ir button[value="dose1"]').click();
    assert.match(await page.innerText("[data-scope]:visible"), /19 events in 18/);
    await page.locator('.ir button[value="any"]').click();
    await page.locator('.ir button[value="more"]').click();
    await page.reload();
    assert.match(await page.innerText("[data-scope]:visible"), /48 events in 44/);
    assert.match(await page.innerText("[data-rule]:visible"), /Serious events only/);
    await check("mi-followup/", [320, 375, 700, 931, 1280]);
    await checkSources("mi-followup");
    await page.goto(base + "mi-followup/");
    assert.match(await page.innerText("[data-origin]:visible"), /5 of 9/);
    await page.locator('.fu button[value="first"]').click();
    await page.locator('.fu button[value="received"]').click();
    await page.locator('.fu button[value="pfizer"]').click();
    await page.reload();
    assert.match(await page.innerText("[data-origin]:visible"), /2 of 9/);
    assert.match(await page.innerText("[data-grouping]:visible"), /14,728/);
    assert.match(await page.innerText("#response"), /19 of 48/);
    assert.match(await page.innerText(".fu-pop article:visible"), /19,661/);
    await check("heart-attacks/", [320, 375, 700, 931, 1280]);
    await checkSources("heart-attacks");
    await page.goto(base + "heart-attacks/");
    const primary = await page.innerText(".mi-cards:visible");
    assert.match(primary, /2021-03-13/);
    assert.match(primary, /2021-03-26/);
    await page.locator('.mi button[value="wording"]').click();
    assert.match(await page.innerText(".mi-cards:visible"), /12 \/ 15,180/);
    assert.match(await page.innerText(".mi-cards:visible"), /11 \/ 23,159/);
    await page.locator('.mi button[value="d27"]').click();
    await page.locator('.mi button[value="fatal"]').click();
    await page.reload();
    assert.match(await page.innerText(".mi-cards:visible"), /1 \/ 23,159/);
    await page.locator('.mi button[value="d0"]').click();
    assert.match(await page.innerText(".mi-cards:visible"), /0 \/ 23,159/);
    await page.locator('.mi button[value="blind"]').click();
    await page.locator('.mi button[value="serious"]').click();
    assert.match(await page.innerText(".mi-cards:visible"), /10 \/ 15,180/);
    await check("pfizer-events/", [320, 375, 700, 931, 1280]);
    await checkSources("pfizer-events");
    await page.goto(base + "pfizer-events/");
    for (const value of ["hours", "people", "grades", "blind"]) {
      await page.locator('.ev button[value="' + value + '"]').click();
    }
    await page.reload();
    assert.match(await page.innerText("[data-time]:visible"), /53 of 57/);
    assert.match(await page.innerText("[data-unit]:visible"), /27 \/ 328/);
    assert.match(await page.innerText("[data-symptoms]:visible"), /Moderate/);
    assert.match(await page.innerText("[data-period]:visible"), /29 fewer/);
    await page.locator("#ev-filter").fill("fall");
    assert.equal(await page.locator("[data-term]:visible").count(), 1);
    await page.locator(".ev .dz-head a").first().click();
    await page.waitForURL(/diary-audit\/$/);
    await check("diary-audit/", [320, 375, 700, 931, 1280]);
    await checkSources("diary-audit");
    await page.goto(base + "diary-audit/");
    assert.match(await page.innerText("#dy-n"), /686 negative weeks/);
    await page.selectOption(".dy [name=dose]", "2");
    await page.selectOption(".dy [name=population]", "6");
    await page.reload();
    assert.match(await page.innerText("#dy-n"), /583 negative weeks/);
    assert.match(await page.innerText("#dy-hospital"), /97 .91–99/);
    await page.selectOption(".dy [name=age]", "65+");
    await page.selectOption(".dy [name=sex]", "F");
    await page.selectOption(".dy [name=outcome]", "Fatigue");
    assert.match(await page.innerText("#dy-rate-title"), /Fatigue/);
    await page.click("#dy-reset");
    assert.match(await page.innerText("#dy-n"), /686 negative weeks/);
    await check("missing-assessments/", [320, 375, 700, 931, 1280]);
    await checkSources("missing-assessments");
    await page.goto(base + "missing-assessments/");
    await page.selectOption('[name="clock"]', "since_second");
    await page.selectOption('[name="delay"]', "28");
    await page.reload();
    assert.match(await page.innerText('#clinical [data-choice]:visible'), /Eight received/);
    assert.match(await page.innerText('#timing [data-choice]:visible'), /7 \/ 190,795/);
    await check("trial-day-zero/", [320, 375, 700, 931, 1280]);
    await checkSources("trial-day-zero");
    await page.goto(base + "trial-day-zero/");
    const choice = page.locator(".dz-selection:visible");
    assert.match(await choice.innerText(), /132 \/ 23,161/);
    await page.selectOption("[data-trial]:visible [data-pop]", "out");
    assert.match(await choice.innerText(), /44 \/ 906/);
    await page.selectOption("[data-trial]:visible [data-follow]", "d27");
    await page.click('[data-dz-product="Moderna"]');
    await page.reload();
    assert.match(await choice.innerText(), /12 \/ 893/);
    await page.selectOption("[data-trial]:visible [data-pop]", "to_unblind");
    assert.match(await choice.innerText(), /858 \/ 15,166/);
    await page.click("[data-trial]:visible [data-clear]");
    await page.selectOption("[data-trial]:visible [data-follow]", "d0");
    assert.match(await choice.innerText(), /299 \/ 15,180/);
    await page.click('[data-dz-product="AstraZeneca"]');
    await page.selectOption("#dz-az", "3");
    await page.reload();
    assert.match(await page.innerText("[data-az-index]:visible"), /9,315/);
    await page.click("#dz-all");
    assert.equal(await page.locator("[data-az-index]:visible").count(), 10);
    await page.goBack();
    assert.equal(await page.locator("[data-az-index]:visible").count(), 1);
    console.log("Trial arm counts, inclusions, early windows, unblinding and shared links passed");
    await check("trial-data/", [320, 375, 700, 931, 1280]);
    await checkSources("trial-data");
    await page.locator('[data-product="Moderna"]').click();
    await page.reload();
    assert.match(await page.innerText("[data-findings]:visible"), /799 symptomatic/);
    await page.click('[data-findings]:visible a[href="#reactions"]');
    assert.match(await page.innerText("#reactions"), /1,410 \/ 1,428/);
    assert.match(await page.innerText("#reactions"), /same participant/);
    assert.match(await page.innerText("#reactions"), /18,919,285 numeric entries/);
    await page.locator('[data-findings]:visible [data-area="Labs"]').click();
    assert.equal(await page.inputValue("#td-brand"), "Moderna");
    await page.fill("#td-find", "moderna-p301-s3-lb");
    await page.locator("#td-rows summary").first().click();
    assert.match(await page.innerText("#td-rows"), /LBSTRESN/);
    await page.click('#td-rows a[href*="record="]');
    await page.waitForSelector("#td-rows details[open]");
    assert.equal(await page.locator("#td-rows details").count(), 1);
    assert.match(await page.innerText("#td-rows details[open]"), /LBSTRESN/);
    assert.match(await page.locator('#td-rows a[target="_blank"]').getAttribute("href"), /2204342673532$/);
    await page.click("#td-reset");
    await page.selectOption("#td-state", "Unreviewed");
    assert.equal(await page.locator("#td-rows summary").count(), 10);
    await page.click("#td-next");
    assert.match(await page.innerText("#td-total"), /^11–20/);
    await page.click('#compare [data-maker="Pfizer"][data-area="Deaths"]');
    assert.equal(await page.inputValue("#td-brand"), "Pfizer");
    assert.equal(await page.inputValue("#td-area"), "Deaths");
    assert.equal(await page.inputValue("#td-state"), "Reviewed");
    await page.click('[data-product="AstraZeneca"]');
    assert.match(await page.innerText("[data-findings]:visible"), /20,302/);
    console.log("Trial data, clinical findings and file filters passed");
    await check("synthetic/", [320, 375, 700, 931, 1280]);
    await checkSources("synthetic");
    await page.selectOption("#sn-seed", "41");
    assert.equal(await page.innerText("#sn-equal"), "7 / 191");
    await page.selectOption("#sn-group", "blocks");
    await page.reload();
    assert.equal(await page.innerText("[data-scenario]:visible .sn-ratio b"), "1.47");
    await page.selectOption("#sn-status", "Review");
    assert.equal(await page.locator(".sn-row:visible").count(), 1);
    await page.click("#sn-reset");
    await page.fill("#sn-find", "Pfizer");
    assert.equal(await page.locator(".sn-row:visible").count(), 2);
    await page.click("#sn-reset");
    await page.click("#sn-more");
    assert.equal(await page.locator(".sn-row:visible").count(), 38);
    await page.locator('.sn-links a[href*="papers/?report=synthetic#library"]').click();
    await page.locator("#paper-results article").first().waitFor();
    assert.equal(await page.inputValue("#paper-filter-report"), "synthetic");
    console.log("Numerical screen, seed, scenario, files and sources passed");
    await check("fauci/", [320, 390, 780, 1280]);
    await checkSources("fauci");
    assert.equal(await page.locator(".af-check").count(), 19);
    await page.click('.af-options [data-label="Overstated"]');
    assert.equal(
      await page
        .locator('.af-check:visible:not([data-verdict="Overstated"])')
        .count(),
      0,
    );
    await page.click("#af-reset");
    await page.fill("#af-search", "myocarditis");
    assert.equal(await page.locator(".af-check:visible").count(), 2);
    await page.click("#af-reset");
    await page.click('.af-feature a[href="#deaths"]');
    await page.locator("#fd-heading").waitFor();
    await page.locator("#deaths .fd-card summary").click();
    assert.equal(await page.locator("#deaths .fd-tables tbody tr").count(), 12);
    await page.locator(".af-links a").first().click();
    await page.locator("#paper-results article").first().waitFor();
    assert.equal(await page.inputValue("#paper-filter-report"), "fauci");
    await page.goto(base);
    await page.keyboard.press("/");
    await page.fill("#find-text", "Fauci");
    await page.locator('#hits a[href*="/fauci/#"]').first().click();
    await page.locator(".af-check[open]").first().waitFor();
    assert.deepEqual(errors, []);
    console.log(
      "Public library filters, duplicate checks and private study submissions passed",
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

async function testPapers(page) {
  const view = (name) => page.locator("#paper-" + name);
  const checkPublic = async () => {
    const response = await page.request.get(base + "papers.php");
    assert.equal(response.status(), 200);
    return response.json();
  };
  const rendered = view("results").locator("article");
  await rendered.first().waitFor();
  assert.equal(await view("report").inputValue(), "public-statements");
  const { papers, reports } = await checkPublic();
  assert(papers.length > 10);
  assert.equal(await rendered.count(), 10);
  const first = await rendered.first().innerText();
  await view("next").click();
  assert.notEqual(await rendered.first().innerText(), first);
  await view("previous").click();
  assert.equal(await rendered.first().innerText(), first);

  const example = papers.find(
    (p) =>
      p.doi && p.reports.length && /^10\.[0-9]+\/[a-z0-9.\-_]+$/i.test(p.doi),
  );
  assert(example);
  const report = example.reports[0];
  assert(reports[report]);
  await view("filter-report").selectOption(report);
  await view("kind").selectOption(example.kind);
  await view("stages")
    .locator('[data-stage="' + example.stage + '"]')
    .click();
  await view("search").fill(example.doi.toUpperCase());
  const sample = rendered.filter({ hasText: example.title }).first();
  await sample.waitFor();
  const linked = sample
    .locator(".paper-links a")
    .filter({ hasText: reports[report] })
    .first();
  assert.equal(
    (
      await page.request.get(origin + (await linked.getAttribute("href")))
    ).status(),
    200,
  );
  assert(
    (await sample.locator("h3 a").getAttribute("href")).startsWith("https://"),
  );
  await view("search").fill("unmatched-lens-test-fixture-49376");
  assert.equal(await rendered.count(), 0);
  await view("reset").click();
  assert.equal(await rendered.count(), 10);

  // The duplicate check must run before exposing the remaining fields.
  assert(await view("details").isHidden());
  await view("source").fill("https://doi.org/" + example.doi.toUpperCase());
  await view("send").click();
  await view("answer").waitFor();
  assert.equal(await view("feedback").innerText(), "Already in the library");
  assert(await view("match").locator("h3 a").isVisible());
  await view("another").click();
  const synthetic = "10.9999/covid-lens-e2e";
  const testTitle =
    "Synthetic browser study for the COVID Lens submission workflow";
  const privateNote = "Check the denominators in this isolated test only.";
  await view("source").fill(synthetic);
  await view("send").click();
  await view("title").waitFor();
  await view("edit").click();
  assert(await view("details").isHidden());
  await view("send").click();
  await view("title").fill(example.title);
  await view("similar").waitFor();
  await view("title").fill(testTitle);
  await view("reason").fill(privateNote);
  assert(!(await view("form").evaluate((f) => f.checkValidity())));
  await view("consent").check();
  for (const width of [320, 390, 820, 1024, 1440]) {
    await page.setViewportSize({ width, height: 800 });
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth + 1,
      ),
    );
  }
  await view("send").click();
  await view("answer").waitFor();
  assert.equal(await view("feedback").innerText(), "Paper submitted");
  const publicCopy = JSON.stringify(await checkPublic());
  for (const privateValue of [testTitle, synthetic, privateNote])
    assert(!publicCopy.includes(privateValue));

  await view("another").click();
  await view("source").fill("https://doi.org/" + synthetic.toUpperCase());
  await view("send").click();
  await view("answer").waitFor();
  assert.equal(await view("feedback").innerText(), "Already submitted");
  assert.equal(await view("match").innerText(), "");
  assert(!(await page.locator("main").innerText()).includes(testTitle));
  assert(!(await page.locator("main").innerText()).includes(privateNote));
}
