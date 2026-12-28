import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";
test("cause-specific death data preserve source definitions and case selection", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/?view=dayzero&section=causes");
  const s = page.locator(".cs .vx-screen");
  const topic = (name: string) =>
    s.locator(".oa-nav").getByRole("button", { name, exact: true }).click();
  const pick = (name: string, value: string) =>
    s.getByRole("combobox", { name, exact: true }).selectOption(value);
  const chart = s.locator(".cs-forest");
  await expect(chart).toContainText("0.69 (0.57–0.83)");
  await expect(s.locator(".vx-pdf")).toHaveAttribute("href", "/static/causes-of-death.pdf");
  const bounds = await chart.locator(".cs-line i").first().boundingBox();
  expect(bounds?.width).toBeGreaterThan(200);
  await pick("Days after vaccination", "0–13");
  await expect(chart).toContainText("0.43 (0.32–0.57)");
  await pick("US cause of death", "All causes");
  await expect(chart).toContainText("0.31 (0.28–0.34)");
  await expect(s).toContainText("1.84 (1.05–3.21)");
  await topic("Autopsies");
  await expect(s).toContainText("8 of 8 cases");
  await pick("Product", "Pfizer");
  await pick("Sex", "Male");
  await pick("Dose", "2");
  await expect(s).toContainText("3 of 8 cases");
  await pick("Series", "Heidelberg");
  await expect(s).toContainText("12 hours");
  await pick("Series", "Bangkok");
  await expect(s).toContainText("25 of 25 cases");
  await pick("Age", "Under 40");
  await pick("Sex", "Female");
  await expect(s).toContainText("No case matches");
  await s.getByText("Reset filters").click();
  await expect(s).toContainText("25 of 25 cases");
  await page.setViewportSize({ width: 320, height: 780 });
  for (const [label, word] of [
    ["Clots & brain", "Guillain"],
    ["Unexplained deaths", "Ontario"],
    ["Data audit", "16,184"],
    ["Czech timing", "11,091"],
  ]) {
    await topic(label);
    await expect(s).toContainText(word);
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
    ).toBeLessThanOrEqual(1);
  }
  await page.reload();
  await expect(s.locator(".cs-count strong")).toHaveText("11,091");
  await pick("Vaccine", "Pfizer");
  await pick("Age in 2021", "12–17");
  await pick("Sex", "Male");
  await pick("Dose", "1");
  await expect(s.locator(".cs-count strong")).toHaveText("3");
  const done = page.waitForEvent("download");
  await s.getByText("Evidence JSON").click();
  const data = JSON.parse(await readFile(await (await done).path(), "utf8"));
  expect(data.thai.cases).toHaveLength(28);
  expect(data.tables.england).toHaveLength(88);
  expect(errors).toEqual([]);
});
