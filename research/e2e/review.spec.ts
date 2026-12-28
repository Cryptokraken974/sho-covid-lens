import { expect, test, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";

async function fits(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  );
}
async function capture(page: Page, name: string) {
  if (process.env.LENS_CAPTURE) {
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: process.env.LENS_CAPTURE + "/" + name + ".png",
      fullPage: true,
      animations: "disabled",
    });
  }
}

test("source versions, evidence trail and deep links", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(String(error)));
  await page.setViewportSize({ width: 1390, height: 940 });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Missing trial participants" })).toBeVisible();
  await expect(page.getByText("1,432", { exact: true })).toBeVisible();
  await capture(page, "desk");
  await page.getByText("Inspect sources").click();
  await expect(page.getByRole("link", { name: /Correction for/ })).toHaveAttribute(
    "href",
    "https://pmc.ncbi.nlm.nih.gov/articles/PMC11099833/",
  );
  await expect(page).toHaveURL(/case=activ-6&tab=Sources/);
  await page.reload();
  await expect(page.getByText("Source trail", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /RECOVERY Needs/ }).click();
  await page.getByRole("button", { name: "Checks" }).click();
  await expect(page.getByText("Matched", { exact: true })).toHaveCount(4);
  await capture(page, "checks");
  await page.getByRole("button", { name: /Same question/ }).click();
  await expect(page.getByRole("heading", { name: "Which denominator applies?" })).toBeVisible();
  await page.goBack();
  await expect(page.getByText("Matched", { exact: true })).toHaveCount(4);
  expect(errors).toEqual([]);
});

test("saved state, search, filters, library, export and methods", async ({ page, request }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /ORCHID/ }).click();
  await page.getByRole("button", { name: "Save case" }).click();
  await page.reload();
  await page.getByRole("combobox").selectOption("saved");
  await expect(page.locator("button.case")).toHaveCount(1);
  await page.getByRole("combobox").selectOption("excluded");
  await expect(page.locator("button.case")).toHaveCount(2);
  await page.getByRole("textbox", { name: "Search cases" }).fill("unknown");
  await page.getByText("Show all cases").click();
  await expect(page.locator("button.case")).toHaveCount(6);
  await page.getByText("Source library", { exact: true }).click();
  await page.getByRole("button", { name: /Benchmark sources/ }).click();
  await page.getByRole("searchbox").fill("10.1001/jama.2023.1650");
  await expect(page.getByText("View case")).toHaveCount(2);
  await page.getByText("View case").first().click();
  await expect(page.getByText("Source trail", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Methods" }).click();
  await expect(page.getByText("Reported percentages")).toBeVisible();
  const api = await (await request.get("/api/v1/review")).json();
  const waiting = page.waitForEvent("download");
  await page.getByRole("button", { name: /Export/ }).click();
  const file = await waiting;
  expect(JSON.parse(await readFile(await file.path(), "utf8"))).toEqual(api);
  expect(api.cases).toHaveLength(6);
  expect(api.cases[0]).not.toHaveProperty("expected");
});

test("a related case opens even when a search hid it", async ({ page }) => {
  await page.goto("/");
  const search = page.getByRole("textbox", { name: "Search cases" });
  await search.fill("HCQ");
  await expect(page.locator("button.case")).toHaveCount(5);
  await search.fill("NCT04381936");
  await page.getByRole("button", { name: /RECOVERY Needs/ }).click();
  await page.getByRole("button", { name: "Checks" }).click();
  await page.getByRole("button", { name: /Same question/ }).click();
  await expect(page.getByRole("heading", { name: "Which denominator applies?" })).toBeVisible();
  await expect(search).toHaveValue("");
});

test("narrow phones, tablet and keyboard review", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("j");
  await expect(page.getByRole("heading", { name: "Mortality counts changed" })).toBeVisible();
  await page.keyboard.press("k");
  await page.keyboard.press("/");
  await expect(page.getByRole("textbox", { name: "Search cases" })).toBeFocused();
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.locator("button.case").first().click();
  await capture(page, "phone");
  await page.getByRole("button", { name: "Switch to dark mode" }).click();
  await capture(page, "night");
  await page.locator(".back").click();
  await expect(page.locator("button.case")).toHaveCount(6);
  await page.setViewportSize({ width: 320, height: 680 });
  for (let i = 0; i < 6; i++) {
    await page.locator("button.case").nth(i).click();
    for (const section of ["Overview", "Sources", "Checks"]) {
      await page.locator(".tabs button").filter({ hasText: section }).click();
      await fits(page);
    }
    await page.locator(".back").click();
  }
  await page.setViewportSize({ width: 820, height: 900 });
  await fits(page);
});

test("links keep the current base path when switching between views", async ({ page }) => {
  // Serve the same document under a different base path.
  await page.route("**/example/**", async (route) => {
    const url = new URL(route.request().url());
    url.pathname = url.pathname.slice("/example".length);
    await route.continue({ url: url.href });
  });
  await page.goto("/example/");
  await page.getByRole("button", { name: "Methods" }).click();
  await page.getByRole("link", { name: "Protocols", exact: true }).click();
  await expect(page).toHaveURL(/\/example\/\?view=protocols/);
  await page.getByRole("link", { name: "Source library", exact: true }).click();
  await expect(page).toHaveURL(/\/example\/\?view=library/);
});
