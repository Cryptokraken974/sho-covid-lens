import { expect, test, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
const api = "/api/v1/timeline";
const disposable =
  !process.env.LENS_TEST_URL && process.env.LENS_LIVE !== "1" && process.env.LENS_AUDIT_SEEDED !== "1";
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  if (process.env.LENS_CAPTURE)
    await page.screenshot({
      path: process.env.LENS_CAPTURE + "/timeline-" + name + ".png",
      animations: "disabled",
    });
}
test("timeline validates dates, saved identifiers and local writes", async ({ request }) => {
  for (const tail of [
    "?as_of=2020-02-31",
    "?uid=invalid",
    "?uid=" + "1".repeat(64) + "&as_of=2020-05-01",
    "?claim=a&claim=b",
    "?download=1",
    "?unknown=x",
  ])
    expect((await request.get(api + tail)).status()).toBe(400);
  const data = { action: "save", claim: "hcq-mortality", as_of: "2020-12-17" };
  expect((await request.post(api, { data })).status()).toBe(400);
  expect(
    (await request.post(api, { data, headers: { origin: "https://other.example" } })).status(),
  ).toBe(403);
  expect((await request.post(api, { data: { ...data, basis: "a".repeat(64) } })).status()).toBe(422);
  const d = await (await request.get(api + "?as_of=2020-06-15")).json();
  expect(d.report.active).toEqual([]);
  expect(d.report.records.map((r: { id: string }) => r.id)).toEqual(["recovery-announcement"]);
  expect(JSON.stringify(d.report)).not.toContain("orchid-final");
});
test("move between a decision, the public record then and subsequent reports", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.setViewportSize({ width: 1410, height: 975 });
  await page.goto("/");
  await button(page, "Timeline").click();
  await expect(page.locator(".tl-stats")).toContainText("5,193");
  await shot(page, "overview");
  await page.getByLabel("Cutoff date").fill("2020-06-15");
  const institution = page.locator(".tl-institution");
  await expect(institution).toContainText("Emergency authorization revoked");
  await expect(institution).toContainText("Limited emergency use");
  await expect(page.locator(".tl-body")).toContainText("Preliminary communication");
  await expect(page.locator(".tl-body")).not.toContainText("ORCHID");
  await button(page, "Later changes").click();
  await expect(page.locator(".tl-after")).toContainText("ORCHID");
  await button(page, "Compare with later research").click();
  await expect(page.locator(".tl-stats")).toContainText("5,193");
  await expect(institution).toContainText("Emergency authorization revoked");
  await button(page, "View at issue").click();
  await expect(page).toHaveURL(/as_of=2020-06-15/);
  await page.reload();
  await button(page, "Next event").click();
  await expect(page.getByLabel("Cutoff date")).toHaveValue("2020-06-17");
  await page.getByRole("slider").press("ArrowLeft");
  await expect(page).toHaveURL(/as_of=2020-06-16/);
  await expect(page.getByRole("slider")).toBeFocused();
  await button(page, "Full date range").click();
  await page.getByRole("slider").press("Home");
  await expect(page).toHaveURL(/as_of=2019-12-01/);
  await expect(page.locator(".tl-body")).toContainText("No linked institutional statement");
  expect(errors).toEqual([]);
});
test("compare published and corrected editions and inspect the retraction boundary on a phone", async ({
  page,
}) => {
  await page.goto("/?view=timeline&claim=ivermectin-recovery&as_of=2024-05-15");
  await expect(page.locator(".tl-stats")).toContainText("1,206");
  await expect(page.locator(".tl-body")).not.toContainText("1,432");
  for (const width of [1361, 1101, 985, 891, 781, 620, 450, 390, 320]) {
    await page.setViewportSize({ width, height: 870 });
    await shot(page, "width-" + width);
  }
  await button(page, "Later changes").click();
  await expect(page.locator(".tl-after")).toContainText("1,206 → 1,432");
  await page
    .locator('[data-source="activ-updated"]')
    .getByRole("button", { name: "Inspect this date" })
    .click();
  await expect(page.locator(".tl-stats")).toContainText("1,432");
  await expect(page.locator('[data-source="activ-updated"]')).toContainText("0.92, 1.12");
  await button(page, "Switch to dark mode").click();
  await shot(page, "corrected");
  await page.goto("/?view=timeline&claim=registry-mortality&as_of=2020-06-03");
  const count = page.locator(".tl-stats b").first();
  await expect(count).toHaveText("1");
  await expect(page.locator(".tl-body")).toContainText("Check editorial history");
  await button(page, "Next event").click();
  await expect(count).toHaveText("0");
  await expect(page.locator(".tl-body")).toContainText("Retraction");
  await shot(page, "withdrawal");
});

if (disposable) {
  test.beforeEach(() => expect(process.env.LENS_DATA_DIR).toBe(resolve("test-results/library")));
  test("pin evidence, appraise, export and preserve the original after a backfill", async ({ page }) => {
    await page.goto("/?view=timeline&claim=hcq-mortality&as_of=2021-01-01");
    await button(page, "Save snapshot").click();
    await expect(page).toHaveURL(/uid=[a-f0-9]{64}/);
    const pin = page.url();
    await button(page, "Appraise statement").click();
    const form = page.locator("form");
    await form.getByLabel("Evidence fit", { exact: true }).selectOption("mixed");
    await form.getByLabel("Evidence strength", { exact: true }).selectOption("low");
    await form.getByRole("checkbox", { name: /final report/ }).check();
    await form.getByLabel("Reasoning").fill("Synthetic rationale for this exact date.");
    await form.getByLabel("Counterpoint").fill("Other settings are outside this sample.");
    await form.getByLabel("Reviewer").fill("Test reviewer");
    await shot(page, "appraisal");
    await button(page, "Save appraisal").click();
    await expect(page.locator(".tl-assessment")).toContainText("Synthetic rationale");
    await page.reload();
    await expect(page.locator(".tl-assessment")).toContainText("Other settings");
    const waiting = page.waitForEvent("download");
    await page.getByRole("link", { name: "Export JSON" }).click();
    const file = await waiting;
    const payload = await readFile(await file.path(), "utf8");
    const doc = JSON.parse(payload);
    expect(doc.appraisals[0].sources).toEqual(["recovery-final"]);
    expect(doc.report.as_of).toBe("2021-01-01");
    expect(doc).not.toHaveProperty("later");
    execFileSync(
      "python3",
      [
        "-B",
        "-c",
        "import json,sys; from lens.synthesis import digest; d=json.load(sys.stdin); assert digest(d['report'])==d['uid']",
      ],
      { input: payload },
    );
    await button(page, "Add statement").click();
    await form.getByLabel("Statement type", { exact: true }).selectOption("statement");
    for (const [label, value] of Object.entries({
      Institution: "Research fixture",
      "Public release date": "2020-12-28",
      Title: "Synthetic policy entry",
      Summary: "A synthetic source used for a browser test.",
      Scope: "Synthetic only",
      "Source URL": "https://example.org/case",
      "Source location": "Section 1",
      Reviewer: "Test reviewer",
    }))
      await form.getByLabel(label, { exact: true }).fill(value);
    await form.getByRole("checkbox", { name: /I checked/ }).check();
    await button(page, "Add statement").click();
    await expect(page.locator(".tl-institution")).toContainText("Synthetic policy entry");
    await page.goto(pin);
    await expect(page.locator(".tl-warning").first()).toContainText("Archived snapshot");
    await expect(button(page, "Appraise statement")).toHaveCount(0);
    await page.getByRole("link", { name: "Open the updated record" }).click();
    await expect(page.locator(".tl-institution")).toContainText("Synthetic policy entry");
    await expect(page.locator(".tl-stats")).toContainText("Unassessed");
  });
  test("library extractions need edition evidence before historical use", async ({ page }) => {
    const id = execFileSync(
      "python3",
      [
        "-B",
        "-c",
        `import sys
sys.path.insert(0,"tests")
from test_questions import save,extraction
from lens.synthesis import dispatch
studies=[]
for i in [1,2]:
    nct=f"NCT1234070{i}"
    trial=save(nct)
    paper=save(f"918{i}",text=f"Trial {nct} reports six vs eight.")
    studies.append(extraction(paper,trial,nct,"primary"))
q=dict(label="Fixture release",topic="Drug",question="Events?",population="Adults",outcome="Test",horizon="Day 7",direction="lower",reviewer="Extractor",rationale="Synthetic",confirmed=True,studies=studies)
print(dispatch(dict(action="create",question=q))["claim"])`,
      ],
      { encoding: "utf8" },
    ).trim();
    await page.goto("/?view=synthesis&claim=" + id);
    await page.getByRole("link", { name: "Timeline", exact: true }).click();
    await expect(page.locator(".tl-stats b").first()).toHaveText("0");
    await button(page, "Verify release date").first().click();
    const form = page.locator("form");
    for (const [label, value] of Object.entries({
      "Public release date": "2020-06-01",
      "Source URL": "https://example.org/edition",
      "Source location": "First page",
      Reviewer: "Synthetic reviewer",
    }))
      await form.getByLabel(label, { exact: true }).fill(value);
    await form.getByRole("checkbox", { name: /I checked/ }).check();
    await button(page, "Record release").click();
    await expect(page.locator(".tl-stats b").first()).toHaveText("1");
    await expect(page.locator('[data-source="9181"]')).toContainText("6 / 50");
    await page.getByLabel("Cutoff date").fill("2020-05-31");
    await expect(page.locator(".tl-stats b").first()).toHaveText("0");
  });
}
