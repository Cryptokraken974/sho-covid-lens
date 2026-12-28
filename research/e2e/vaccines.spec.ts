import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";
test("vaccine report shows cited records, filters and exports aggregates", async ({ page }) => {
  await page.goto("/?view=vaccines");
  const report = page.locator(".vx-screen");
  await expect(report.locator("h1")).toHaveText("COVID-19 vaccine audit");
  await expect(report.locator(".vx-entry h2")).toContainText("zero");
  await expect(report.locator(".vx-entry .vx-matrix")).toContainText("6 of 28");
  await report.locator(".vx-story").nth(1).click();
  await expect(report.locator(".vx-entry h2")).toContainText("adolescent");
  await expect(report.locator(".vx-refs a").first()).toHaveAttribute("href", /159157\/download#page=18/);
  await page.reload();
  await expect(report.locator(".vx-entry h2")).toContainText("adolescent");
  await report.getByRole("button", { name: "Participant data", exact: true }).click();
  await expect(report.locator(".vx-scroll button")).toHaveCount(14);
  await report.getByLabel("Search audit").fill("early disclosure");
  await expect(report.locator(".vx-scroll")).toContainText("Early disclosure");
  await report.getByRole("button", { name: "Participant flow" }).click();
  await expect(report.locator(".vx-trial")).toHaveCount(7);
  await report.locator(".vx-trial summary").first().click();
  await expect(report.locator(".vx-reasons").first()).toBeVisible();
  await report.getByRole("button", { name: "Calculations" }).click();
  await expect(report.locator(".vx-eq")).toHaveCount(16);
  await report.getByRole("button", { name: "Image review" }).click();
  await expect(report.locator(".vx-file")).toHaveCount(100);
  await report.getByRole("button", { name: "Source files" }).click();
  await expect(report.locator(".vx-file")).toHaveCount(77);
  const result = page.waitForEvent("download");
  await report.getByRole("button", { name: "Evidence JSON" }).click();
  const data = JSON.parse(await readFile(await (await result).path(), "utf8"));
  expect(data.aggregates.pfizer.unique_records_per_release).toBe(48091);
  expect(data.findings.length).toBe(106);
  expect(data.sources.length).toBe(77);
});
test("vaccine dashboard at narrow widths", async ({ page }) => {
  await page.goto("/?view=vaccines&entry=pfizer-imbalance");
  const report = page.locator(".vx-screen");
  await expect(report.locator(".vx-entry")).toContainText("22,085");
  for (const w of [320, 390, 700, 780, 825, 1011, 1160, 1420]) {
    await page.setViewportSize({ width: w, height: 820 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(w);
  }
  await page.setViewportSize({ width: 370, height: 820 });
  await report.getByRole("button", { name: "Source files" }).click();
  await report.locator(".vx-file summary").first().click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(370);
  await page.getByRole("button", { name: "Review desk" }).click();
  await expect(page.locator(".vx-screen")).toHaveCount(0);
});
