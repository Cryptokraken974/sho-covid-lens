import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";
test("DCCI cohort, active product, record audit and bias scenarios", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/?view=dayzero&section=older");
  await page.getByRole("button", { name: "DCCI audit", exact: true }).click();
  const s = page.locator(".dc .vx-screen");
  const hero = s.locator(".dz-large");
  const pick = async (name: string, v: string) =>
    s.getByRole("combobox", { name, exact: true }).selectOption(v);
  const click = async (name: string) => s.getByRole("button", { name, exact: true }).click();
  await expect(hero).toContainText("1.93");
  await expect(s.locator("table").first()).toContainText("265,273");
  await s.locator(".dc-rates button").nth(1).click();
  await expect(hero).toContainText("0.88");
  await pick("Sex", "Male");
  await expect(hero).toContainText("1.00");
  await click("Reset filters");
  await pick("Vaccine", "Pfizer");
  await expect(hero).toContainText("2.29");
  await pick("Vaccine", "AstraZeneca");
  await pick("Current dose", "4");
  await pick("Vaccine attribution", "Current");
  await expect(hero).toContainText("No supported ratio");
  await page.reload();
  await expect(s.getByLabel("Current dose", { exact: true })).toHaveValue("4");
  await click("Record quality");
  await expect(s).toContainText("19");
  await expect(s).toContainText("1,387");
  await click("Bias calculator");
  const a = s.locator(".dc-answer strong");
  await expect(a).toHaveText("1.93");
  await click("48% missed");
  await expect(a).toHaveText("1.00");
  await click("66% vs 10% illness");
  await expect(a).toHaveText("1.00");
  await click("National rates");
  await expect(s).toContainText("12,658");
  await pick("Insured sex", "Male");
  await expect(s).toContainText("3,181");
  await click("Methods");
  await expect(s).toContainText("16,561");
  const download = page.waitForEvent("download");
  await click("Evidence JSON");
  const data = JSON.parse(await readFile(await (await download).path(), "utf8"));
  expect(data.rows.length).toEqual(10559);
  expect(data.diagnoses.control[0]).toEqual([true, 49056, 49056, 0]);
  expect(data.insured.inputRows).toBe(105902321);
  expect((await page.request.get("/static/dcci-mortality.pdf")).headers()["content-type"]).toContain(
    "pdf",
  );
  await page.setViewportSize({ width: 350, height: 800 });
  for (const name of [
    "Compare scores",
    "Record quality",
    "Bias calculator",
    "National rates",
    "Methods",
  ]) {
    await click(name);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(351);
  }
  expect(errors).toEqual([]);
});

test("DCCI follow-up uses documented events and leaves unsupported rates blank", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/?view=dayzero&section=dcci&panel=Follow-up");
  const s = page.locator(".dc .vx-screen");
  const click = async (name: string) => s.getByRole("button", { name, exact: true }).click();
  await expect(s.locator(".fu-hero")).toContainText("566 records");
  await expect(s.locator(".oa-callout")).toContainText("Not estimable");
  await expect(s).toContainText("687");
  await expect(s.locator(".vx-pdf")).toHaveAttribute("href", "/static/dcci-follow-up.pdf");
  await click("Matched only");
  await expect(s).toContainText("40,755");
  await click("End of 2022");
  await page.reload();
  await expect(s).toContainText("408");
  await expect(s.getByRole("button", { name: "Matched only" })).toHaveAttribute("aria-pressed", "true");
  const dl = page.waitForEvent("download");
  await click("Evidence JSON");
  const data = JSON.parse(await readFile(await (await dl).path(), "utf8"));
  expect(data.confirmed.ratio).toBeNull();
  expect(data.opening.stayedU.noLaterDeathOrDose).toEqual(463);
  expect(data.rows).toBeUndefined();
  expect((await page.request.get("/static/dcci-follow-up.pdf")).headers()["content-type"]).toContain(
    "pdf",
  );
  await page.setViewportSize({ width: 320, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(321);
  await click("Compare scores");
  await expect(s.locator(".vx-pdf")).toHaveAttribute("href", "/static/dcci-mortality.pdf");
  await click("Verify follow-up in 2022–23 →");
  await expect(s.locator(".fu-hero")).toBeVisible();
  expect(errors).toEqual([]);
});
