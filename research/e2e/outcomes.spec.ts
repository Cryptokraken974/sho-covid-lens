import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";
test("population review connects both audit phases, preserves evidence and exports", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/?view=vaccines");
  await page.getByRole("link", { name: /Real-world outcomes/ }).click();
  const s = page.locator(".rw .vx-screen");
  await expect(s.locator("h1")).toHaveText("Real-world vaccine outcomes");
  const lastWeek = s.getByRole("button", { name: "Show ≥25 weeks" });
  await expect(lastWeek).toHaveCSS("background-color", "rgba(0, 0, 0, 0)");
  await lastWeek.click();
  await expect(s.locator(".rw-choice")).toContainText("AstraZeneca -2.7%");
  await s.getByText("Compare the three vaccines").click();
  await expect(s).toContainText("95.04%");
  await s.getByLabel("Trial record").selectOption("az");
  await s.getByLabel("Variant", { exact: true }).selectOption("delta");
  await expect(s.locator(".rw-trial")).toContainText("70.43%");
  await page.reload();
  await expect(s.getByLabel("Trial record")).toHaveValue("az");
  await expect(s.getByLabel("Variant", { exact: true })).toHaveValue("delta");
  await s.getByRole("button", { name: "Safety", exact: true }).click();
  await expect(s.locator(".rw-bars")).toContainText("97 / million");
  await s.getByText("A second population", { exact: false }).click();
  await expect(s).toContainText("183.9");
  await page.goBack();
  await expect(s.locator(".rw-bars")).toBeVisible();
  await s.getByRole("button", { name: "Estimates", exact: true }).click();
  await s.getByLabel("Exposure", { exact: true }).selectOption("moderna");
  await s.getByLabel("Search evidence").fill("omicron");
  await s.getByLabel("Study", { exact: true }).selectOption("Andrews et al. 2022");
  await s.locator("details summary").first().click();
  await expect(s.locator("details[open]")).toContainText("Logistic regression");
  await s.getByText("Clear filters").click();
  await expect(s.locator(".rw-rows details")).toHaveCount(170);
  const result = page.waitForEvent("download");
  await s.getByText("Evidence JSON").click();
  const d = JSON.parse(await readFile(await (await result).path(), "utf8"));
  expect(d.estimates).toHaveLength(170);
  expect(d.findings).toHaveLength(21);
  expect(d.mortality.audit.rows).toBe(14040);
  expect(d.sources).toHaveLength(30);
  await s.getByText("Methods & sources", { exact: true }).click();
  await expect(s.locator(".rw-source")).toHaveCount(30);
  await page.getByRole("link", { name: /Trial audit/ }).click();
  await expect(page.locator(".vx-screen h1")).toHaveText("COVID-19 vaccine audit");
  expect(errors).toEqual([]);
});
test("mortality revision, safe strata and direct links", async ({ page }) => {
  await page.goto("/?view=outcomes&section=mortality");
  const s = page.locator(".rw-mortality");
  await expect(s).toContainText("17 of 20");
  await expect(s).toContainText("2,521,832");
  await expect(s).toContainText("1,300,249");
  await expect(s).toContainText("88.7 to 111.4");
  await s.getByLabel("Show Jan 2022", { exact: true }).click();
  await expect(s).toContainText("76.6");
  await s.getByLabel("Cause of death").selectOption("other");
  await s.getByLabel("Age group").selectOption("18-39");
  await s.getByLabel("Sex", { exact: true }).selectOption("Female");
  await expect(s.getByLabel("Cause of death")).toHaveValue("covid");
  await s.getByLabel("Inspect month").selectOption("2021-04");
  await expect(s).toContainText("<3");
  await expect(s).toContainText("ONS Table 4");
  await expect(s).not.toContainText(/NaN|Infinity|undefined/);
  await page.reload();
  await expect(s).toContainText("<3");
  await s.getByText("Reset comparison").click();
  await expect(s).toContainText("17 of 20");
  await page.goto("/?view=outcomes&section=findings&id=ons-shares");
  await expect(page.locator(".rw-split")).toContainText("30.24%");
  await page.getByText("Inspect the monthly data").click();
  await expect(s.getByLabel("Inspect month")).toHaveValue("2023-05");
});
test("population review fits narrow screens across sections", async ({ page }) => {
  await page.goto("/?view=outcomes");
  const s = page.locator(".rw .vx-screen");
  for (const w of [320, 390, 780, 1020, 1366]) {
    await page.setViewportSize({ width: w, height: 890 });
    await s.locator(".vx-tabs").waitFor();
    for (const b of await s.locator(".vx-tabs button").all()) {
      await b.click();
      const width = await page.evaluate(() => document.documentElement.scrollWidth);
      expect(width, (await b.innerText()) + " at " + w).toBeLessThanOrEqual(w);
    }
  }
});
