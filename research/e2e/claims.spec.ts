import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";
test("vaccine statements retain dates, corrections, comparisons and traceable exports", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/?view=vaccines");
  await page.getByRole("link", { name: /Public statements/ }).click();
  const s = page.locator(".cl .vx-screen");
  const section = (name: string) =>
    s.locator(".vx-tabs").getByRole("button", { name, exact: true }).click();
  const pick = (name: string, value: string) =>
    s.getByRole("combobox", { name, exact: true }).selectOption(value);
  const search = s.getByRole("searchbox");
  const list = s.locator(".cl-list button");
  const body = s.locator(".cl-detail");
  await expect(s.locator(".vx-pdf")).toHaveAttribute("href", "/static/public-statements.pdf");
  await expect(body).toContainText("Joe Biden");
  await expect(body).toContainText("10,262");
  await expect(list).toHaveCount(82);
  await search.fill("Veran 96");
  await expect(body).toContainText("Olivier Véran");
  await expect(body.locator(".cl-chart")).toContainText("83 + 13");
  await pick("Location", "Japan");
  await expect(s).toContainText("No matching statements");
  await s.getByRole("button", { name: "Clear filters" }).click();
  await pick("Topic", "Persistence");
  await pick("Speaker type", "Public health");
  await expect(body).toContainText("37%");
  await section("By country");
  await s.getByRole("button", { name: "Japan updates 3" }).click();
  await expect(list).toHaveCount(3);
  await expect(body).toContainText("apologized");
  await expect(body).toContainText("no medical finding");
  await section("Key checks");
  await s.getByRole("button", { name: /Any infection or symptomatic illness/ }).click();
  await expect(body.locator(".cl-chart")).toContainText("82%");
  await page.reload();
  await expect(body).toContainText("Skerritt");
  await s.getByRole("button", { name: "Next statement" }).click();
  await expect(body).toContainText("Yonhap");
  await page.goBack();
  await expect(body).toContainText("Skerritt");
  await section("Statements");
  await pick("Assessment", "Contradicted");
  await expect(list).toHaveCount(10);
  const dl = page.waitForEvent("download");
  await s.getByRole("button", { name: "Evidence JSON" }).click();
  const json = JSON.parse(await readFile(await (await dl).path(), "utf8"));
  expect(json.statements).toHaveLength(82);
  expect(json.benchmarks).toHaveLength(20);
  expect(
    json.statements.every((r: { comparison: string }) =>
      json.benchmarks.some((b: { id: string }) => b.id === r.comparison),
    ),
  ).toBeTruthy();
  await expect(page.locator(".cl-entry")).toHaveCount(82);
  await section("Our findings");
  await s.getByText("Open analysis").first().click();
  await expect(page).toHaveURL(/view=outcomes&section=findings&id=pcr-endpoints/);
  expect(errors).toEqual([]);
});
test("public statement deep links work on narrow screens", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 760 });
  await page.goto("/?view=claims&item=jp-kono-duration");
  const s = page.locator(".cl .vx-screen");
  await expect(s.locator(".cl-hero")).toContainText("Taro Kono");
  for (const tab of [
    "Statements",
    "By country",
    "Follow-ups & rulings",
    "Key checks",
    "Our findings",
    "Method",
  ]) {
    await s.locator(".vx-tabs").getByRole("button", { name: tab, exact: true }).click();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
    ).toBeLessThanOrEqual(1);
  }
});
