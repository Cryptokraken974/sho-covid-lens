import { test, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";

test("day zero, severity and Long COVID keep separate populations", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/?view=dayzero&section=ade");
  const s = page.locator(".ad .vx-screen");
  const topic = (name: string) =>
    s.locator(".oa-nav").getByRole("button", { name, exact: true }).click();
  const pick = (name: string) => s.getByRole("combobox", { name, exact: true });
  const total = s.locator(".dz-large strong");
  await expect(total).toHaveText("4,373");
  await expect(s.locator(".vx-pdf")).toHaveAttribute("href", "/static/timing-and-ade.pdf");
  await expect(s.locator(".ad-plot button")).toHaveCount(28);
  await s.locator(".ad-plot button").nth(7).click();
  await expect(s.locator(".ad-chart p")).toContainText("Day 7");
  await pick("Age in 2021").selectOption("87–101");
  await expect(total).toHaveText("1,312");
  await pick("Dose").selectOption("1");
  await expect(total).toHaveText("494");
  await page.reload();
  await expect(total).toHaveText("494");
  await pick("Sex").selectOption("Female");
  await expect(s.locator(".ad-plot")).toHaveCount(0);
  await topic("ADE & infection");
  await expect(s).toContainText("3,690 / 1,385,134");
  await pick("Latest vaccine").selectOption("AstraZeneca");
  await pick("Outcome").selectOption({ index: 1 });
  await expect(s).toContainText("1,457 / 34,293");
  await page.setViewportSize({ width: 320, height: 780 });
  for (const [tab, value] of [
    ["Long COVID", "18,301"],
    ["Organs & immunity", "Guillain"],
    ["mRNA & DNA", "large T antigen"],
    ["Methods", "16,726"],
    ["Death timing", "76.7%"],
  ]) {
    await topic(tab);
    await expect(s).toContainText(value);
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
    ).toBeLessThanOrEqual(1);
  }
  const done = page.waitForEvent("download");
  await s.getByText("Evidence JSON").click();
  const data = JSON.parse(await readFile(await (await done).path(), "utf8"));
  expect(data.days.checks[0][2]).toBe(19);
  expect(data.cases.longFlow[2]).toBe(18301);
  expect(data.articles).toHaveLength(17);
  expect(errors).toEqual([]);
});
