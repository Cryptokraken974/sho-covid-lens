import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";
test("blinded day-zero deaths and coverage stay separate from population reanalysis", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/?view=fatality");
  await page.getByRole("link", { name: /All-cause deaths/ }).click();
  const s = page.locator(".dz .vx-screen");
  const tab = (name: string) => s.locator(".vx-tabs").getByRole("button", { name, exact: true }).click();
  const pick = (k: string, v: string) =>
    s.getByRole("combobox", { name: k, exact: true }).selectOption(v);
  const primary = s.locator("table").first();
  await expect(primary).toContainText("4 / 12,783");
  await expect(primary).toContainText("0.184–5.31");
  await expect(primary).toContainText("7 / 8,036");
  await pick("Follow-up", "0–13");
  await expect(primary).toContainText("2 / 8,019");
  await expect(s.locator(".dz-forest")).toContainText("No deaths observed");
  await pick("Prior infection test", "Baseline positive");
  await pick("Follow-up", "Blinded");
  await expect(primary).toContainText("0 / 374");
  await pick("Age at entry", "12–17");
  await expect(primary).toContainText("Unavailable");
  await tab("Exact dates");
  await expect(s.locator(".dz-large")).toContainText("0.446");
  await pick("Days since dose", "0");
  await expect(s.locator(".dz-bars")).toContainText("19 deaths");
  await pick("Vaccine", "AstraZeneca");
  await expect(s.locator(".dz-bars")).toContainText("2 deaths");
  await pick("Exposure", "Dose 2");
  await page.reload();
  await expect(s.getByLabel("Exposure", { exact: true })).toHaveValue("Dose 2");
  await tab("Prior infection");
  await expect(s).toContainText("7,800,263");
  await expect(s.locator(".dz-large")).toContainText("0.802");
  await s.getByText("Inspect the oldest group by period").click();
  await expect(s.locator(".dz-large")).toContainText("1.53");
  await expect(primary).toContainText("2023 H2");
  await pick("Prior infection rule", "Pre-rollout");
  await expect(s).toContainText("374,235");
  await expect(s.locator(".dz-large")).toContainText("1.6");
  await tab("First 14 days");
  await expect(s).toContainText("1,553 deaths");
  await tab("Germany");
  await expect(primary).toContainText("161,299");
  await tab("Other revisions");
  await expect(primary).toContainText("15,799");
  await tab("Methods & data");
  await s.getByLabel("Find a source").fill("cz-meta");
  await expect(s).toContainText("53 fields");
  const dl = page.waitForEvent("download");
  await s.getByText("Evidence JSON").click();
  const data = JSON.parse(await readFile(await (await dl).path(), "utf8"));
  expect(data.trials.length).toBe(2);
  expect(data.daily.stats.rows).toBe(11028372);
  expect(data.weekly.stats.cohort).toBe(1419828);
  expect(data.weekly.preRollout.stats.cohort).toBe(374235);
  expect((await page.request.get("/static/day-zero-mortality.pdf")).headers()["content-type"]).toContain(
    "pdf",
  );
  expect(errors).toEqual([]);
});
test("day-zero mobile navigation and malformed filters", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/?view=dayzero&section=constructor&health=bad");
  const s = page.locator(".dz .vx-screen");
  await expect(s.getByLabel("Health screen")).toHaveValue("None recorded");
  for (const b of await s.locator(".vx-tabs button").all()) {
    await b.click();
    await expect(b).toHaveAttribute("aria-pressed", "true");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(361);
  }
  await page
    .getByRole("navigation", { name: "Primary" })
    .getByRole("button", { name: "Mortality" })
    .click();
  await expect(page.locator(".ft-hero")).toBeVisible();
  await expect(page.locator(".dz")).toHaveCount(0);
});
