import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";
import type { Series } from "../app/comparison";

test("vaccine comparison separates populations, timing, conditions and denominators", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/?view=fatality");
  await page.getByRole("link", { name: /Vaccine comparison/ }).click();
  const s = page.locator(".cp .vx-screen");
  const tab = (name: string) => s.locator(".vx-tabs").getByRole("button", { name, exact: true }).click();
  const select = (label: string, value: string) =>
    s.getByLabel(label, { exact: true }).selectOption(value);
  await expect(s.locator(".cp-value")).toContainText("16 per million infections");
  await expect(s.locator(".cp-three")).toContainText("AstraZeneca");
  await expect(s.locator(".cp-plot i").first()).toBeVisible();
  await select("Sex", "Male");
  await expect(s.locator(".cp-warning")).toContainText("No male-specific");
  await select("Prior infection", "Previous infection");
  await expect(s.locator(".rw-card").last().locator("table").last().locator("tbody tr")).toHaveCount(6);
  await select("Infection period", "wave2");
  await expect(s.locator(".cp-ci")).toContainText("Upper");
  await select("Age band", "51–60");
  await expect(s.locator(".cp-value")).toContainText("739");
  await select("Death window", "60");
  await page.reload();
  await expect(s.locator(".cp-value")).toContainText("903");
  await tab("First 14 days");
  const table = s.getByRole("table", { name: "French matched cohorts" });
  await expect(table.locator("tbody tr")).toHaveCount(12);
  await expect(table).toContainText("198 / 7,161,658");
  await expect(table).toContainText("7–13");
  await expect(table).toContainText("1.04");
  await select("Dose", "2");
  await expect(table.locator("tbody tr")).toHaveCount(9);
  await expect(table).not.toContainText("7–13");
  await tab("Adverse events");
  await select("Product", "AstraZeneca");
  await expect(s).toContainText("75 / 24,900,000");
  await tab("Mortality");
  await expect(s.locator("table").first()).toContainText("-114 per million");
  await expect(s).toContainText("36,869 / 17,940,086");
  await tab("South Korea");
  await expect(s.locator(".cp-dotline").last().locator("b").first()).toHaveText("2");
  await expect(s.locator(".cp-dotline i")).toHaveCount(21);
  await tab("Immunity & ADE");
  await expect(s).toContainText("ADE incidence is unknown");
  await expect(s).toContainText("28 / 92");
  await tab("Cleveland & IFR");
  await expect(s).toContainText("3.53");
  await select("Employee study", "2023–24");
  await expect(s).toContainText("0.81");
  await tab("Evidence");
  await select("Evidence series", "early-prior");
  await select("Prior infection", "Previous infection");
  await select("Exposure", "Moderna");
  await expect(s.locator("tbody tr")).toHaveCount(6);
  await select("Explore", "Findings");
  await expect(s.locator(".cp-check")).toHaveCount(21);
  await select("Explore", "Sources");
  await expect(s.locator(".cp-check")).toHaveCount(46);
  const download = page.waitForEvent("download");
  await s.getByText("Evidence JSON").click();
  const data = JSON.parse(await readFile(await (await download).path(), "utf8"));
  expect(data.manifest).toHaveLength(data.sources.length + 2);
  expect(data.series.reduce((n: number, t: Series) => n + t.rows.length, 0)).toBeGreaterThanOrEqual(930);
  expect(
    (await page.request.get("/static/covid-vaccine-comparison.pdf")).headers()["content-type"],
  ).toContain("pdf");
  expect(errors).toEqual([]);
});

test("comparison handles unsupported filters and phone widths", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/?view=comparison&age=75&section=constructor&period=invalid&dose=5");
  const s = page.locator(".cp .vx-screen");
  await expect(s.getByLabel("Age band")).toHaveValue("17–35");
  for (const button of await s.locator(".vx-tabs button").all()) {
    await button.click();
    await expect(button).toHaveAttribute("aria-pressed", "true");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(361);
  }
  await page.goto("/?view=comparison&section=data&series=constructor");
  await expect(s.getByLabel("Evidence series")).toHaveValue("review-ifr-wave1-30");
});
