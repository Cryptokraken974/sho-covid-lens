import { expect, test, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";

const endpoint = "/api/v1/synthesis";
const disposable =
  !process.env.LENS_TEST_URL && process.env.LENS_LIVE !== "1" && process.env.LENS_AUDIT_SEEDED !== "1";

async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  if (process.env.LENS_CAPTURE)
    await page.screenshot({
      path: process.env.LENS_CAPTURE + "/synthesis-" + name + ".png",
      fullPage: true,
      animations: "disabled",
    });
}

function button(page: Page, name: string) {
  return page.getByRole("button", { name, exact: true });
}

// Changes to a filter or model save an analysis. Never run these journeys on a shared archive.
if (disposable) {
  test.beforeEach(() => {
    expect(process.env.LENS_DATA_DIR).toBe(resolve("test-results/library"));
  });

  test("synthesis requires pinned inputs, a local origin and a saved export", async ({ request }) => {
    const { report } = await (await request.get(endpoint)).json();
    const data = { action: "run", claim: report.claim.id, settings: report.settings };
    expect((await request.get(endpoint + "?download=1")).status()).toBe(400);
    expect((await request.get(endpoint + "?uid=bad")).status()).toBe(400);
    expect((await request.post(endpoint, { data })).status()).toBe(400);
    expect(
      (
        await request.post(endpoint, {
          data: { ...data, basis: report.basis },
          headers: { origin: "https://example.com" },
        })
      ).status(),
    ).toBe(403);
    const stale = await request.post(endpoint, { data: { ...data, basis: "0".repeat(64) } });
    expect(stale.status()).toBe(422);
    expect((await stale.json()).error).toMatch(/evidence changed/i);
  });

  test("switch scales, inspect study denominators, apply a sensitivity analysis and reset", async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    await page.setViewportSize({ width: 1410, height: 980 });
    await page.goto("/");
    await button(page, "Synthesis").click();
    const total = page.locator(".fp-total");
    const counts = page.locator(".sy-totals");
    await expect(counts).toContainText("5,193");
    await expect(total).toContainText("1.07 [0.97, 1.19]");
    await expect(page.locator(".fp-study")).toHaveCount(2);
    await shot(page, "desktop");
    await page.getByRole("button", { name: /^ORCHID,/ }).click();
    await expect(page.locator(".sy-detail")).toContainText("25 / 241");
    await expect(page.locator(".sy-detail")).toContainText("242 randomized · 1 missing");
    await button(page, "Risk difference").click();
    await expect(total).toContainText("15.2 [−8.8, 39.2]");
    await expect(page.locator(".forest")).toContainText("per 1,000");
    await page.getByLabel("Pooling model").selectOption("random");
    await expect(total).toContainText("Random effects");
    await button(page, "As reported").click();
    await expect(page.locator(".forest")).toHaveCount(2);
    await expect(page.locator(".fp-title")).toHaveText([/Rate ratio/, /Odds ratio/]);
    await expect(total).toHaveCount(0);
    await button(page, "Risk ratio").click();
    await expect(total).toContainText("Common effect");
    await button(page, "Sensitivity").click();
    const scenarios = page.locator(".sy-scenarios > div");
    const bound = scenarios.filter({ hasText: "Missing events in control only" });
    await bound.getByText("Inputs").click();
    await expect(bound).toContainText("25/242 vs 26/237");
    await expect(bound.getByRole("button", { name: "Apply" })).toHaveCount(0);
    await shot(page, "sensitivity");
    await scenarios
      .filter({ hasText: "Without RECOVERY" })
      .getByRole("button", { name: "Apply" })
      .click();
    await expect(counts).toContainText("1 of 2");
    await expect(counts).toContainText("477");
    await button(page, "Forest plot").click();
    await expect(page.locator(".fp-study")).toHaveCount(1);
    await expect(page.locator(".fp-study")).toContainText("ORCHID");
    await expect(total).toHaveCount(0);
    await page.getByRole("link", { name: "Reset analysis" }).click();
    await expect(counts).toContainText("2 of 2");
    await button(page, "Studies").click();
    await page.getByLabel("Primary outcomes only").click();
    await expect(counts).toContainText("4,716");
    await expect(page.getByLabel("Include ORCHID")).toBeDisabled();
    await expect(page.getByLabel("Include ORCHID")).not.toBeChecked();
    await expect(page.getByLabel("Include RECOVERY")).toBeChecked();
    await shot(page, "primary");
    expect(errors).toEqual([]);
  });

  test("certainty decisions persist with a saved analysis and export the original report digest", async ({
    page,
  }) => {
    await page.goto("/?view=synthesis");
    await expect(page.locator(".fp-total")).toBeVisible();
    const save = button(page, "Save analysis");
    if (await save.isVisible()) await save.click();
    await expect(page.getByRole("link", { name: "Export JSON" })).toBeVisible();
    await expect(page).toHaveURL(/[?&]uid=[0-9a-f]{64}/);
    const uid = new URL(page.url()).searchParams.get("uid")!;
    await button(page, "Certainty").click();
    await button(page, "Add assessment").click();
    await button(page, "Save assessment").click();
    await expect(page.locator(".ce-field select:invalid")).toHaveCount(5);
    for (const domain of [
      "Risk of bias",
      "Inconsistency",
      "Indirectness",
      "Imprecision",
      "Publication bias",
    ]) {
      await page.getByLabel(domain, { exact: true }).selectOption("unclear");
      await page.getByLabel(domain + " reason", { exact: true }).fill("Synthetic review of " + domain);
    }
    await page.getByLabel("Overall certainty", { exact: true }).selectOption("low");
    await page.getByLabel("Reviewer", { exact: true }).fill("  Fixture reviewer  ");
    await page
      .getByLabel("Overall rationale", { exact: true })
      .fill("Incomplete search in this fixture.");
    await button(page, "Save assessment").click();
    await expect(page.locator(".ce-entry").first()).toContainText("Fixture reviewer");
    await page.reload();
    await expect(page.locator(".ce-entry").first()).toContainText("Incomplete search in this fixture.");
    await shot(page, "certainty");
    await button(page, "Forest plot").click();
    await button(page, "Risk difference").click();
    await expect(page.locator(".fp-title")).toContainText("per 1,000");
    await expect(page.locator(".sy-totals")).toContainText("Not assessed");
    await page.getByLabel("Analysis history").selectOption(uid);
    await expect(page.locator(".fp-total")).toContainText("1.07 [0.97, 1.19]");
    await expect(page.locator(".sy-totals")).toContainText("Low");
    const downloading = page.waitForEvent("download");
    await page.getByRole("link", { name: "Export JSON" }).click();
    const raw = await readFile(await (await downloading).path(), "utf8");
    const bundle = JSON.parse(raw);
    expect(bundle.uid).toBe(uid);
    expect(bundle.ratings[0]).toMatchObject({ uid, reviewer: "Fixture reviewer", level: "low" });
    expect(bundle.ratings[0].domains).toHaveLength(5);
    // Pass the raw JSON to Python. JS serialization can change numeric spellings.
    execFileSync(
      "python3",
      [
        "-B",
        "-c",
        "import json,sys,hashlib; from lens.archive import encode; d=json.load(sys.stdin); assert hashlib.sha256(encode(d['report']).encode()).hexdigest()==d['uid']",
      ],
      { input: raw },
    );
  });

  test("phone layout keeps corrected credible intervals separate from retractions", async ({ page }) => {
    await page.goto("/?view=synthesis");
    await expect(page.locator(".fp-total")).toBeVisible();
    await button(page, "Switch to dark mode").click();
    for (const width of [1150, 940, 820, 781, 620, 390, 320]) {
      await page.setViewportSize({ width, height: 820 });
      await shot(page, String(width));
    }
    const question = page.locator(".sy-mobile select");
    await question.selectOption("ivermectin-recovery");
    await expect(page.getByRole("group", { name: /Hazard ratio, 95% credible/ })).toBeVisible();
    await expect(page.locator(".fp-study")).toContainText("1.02 [0.92, 1.12]");
    await expect(page.locator(".sy-totals")).toContainText("1,432");
    await expect(page.locator(".fp-total")).toHaveCount(0);
    await question.selectOption("hcq-clearance");
    await expect(page.locator(".sy-empty")).toContainText(/retracted/i);
    await expect(page.locator(".forest")).toHaveCount(0);
    await button(page, "Inspect study selection").click();
    await expect(page.getByLabel(/Include Gautret/)).toBeDisabled();
    await shot(page, "retracted");
  });
  test("create a reviewed question and quarantine a later source revision", async ({ page }) => {
    const seed = (change = false) =>
      execFileSync("python3", [
        "-B",
        "-c",
        `import sys
sys.path.insert(0,"tests")
from test_protocol import paper,trial,study
for i in [1,2]:
    key=f"NCT1234050{i}"
    trial(study(key))
    text=f"Study {i} {key} observed 7/90 and 11/100."
    paper(text+(" Updated." if i==1 and ${change ? "True" : "False"} else ""),pmid=f"913{i}")`,
      ]);
    seed();
    await page.goto("/?view=synthesis");
    await page.getByText("New question", { exact: true }).click();
    const form = page.locator("form");
    await expect(form).toBeVisible();
    for (const [label, value] of Object.entries({
      "Short label": "Fixture admissions",
      Intervention: "Fixture treatment",
      "Research question": "Did admissions differ?",
      Population: "Synthetic adults",
      "Binary outcome": "Admission",
      "Follow-up": "14 days",
      Reviewer: "Synthetic reviewer",
      Rationale: "Training calculation from two synthetic trials.",
    }))
      await form.getByLabel(label, { exact: true }).fill(value);
    await form.getByLabel("Better outcome", { exact: true }).selectOption("lower");
    for (const i of [1, 2]) {
      const group = form.getByRole("group", { name: "Study " + i, exact: true });
      await group
        .getByLabel("Saved report", { exact: true })
        .selectOption("913" + i + ":NCT1234050" + i);
      for (const [label, value] of Object.entries({
        "Study name": "Synthetic " + i,
        Comparator: "Control",
        "Source location": "Abstract paragraph 1",
        "Treatment events": "7",
        "Treatment analyzed": "90",
        "Control events": "11",
        "Control analyzed": "100",
      }))
        await group.getByLabel(label, { exact: true }).fill(value);
      await group.getByLabel("Outcome role", { exact: true }).selectOption("primary");
    }
    await page.setViewportSize({ width: 390, height: 810 });
    await shot(page, "form");
    await form.getByRole("checkbox", { name: /I confirm/ }).check();
    await button(page, "Create question").click();
    await expect(page.locator(".fp-total")).toBeVisible();
    await expect(page.locator(".sy-totals")).toContainText("380");
    await expect(button(page, "As reported")).toHaveCount(0);
    await expect(page.locator(".sy-detail")).toContainText("Abstract paragraph 1");
    await expect(page).toHaveURL(/claim=custom-[a-f0-9]{64}&uid=/);
    await expect(page.getByRole("link", { name: "Registration · v1" })).toHaveAttribute(
      "href",
      "?view=library&source=NCT12340501&v=1",
    );
    const pin = page.url();
    await page.reload();
    await expect(page.locator(".sy-manual")).toContainText("Synthetic reviewer");
    seed(true);
    await page.goto(pin);
    await expect(page.getByText("Archived analysis", { exact: true })).toBeVisible();
    await expect(button(page, "Risk difference")).toBeDisabled();
    await page.getByRole("link", { name: "Open current evidence" }).click();
    await expect(page.locator(".sy-totals")).toContainText("1 of 2");
    await expect(page.locator(".fp-total")).toHaveCount(0);
    await expect(page.locator(".fp-study")).toContainText("Synthetic 2");
  });
}
