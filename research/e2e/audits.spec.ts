import { expect, test, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";

const endpoint = "/api/v1/audits";
async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  if (process.env.LENS_CAPTURE)
    await page.screenshot({
      path: process.env.LENS_CAPTURE + "/" + name + ".png",
      animations: "disabled",
    });
}
test("numerical endpoints reject missing pins and cross-origin runs", async ({ request }) => {
  for (const params of ["?id=117", "?id=117&revision=1&uid=bad", "?download=1"]) {
    expect((await request.get(endpoint + params)).status()).toBe(400);
  }
  const data = { action: "run", id: "117", revision: 1 };
  expect((await request.post(endpoint, { data: { ...data, inputs: [1, 3] } })).status()).toBe(400);
  expect(
    (await request.post(endpoint, { data, headers: { origin: "https://example.com" } })).status(),
  ).toBe(403);
  expect((await request.get(endpoint)).ok()).toBeTruthy();
});

if (
  !process.env.LENS_TEST_URL &&
  process.env.LENS_LIVE !== "1" &&
  process.env.LENS_AUDIT_SEEDED !== "1"
) {
  test("run, inspect a source cell, export, rerun and reopen pinned history", async ({ page }) => {
    expect(process.env.LENS_DATA_DIR).toBe(resolve("test-results/library"));
    execFileSync("python3", [
      "-B",
      "-c",
      "import sys; sys.path.insert(0,'tests'); from test_audit import collect; collect()",
    ]);
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    await page.goto("/");
    await page.getByRole("button", { name: "Audits", exact: true }).click();
    await page.getByRole("button", { name: "Run checks · 1" }).click();
    await expect(page.getByText(/Saved 1 of 1/)).toBeVisible();
    await page.getByRole("link", { name: /Fixture/ }).click();
    await expect(page.getByText("Outside tolerance")).toBeVisible();
    await expect(page.locator(".calculation")).toContainText("50.0%");
    await expect(page).toHaveURL(/run=[a-f0-9]{64}&cell=4/);
    const pin = page.url();
    await page.getByRole("link", { name: "View cell" }).click();
    await expect(page.locator("#audited-cell")).toHaveText("3/6 (75.0%)");
    await page.getByRole("link", { name: "Return to finding" }).click();
    await expect(page).toHaveURL(pin);
    await page.getByLabel("Filter by calculation").selectOption("interval");
    await expect(page.locator(".cell-item")).toHaveCount(2);
    await page.getByRole("button", { name: /Consistent 3/ }).click();
    await expect(page.locator(".evidence")).toContainText("0.50 ≤ 1.00 ≤ 1.80");
    await page.getByRole("searchbox").fill("nonsense");
    await page.getByRole("button", { name: "Clear filters" }).click();
    const waiting = page.waitForEvent("download");
    await page.getByRole("link", { name: "Export run" }).click();
    const data = JSON.parse(await readFile(await (await waiting).path(), "utf8"));
    expect(data.uid).toBe(new URL(pin).searchParams.get("run"));
    expect(data.report.checks[3].pubbug.mismatch).toBeTruthy();
    execFileSync(
      "python3",
      [
        "-B",
        "-c",
        "import json,sys; from lens.archive import encode; from lens.audit import digest; data=json.load(sys.stdin); assert digest(encode(data['report']))==data['uid']",
      ],
      { input: JSON.stringify(data) },
    );
    await page.getByRole("button", { name: "Run again" }).click();
    await expect(page.getByLabel("Run history").locator("option")).toHaveCount(2);
    await page.getByLabel("Run history").selectOption(data.uid);
    await expect(page).toHaveURL(pin);
    await page.setViewportSize({ width: 320, height: 680 });
    await page.getByRole("button", { name: /Unassessed 2/ }).click();
    await expect(page.locator(".evidence")).toContainText(/no associated percentage/i);
    await shot(page, "audit-missing");
    expect(errors).toEqual([]);
  });
}
if (process.env.LENS_AUDIT_SEEDED === "1") {
  test("saved publication audit and retraction, export integrity and mobile widths", async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    await page.setViewportSize({ width: 1390, height: 950 });
    await page.goto("/?view=audits");
    await expect(page.locator("a.audit-line").first()).toBeVisible();
    await shot(page, "audit-queue");
    await page.getByRole("link", { name: /32450107/ }).click();
    await expect(page.locator(".retraction-note")).toBeVisible();
    await expect(page.locator(".pubbug")).toContainText("67.04500641");
    await expect(page.locator(".evidence")).toContainText("Double rounding");
    await shot(page, "audit-review");
    await page.getByRole("button", { name: "Next checks" }).click();
    await expect(page.locator(".cell-item[aria-pressed=true]")).toHaveCount(1);
    await page.getByRole("button", { name: "Previous checks" }).click();
    await page.getByRole("link", { name: "View cell" }).click();
    await expect(page.locator("#audited-cell")).toHaveText("54 403 (67·1%)");
    await shot(page, "audit-cell");
    await page.getByRole("link", { name: "Return to finding" }).click();
    await page.getByRole("button", { name: "Switch to dark mode" }).click();
    await expect(page.locator(".pubbug")).toBeVisible();
    for (const width of [1024, 820, 781, 720, 421, 375, 320]) {
      await page.setViewportSize({ width, height: 820 });
      await shot(page, "audit-" + width);
    }
    await page.reload();
    await expect(page.locator(".evidence")).toBeInViewport();
    await shot(page, "audit-phone-detail");
    await page.getByRole("button", { name: "Audits", exact: true }).click();
    await page.getByRole("link", { name: /33031652/ }).click();
    await page.getByRole("searchbox").fill("28-day mortality");
    await expect(page.locator(".cell-item")).toHaveCount(3);
    await page.locator(".cell-item").first().click();
    await expect(page.locator(".evidence")).toContainText("27.0%");
    await page.getByRole("button", { name: "Switch to light mode" }).click();
    await page.setViewportSize({ width: 1420, height: 930 });
    await shot(page, "audit-mortality");
    expect(errors).toEqual([]);
  });
}
