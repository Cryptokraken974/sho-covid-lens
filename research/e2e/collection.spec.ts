import { expect, test, type Page } from "@playwright/test";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";

async function capture(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  if (process.env.LENS_CAPTURE)
    await page.screenshot({
      path: process.env.LENS_CAPTURE + "/" + name + ".png",
      animations: "disabled",
    });
}

test("collection endpoints validate commands before any lookup", async ({ request }) => {
  const endpoint = "/api/v1/corpus";
  expect((await request.get(endpoint + "?id=bad")).status()).toBe(400);
  expect((await request.post(endpoint, { data: { action: "import", id: "wrong" } })).status()).toBe(400);
  expect((await request.post(endpoint, { data: { action: "search", query: "" } })).status()).toBe(400);
  expect(
    (
      await request.post(endpoint, {
        headers: { origin: "https://example.com" },
        data: { action: "search", query: "paper" },
      })
    ).status(),
  ).toBe(403);
  const result = await request.get(endpoint);
  expect(result.ok()).toBe(true);
  expect(Array.isArray((await result.json()).items)).toBe(true);
});

test("search, import, navigate snapshots and recover from failed refresh", async ({ page }) => {
  const record = {
    id: "123",
    title: "Example study",
    venue: "Example",
    published: "2020",
    authors: "Example group",
    url: "https://pubmed.ncbi.nlm.nih.gov/123/",
    status: "indexed",
    pmcid: "",
    doi: "",
    abstract: "Example abstract",
    related: [],
  };
  const summary = {
    ...record,
    revision: 2,
    coverage: "abstract",
    captured: "2026-01-03T00:00:00Z",
    checked: "2026-01-03T00:00:00Z",
    section_count: 0,
    table_count: 0,
  };
  const item = {
    ...summary,
    sections: [],
    tables: [],
    article_abstract: "",
    supplements: [],
    warnings: [],
    assets: [],
    history: [summary, { ...summary, revision: 1 }],
  };
  let imported = false;
  let failRefresh = false;
  await page.route("**/api/v1/corpus**", async (route) => {
    const req = route.request();
    if (req.method() === "POST") {
      if (req.postDataJSON().action === "search")
        return route.fulfill({ json: { total: 1, items: [record] } });
      if (failRefresh)
        return route.fulfill({ status: 422, json: { error: "Could not refresh this record." } });
      imported = true;
      return route.fulfill({ json: { item, changed: true } });
    }
    const p = new URL(req.url()).searchParams;
    if (p.has("id"))
      return route.fulfill({
        json: p.get("revision") === "1" ? { ...item, revision: 1, abstract: "Earlier record" } : item,
      });
    return route.fulfill({ json: { items: imported ? [summary] : [] } });
  });
  await page.goto("/?view=library");
  await page.getByRole("button", { name: "Find research" }).click();
  await page.getByRole("searchbox").fill("Example study");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await page.getByRole("button", { name: "Import", exact: true }).click();
  await page.getByRole("button", { name: "Open saved" }).click();
  await expect(page.getByText("Example abstract")).toBeVisible();
  await page.getByRole("button", { name: /History/ }).click();
  await page.getByRole("button", { name: "Compare v1 and v2" }).click();
  await expect(page.locator(".diff li").filter({ hasText: "Abstract" })).toBeVisible();
  await page.getByRole("button", { name: "Open version" }).click();
  await expect(page.getByText("Viewing saved version", { exact: false })).toBeVisible();
  await page.reload();
  await expect(page.getByText("Earlier record")).toBeVisible();
  await page.getByRole("button", { name: "Check for updates" }).click();
  await expect(page.getByText("A new source version was saved.")).toBeVisible();
  await expect(page).toHaveURL(/&v=1$/);
  await expect(page.getByText("Earlier record")).toBeVisible();
  failRefresh = true;
  await page.getByRole("button", { name: "Check for updates" }).click();
  await expect(page.getByText("Could not refresh this record.")).toBeVisible();
  await expect(page.getByText("Earlier record")).toBeVisible();
});

if (process.env.LENS_LIVE === "1") {
  test("live PubMed, PMC, and current registry from seeded library", async ({ page, request }) => {
    test.setTimeout(110000);
    const errors: string[] = [];
    page.on("pageerror", (error) => errors.push(String(error)));
    await page.setViewportSize({ width: 1400, height: 940 });
    await page.goto("/?view=library");
    await expect(page.locator("button.row").first()).toBeVisible();
    await capture(page, "library");
    await page.locator("button.row").filter({ hasText: "33031652" }).click();
    await expect(page.getByText("PubMed abstract")).toBeVisible();
    await capture(page, "reader");
    await page.getByRole("button", { name: /Tables/ }).click();
    await expect(page.locator("table")).toHaveCount(2);
    await capture(page, "table");
    await page.getByRole("button", { name: "Sources", exact: true }).click();
    const waiting = page.waitForEvent("download");
    await page.getByRole("link", { name: "Download" }).first().click();
    const file = await waiting;
    const bytes = await readFile(await file.path());
    expect(await page.locator(".asset code").first().innerText()).toBe(
      createHash("sha256").update(bytes).digest("hex"),
    );
    await page.getByRole("button", { name: "Check for updates" }).click();
    await expect(page.locator(".saved-msg")).toBeVisible({ timeout: 80000 });
    await page.getByRole("button", { name: "Back to library" }).click();
    await page.setViewportSize({ width: 360, height: 780 });
    await capture(page, "mobile-library");
    await page.locator("button.row").filter({ hasText: "NCT04332991" }).click();
    await expect(page.getByText("Design and masking")).toBeVisible();
    await capture(page, "mobile-register");
    await page.getByRole("button", { name: "Back to library" }).click();
    await page.locator("button.row").filter({ hasText: "33031652" }).click();
    await page.getByRole("button", { name: /Tables/ }).click();
    await expect(page.locator("table")).toHaveCount(2);
    await capture(page, "mobile-table");
    await page.getByRole("button", { name: "Back to library" }).click();
    await page.getByRole("button", { name: "Find research" }).click();
    await page.getByRole("searchbox").fill("10.1056/NEJMoa2022926");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await expect(page.getByRole("button", { name: "Open saved" })).toBeVisible({ timeout: 60000 });
    await capture(page, "mobile-discover");
    const inventory = page.waitForEvent("download");
    await page.getByRole("link", { name: /Export collection/ }).click();
    const listed = JSON.parse(await readFile(await (await inventory).path(), "utf8"));
    expect(listed.items.find((item: { id: string }) => item.id === "33031652").table_count).toBe(2);
    await page.getByRole("searchbox").fill("38754015");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    const linked = page.locator(".hit").filter({ hasText: "38754015" });
    await expect(linked).toBeVisible({ timeout: 30000 });
    const add = linked.getByRole("button", { name: "Import", exact: true });
    if (await add.isVisible()) await add.click();
    await linked.getByRole("button", { name: "Open saved" }).click({ timeout: 30000 });
    await page.reload();
    await expect(page.locator("article h1")).toHaveText(/Error in the Exclusion/);
    await page.getByRole("button", { name: "Source library", exact: true }).click();
    await expect(page.locator("button.row").first()).toBeVisible();
    await page.goto("/?case=recovery&tab=Sources");
    await page.getByRole("link", { name: /Current library record/ }).click();
    await expect(page.getByText("PubMed abstract")).toBeVisible();
    for (const id of ["36807465", "38754014", "NCT04885530", "32450107"]) {
      const source = await request.get("/api/v1/corpus?id=" + id);
      expect(source.status()).toBe(200);
    }
    expect(errors).toEqual([]);
  });
}
