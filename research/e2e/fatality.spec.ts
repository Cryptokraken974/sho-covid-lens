import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";
import type { Series } from "../app/fatality";

test("mortality preserves age and period, denominators, study bounds and downloads", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/?view=fatality&age=7");
  const s = page.locator(".ft .vx-screen");
  const section = async (name: string) =>
    s.locator(".vx-tabs").getByRole("button", { name, exact: true }).click();
  await expect(s.locator(".ft-rate")).toContainText("0.0023%");
  await expect(s.locator(".ft-rate")).toContainText("23 deaths");
  await s.getByRole("slider").press("End");
  await expect(s.locator(".ft-rate")).toContainText("42.7856%");
  await page.reload();
  await expect(s.getByRole("slider")).toHaveValue("100");
  await section("Over time");
  await s.getByLabel("Age band", { exact: true }).selectOption("75+");
  await s.getByLabel("Survey midpoint").selectOption("2021-01-03");
  await expect(s.locator(".ft-output")).toContainText("16.95%");
  await expect(s).toContainText("0.0000153%");
  await section("Comorbidities");
  await expect(s).toContainText("1.527%");
  await expect(s).toContainText("Upper limit 0.004%");
  await s.getByLabel("Death window").selectOption("60");
  await expect(s).toContainText("1.806%");
  await expect(s.locator(".ft-matrix tbody td")).toHaveCount(50);
  await expect(s.locator(".ft-matrix tbody td").first()).toHaveText("*");
  await page.goBack();
  await expect(s.locator(".ft-output")).toContainText("16.95%");
  await section("Under 20");
  await expect(s).toContainText("11,629,407");
  await expect(s).toContainText("1,056,276");
  await section("Death records");
  await expect(s).toContainText("73,766");
  await s.getByLabel("Age group", { exact: true }).selectOption("0–64");
  await expect(s).toContainText("2,807");
  await s.getByLabel("Registration period", { exact: true }).selectOption("certificates-burden-2023q2");
  await expect(s.getByLabel("Recorded sex")).toHaveValue("Both");
  await expect(s).toContainText("140,145");
  await section("Diagnoses");
  await s.getByLabel("Find a diagnosis or group").fill("dementia");
  await expect(s).toContainText("1,114 / 15,272");
  await section("Findings");
  await s.getByText("Two kidney stages are missing from the counts").click();
  await expect(s.locator("details[open]")).toContainText("27,163");
  await s.locator("details[open] button").first().click();
  await expect(s.getByLabel("Evidence series")).toBeVisible();
  await s.getByLabel("Evidence series").selectOption("age-ward");
  await s.getByLabel("Age", { exact: true }).selectOption("75+");
  await s.getByLabel("Search group or date").fill("2023-02-12");
  await expect(s).toContainText("IFR_facet_ages · row 230");
  await expect(s.locator("tbody tr")).toHaveCount(1);
  const download = page.waitForEvent("download");
  await s.getByText("Evidence JSON").click();
  const file = JSON.parse(await readFile(await (await download).path(), "utf8"));
  expect(file.manifest).toHaveLength(file.sources.length);
  expect(file.series.reduce((k: number, t: Series) => k + t.rows.length, 0)).toBeGreaterThanOrEqual(
    3151,
  );
  expect((await page.request.get("/static/covid-mortality.pdf")).headers()["content-type"]).toContain(
    "pdf",
  );
  expect(errors).toEqual([]);
});

test("mortality handles invalid deep links and narrow screens", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/?view=fatality&section=data&series=constructor&sex=unlisted");
  const s = page.locator(".ft .vx-screen");
  await expect(s.getByLabel("Evidence series")).toHaveValue("age-global");
  for (const k of [
    "Age profile",
    "Over time",
    "Comorbidities",
    "Under 20",
    "Diagnoses",
    "Death records",
    "Findings",
    "All data",
  ]) {
    await s.locator(".vx-tabs").getByRole("button", { name: k, exact: true }).click();
    await expect(s.getByRole("button", { name: k, exact: true })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(361);
  }
  await page
    .getByRole("navigation", { name: "Primary" })
    .getByRole("button", { name: "Vaccines", exact: true })
    .click();
  await expect(page.locator(".rw-phases")).toBeVisible();
});
