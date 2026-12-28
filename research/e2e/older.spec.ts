import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";
test("older adult mortality drill-down, record checks and international comparisons", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/?view=dayzero&section=weekly");
  const screen = page.locator(".dz .vx-screen");
  await screen.getByText("Open the age 77–101 investigation").click();
  const hero = screen.locator(".dz-large");
  await expect(hero).toContainText("1.53");
  const pick = async (label: string, value: string) =>
    screen.getByRole("combobox", { name: label, exact: true }).selectOption(value);
  await pick("Record checks", "Exclude death conflicts");
  await expect(hero).toContainText("1.38");
  await pick("Record checks", "Both checks");
  await expect(hero).toContainText("1.16");
  await screen.getByText(/Inspect ages 87/).click();
  await expect(hero).toContainText("1.93");
  await expect(screen.locator(".oa-plot")).toContainText("2.29");
  await pick("Sex", "Male");
  await expect(hero).toContainText("2.29");
  await page.reload();
  await expect(hero).toContainText("2.29");
  await pick("Sex", "Both");
  await pick("Current dose", "2");
  await expect(hero).toContainText("2.32");
  await pick("Current dose", "All");
  await pick("Period", "2021 H1");
  await expect(hero).toContainText("0.69");
  const btn = (name: string) => screen.getByRole("button", { name, exact: true }).click();
  await btn("Dose timing");
  await btn("Dose 3");
  await expect(screen.locator("table").last()).toContainText("9,906");
  await btn("Reliability");
  await expect(screen).toContainText("24,401");
  await btn("Other countries");
  await expect(screen).toContainText("Austria");
  await pick("Age", "90+");
  await pick("Period", "2023 H1");
  await expect(screen).toContainText("1.05 · 95% CI 0.99–1.12");
  await btn("File history");
  await expect(screen).toContainText("506,614,933");
  const pending = page.waitForEvent("download");
  await btn("Evidence JSON");
  const data = JSON.parse(await readFile(await (await pending).path(), "utf8"));
  expect(data.czech.review.conflicts).toEqual(206);
  expect((await page.request.get("/static/mortality-77-101.pdf")).headers()["content-type"]).toContain(
    "pdf",
  );
  await page.setViewportSize({ width: 360, height: 800 });
  for (const t of ["Explore", "Dose timing", "Reliability", "Other countries", "File history"]) {
    await btn(t);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(361);
  }
  expect(errors).toEqual([]);
});
