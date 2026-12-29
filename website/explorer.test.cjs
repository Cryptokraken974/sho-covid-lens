// Run after website/build.py. Only the local, public static build is exercised.
const { chromium } = require("../research/node_modules/playwright");
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { setTimeout: pause } = require("node:timers/promises");

const host = "127.0.0.1:" + (21000 + Math.floor(Math.random() * 20000));
const base = "http://" + host + "/covid19/";
const root = path.resolve(__dirname, "../dist");
const server = spawn("php", ["-S", host, "-t", root], { stdio: "ignore" });

async function csv(page, selector) {
  const wait = page.waitForEvent("download");
  await page.locator(selector).click();
  const file = await wait;
  const text = fs
    .readFileSync(await file.path(), "utf8")
    .replace(/^\uFEFF/, "");
  const [header, ...rows] = text
    .trimEnd()
    .split(/\r?\n/)
    .map((line) =>
      Array.from(line.matchAll(/(?:^|,)("(?:[^"]|"")*"|[^,]*)/g), (match) =>
        match[1].replace(/^"|"$/g, "").replaceAll('""', '"'),
      ),
    );
  return rows.map((row) => {
    assert.equal(row.length, header.length, file.suggestedFilename());
    return Object.fromEntries(header.map((h, i) => [h, row[i]]));
  });
}

async function widths(page) {
  await page.evaluate(() => document.fonts.ready);
  for (const width of [320, 375, 640, 768, 851, 920, 1161, 1420]) {
    await page.setViewportSize({ width, height: 840 });
    const extra = await page.evaluate(() => {
      const bad = [];
      if (document.documentElement.scrollWidth > innerWidth + 1)
        bad.push(
          "page +" + (document.documentElement.scrollWidth - innerWidth),
        );
      for (const el of document.querySelectorAll(
        ".rp-card,.rp-line,.segments button,.cohorts button,.mx-pair,.plot-row,.mx-line,.mx-grid,.chart-guide,.explorer-links a",
      )) {
        if (el.scrollWidth > el.clientWidth + 1)
          bad.push(
            el.className +
              " " +
              el.textContent.slice(0, 30) +
              " +" +
              (el.scrollWidth - el.clientWidth),
          );
      }
      return bad;
    });
    assert.deepEqual(
      extra,
      [],
      page.url() + " at " + width + "px: " + extra.join(", "),
    );
  }
}

async function mortality(page) {
  const loc = (s) => page.locator(s);
  const loaded = () => loc("#mx-display").waitFor();
  const source = async (id) => {
    await loc('[data-cohort="' + id + '"]').click();
    await loaded();
  };
  const filter = async (options) => {
    for (const [k, v] of Object.entries(options)) {
      await loc("#mx-" + k).selectOption(v);
      await loaded();
    }
  };
  const counts = async (...values) => {
    const actual = await loc("#mx-rates .mx-line small").allTextContents();
    assert.deepEqual(
      actual.flatMap((s) =>
        s.match(/[\d,]+/g).map((n) => Number(n.replaceAll(",", ""))),
      ),
      values,
      page.url() + " " + actual,
    );
  };
  const rates = async (...values) =>
    assert.deepEqual(
      await loc("#mx-rates .mx-line strong").allTextContents(),
      values,
    );

  await page.goto(base + "mortality/");
  await loaded();
  assert(await loc("#mx-prior").isDisabled());
  assert(await loc("#mx-health").isDisabled());
  await widths(page);
  await loc('[data-piece="0"]').press("Enter");
  await counts(61, 18157417, 109828, 2934508364);
  assert(
    await loc('[data-piece="0"]').evaluate((b) => document.activeElement === b),
  );
  assert.match(
    await loc("#mx-overlap").textContent(),
    /1 vaccinated person-day/,
  );
  const [day] = await csv(page, "#mx-csv");
  assert.equal(day.window, "0");
  assert.equal(day.dose, "Latest");
  assert.equal(day["Vaccinated Deaths"], "61");
  assert.equal(day["Unmatched vaccinated time"], "1");
  assert(Math.abs(Number(day["Vaccinated rate"]) - 3.3411293 * 0.36525) < 1e-6);
  assert(Math.abs(Number(day["Rate ratio"]) - 0.0337946) < 1e-6);
  await filter({ window: "0–13" });
  await counts(4373, 254152472, 117505, 3151997732);
  await filter({ dose: "First", window: "0" });
  await counts(19, 6552127, 89180, 2383321534);
  await filter({
    product: "Moderna",
    age: "60–69",
    sex: "Female",
    period: "2022 H1",
    window: "0–13",
    dose: "Dose 3",
    method: "crude",
  });
  await counts(3, 247972, 1102, 19578729);
  await rates(
    ((3 * 365250) / 247972).toFixed(2),
    ((1102 * 365250) / 19578729).toFixed(2),
  );
  await loc("[data-split=dose]").press("Space");
  await loc("[data-mx-format=table]").click();
  assert.equal(await loc("#mx-rows tbody tr").count(), 5);
  await widths(page);
  const link = page.url();
  await loc("[data-copy]").click();
  await page.waitForFunction((url) => window.copiedURL === url, link);
  await page.reload();
  await loaded();
  assert.equal(page.url(), link);
  await counts(3, 247972, 1102, 19578729);
  assert.equal(await loc("#mx-method").inputValue(), "crude");
  assert.equal(await loc("#mx-rows tbody tr").count(), 5);
  await loc("#mx-reset").click();
  await filter({ product: "AstraZeneca", dose: "Dose 4", window: "0" });
  assert.match(await loc(".mx-missing").textContent(), /No published/);
  const [unavailable] = await csv(page, "#mx-csv");
  assert.equal(unavailable.Status, "Unavailable");
  assert.equal(unavailable["Vaccinated rate"], "");
  console.log(
    "Daily counts, matched and crude rates, CSV, keyboard and shared state passed",
  );

  await source("weekly");
  await loc("#mx-reset").click();
  assert(await loc("#mx-prior").isDisabled());
  assert.equal(await loc("#mx-prior").inputValue(), "Recorded positive");
  await filter({ age: "87–101" });
  await counts(152, 64189, 99, 59159);
  await rates("135.76", "70.31");
  await widths(page);
  assert.equal(await loc(".mx-rr strong").textContent(), "1.93");
  assert.match(await loc(".mx-rr").textContent(), /1\.39.*2\.67/);
  const [weekly] = await csv(page, "#mx-csv");
  assert.equal(weekly["Time unit"], "person-weeks");
  assert.equal(weekly.health, "0");
  for (const [health, rate, control] of [
    ["1", "199.69", "225.88"],
    ["2", "239.10", "304.95"],
    ["3", "273.20", "386.59"],
    ["4", "279.67", "386.45"],
    ["5+", "329.28", "489.17"],
  ]) {
    await filter({ health });
    await rates(rate, control);
  }
  await filter({ health: "1", age: "97–101", sex: "Male", product: "Pfizer" });
  await rates("0", "0");
  assert.equal(await loc(".mx-rr strong").textContent(), "—");
  await loc("[data-split=period]").click();
  assert.match(await loc('[data-piece="2022 H1"]').textContent(), /No overlap/);
  await loc('[data-piece="2022 H1"]').click();
  assert.match(await loc(".mx-missing").textContent(), /No shared observation/);
  assert.match(
    await loc("#mx-overlap").textContent(),
    /104 vaccinated person-weeks/,
  );
  await loc("[data-split=age]").click();
  const [noOverlap] = await csv(page, "#mx-csv");
  assert.equal(noOverlap.Status, "No overlap");
  assert.equal(noOverlap["Vaccinated rate"], "");
  assert.equal(noOverlap["Unmatched vaccinated deaths"], "1");
  console.log("All six DCCI scores, zero events and absent overlap passed");

  await source("trials");
  await loc("#mx-reset").click();
  assert(await loc("#mx-method").isHidden());
  await counts(16, 3154453, 23159, 15, 3106918, 23158);
  await filter({
    age: "18–39",
    sex: "Female",
    period: "2020",
    window: "0–13",
    dose: "Dose 2",
    health: "None recorded",
    prior: "Baseline negative",
  });
  await counts(0, 23345, 1670, 0, 25519, 1825);
  await filter({ product: "Moderna" });
  await counts(0, 14756, 1054, 0, 14952, 1068);
  await widths(page);
  const [trial] = await csv(page, "#mx-csv");
  assert.equal(trial.Status, "Available");
  assert.equal(trial["Rate ratio"], "");
  assert.equal(trial["Placebo arm rate"], "0");
  assert.equal(trial["Vaccine N"], "1054");
  await filter({ prior: "Baseline positive" });
  assert.match(await loc(".mx-missing").textContent(), /No published/);
  await loc("#mx-reset").click();
  await filter({ product: "Moderna", dose: "Dose 2", window: "0" });
  await counts(0, 14727, 14727, 0, 14635, 14635);
  console.log("Both placebo trials and all eight simultaneous filters passed");
}

async function infections(page) {
  const loc = (s) => page.locator(s);
  const pick = (k) => loc('[data-example="' + k + '"]').click();
  const row = (k) => loc('[data-row="' + k + '"]');
  const rates = async (...expected) =>
    assert.deepEqual(
      await loc("#rp-rates .rp-summary-label strong").allTextContents(),
      expected,
      page.url(),
    );
  const empty = "—";
  await page.goto(base + "flu/");
  await loc("#rp-ready").waitFor();
  await widths(page);
  await rates("2,100", "562", "360", empty, "830", "176");
  assert.match(await loc("#rp-advice").textContent(), /excess deaths/);
  assert.equal(await loc(".rp-point").count(), 9);
  await loc("#rp-inventory summary").click();
  assert.equal(await loc("#rp-inventory tbody tr").count(), 28);
  assert.equal(await loc("#rp-inventory a").count(), 55);
  await widths(page);
  await loc("#rp-inventory summary").click();
  const dataset = await csv(page, 'a[href="rates.csv"]');
  assert.equal(dataset.length, 324);
  assert.equal(new Set(dataset.map((r) => r.id)).size, 28);
  for (const r of dataset) {
    assert.match(r.unit, /100,000 estimated infections/);
    assert.match(r.url, /^https:\/\//);
    assert(r.definition && r.method && r.note && r.value !== "");
    if (r.lo) assert(+r.lo <= +r.value && +r.value <= +r.hi);
  }
  await row("20–29").press("ArrowDown");
  await page.keyboard.press("Enter");
  assert(await row("30–39").evaluate((b) => b === document.activeElement));
  await rates("590", "155", "76", empty, empty, empty);
  assert.match(await loc("#rp-sources").textContent(), /994 \/ 169,000/);
  await loc("#rp-scale").click();
  assert.equal(await loc("#rp-scale").getAttribute("aria-pressed"), "false");
  await loc("[data-group=period]").click();
  assert.equal(await loc(".rp-point").count(), 4);
  await row("nl-covid-3").click();
  assert.equal(await loc("#rp-covid").inputValue(), "nl-covid-3");
  await pick("qatar");
  await rates("1,310", "562", "160", empty, "18.5", "176");
  await loc("[data-outcome=death]").press("Space");
  assert(await loc("#rp-scale").isHidden());
  await row("0–9").click();
  await rates("806", "957", "44", empty, "0", empty);
  const download = await csv(page, "#rp-download");
  assert.equal(download[2].value, "0");
  assert.equal(download[2].infections, "");
  assert.equal(download[5].value, "");
  assert.equal(download[5].status, "Unavailable");
  assert(download.some((r) => r.age === "80+" && r.value === "1757.6"));
  await pick("uae");
  await rates(empty, "562", empty, empty, "161", "176");
  await row("uae-ifr-20200415").click();
  await rates(empty, "562", empty, empty, "246", "176");
  await loc("#rp-covid").selectOption("qatar-ifr-20200715");
  await rates(empty, "562", empty, empty, "61", "176");
  await pick("sex");
  await row("Male").click();
  await rates("1,905", empty, "485", empty, "454", empty);
  await loc("#rp-age").selectOption("18–39");
  await rates(empty, empty, empty, empty, empty, empty);
  assert.match(await loc("#rp-advice").textContent(), /Neither source/);
  await pick("risk");
  await rates(empty, empty, empty, empty, "50.3", empty);
  await row("Recorded comorbidity").click();
  await rates(empty, empty, empty, empty, "412", empty);
  await loc("#rp-health").selectOption("No recorded comorbidity");
  await loc("#rp-sex").selectOption("Female");
  await rates(empty, empty, empty, empty, "25.2", empty);
  await widths(page);
  await pick("fluRisk");
  await row("High medical risk").click();
  await rates(empty, "840", empty, empty, empty, "550");
  await pick("kids");
  await loc("#rp-health").selectOption("No recorded comorbidity");
  await rates("89.8", empty, "8.85", empty, "0.9835", empty);
  await pick("icu");
  await rates("1,310", empty, "160", "17.5", "18.5", empty);
  assert.match(await loc("#rp-explanation").textContent(), /high-dependency/);
  await row("eng-flu-2012").click();
  await rates("1,310", empty, "160", "8.41", "18.5", empty);
  await widths(page);
  await pick("hk");
  await rates("981", "1,019", empty, empty, "33.9", "78.7");
  await loc("[data-format=table]").click();
  assert.equal(await loc("#rp-plot tbody tr").count(), 5);
  await widths(page);
  const link = page.url();
  await loc("[data-copy]").click();
  await page.waitForFunction((url) => window.copiedURL === url, link);
  await page.reload();
  await loc("#rp-ready").waitFor();
  assert.equal(page.url(), link);
  assert.equal(await loc("#rp-plot tbody tr").count(), 5);
  const periods = (await csv(page, "#rp-download")).filter(
    (r) => r.view === "period",
  );
  assert.equal(periods.length, 5);
  assert.equal(periods.find((r) => r.id === "hk-h3n2-2-3").events, "409");
  assert.equal(
    periods.find((r) => r.id === "hk-h3n2-2-3").infections,
    "520000",
  );
  await loc("#rp-reset").click();
  await rates("2,100", "562", "360", empty, "830", "176");
  await loc("[data-group=sex]").click();
  assert(await loc(".rp-empty").isVisible());
  await loc("[data-group=age]").click();
  // All study switches must initialise to a published group for that virus.
  for (const k of ["covid", "flu"]) {
    const select = loc("#rp-" + k);
    for (const id of await select
      .locator("option")
      .evaluateAll((opts) => opts.map((o) => o.value))) {
      await select.selectOption(id);
      const series = k === "covid" ? "cov" : "infl";
      assert.notEqual(
        await loc(
          "[data-outcome][aria-pressed=true] ." + series + " strong",
        ).textContent(),
        empty,
        id,
      );
      assert.equal(await loc('#rp-plot circle[cx*="NaN"]').count(), 0);
    }
  }
  console.log(
    "All 28 study periods, infection rates, missing profiles, ICU/HDU, intervals and downloads passed",
  );
}

async function flu(page) {
  await page.goto(base + "flu/emergency/");
  const views = JSON.parse(
    await page.locator(".chart-panel").getAttribute("data-views"),
  );
  assert.equal(views.length, 3);
  assert.deepEqual(
    views[0].rows.map((r) => [r.value, r.secondary]),
    [
      [2.9, 1],
      [7.9, 2.5],
    ],
  );
  for (const [index, view] of views.entries()) {
    await page.locator("[data-view]").nth(index).press("Enter");
    assert.equal(await page.locator(".takeaway").textContent(), view.sentence);
    assert(view.sentence.length > 30);
    assert.equal(await page.locator(".plot-row").count(), index ? 5 : 2);
    await widths(page);
    await page.locator(".plot-row").first().press("ArrowDown");
    assert(
      (await page.locator(".chart-focus").textContent()).includes(
        view.rows[1].label,
      ),
    );
    await page.locator("[data-display=table]").click();
    assert.equal(
      await page.locator(".chart-body tbody tr").count(),
      view.rows.length,
    );
    const rows = await csv(page, ".csv");
    assert.equal(rows.length, view.rows.length);
    assert.equal(rows[0].URL, view.url);
    assert.deepEqual(
      rows.map((r) => [+r["COVID-19"], +r["Seasonal flu"]]),
      view.rows.map((r) => [r.value, r.secondary]),
    );
    await page.locator("[data-display=plot]").click();
  }
  console.log(
    "Flu and COVID-19 chart panels, explanations, arrow navigation and CSV passed",
  );
}

async function run() {
  for (let i = 0; i < 40; ++i) {
    if (server.exitCode !== null) throw Error("Cannot start loopback server");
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
    const page = await browser.newPage();
    page.setDefaultTimeout(5000);
    // Verify copy-link content without touching the system clipboard.
    await page.addInitScript(() => {
      Object.defineProperty(navigator, "clipboard", {
        value: {
          writeText: async (value) => {
            window.copiedURL = value;
          },
        },
      });
    });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
    page.on("request", (r) => {
      if (/^https?:/.test(r.url()) && !r.url().startsWith(base))
        errors.push(r.url());
    });
    await page.goto(base);
    await widths(page);
    assert.deepEqual(
      await page
        .locator(".explorer-links a")
        .evaluateAll((links) => links.map((a) => a.href)),
      [base + "mortality/", base + "flu/"],
    );
    await mortality(page);
    await infections(page);
    await flu(page);
    assert.deepEqual(errors, []);
    console.log("Responsive layouts passed at widths from 320 to 1420 pixels");
  } finally {
    await browser.close();
  }
}
run()
  .catch((e) => {
    console.error(e);
    process.exitCode = 1;
  })
  .finally(() => server.kill());
