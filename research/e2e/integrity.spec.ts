import { test, expect } from "@playwright/test";
import { resolve } from "node:path";
import { execFileSync } from "node:child_process";
import { readFile } from "node:fs/promises";

const api = "/api/v1/integrity",
  pair = { pmid: "853", nct: "NCT67854321" };
const query = "?pmid=" + pair.pmid + "&nct=" + pair.nct;
test("integrity screens reject mixed versions, cross-site writes and arbitrary AI inputs", async ({
  request,
}) => {
  const hash = "a".repeat(64);
  const data = { action: "run", ...pair, ai: true, basis: hash };
  expect((await request.get(api + query + "&uid=" + hash + "&comparison=" + hash)).status()).toBe(400);
  expect((await request.get(api + query + "&pmid=853")).status()).toBe(400);
  expect((await request.post(api, { data, headers: { origin: "https://example.com" } })).status()).toBe(
    403,
  );
  expect((await request.post(api, { data: { ...data, prompt: "injected" } })).status()).toBe(400);
  expect((await request.post(api, { data: { ...data, ai: "true" } })).status()).toBe(400);
});
if (
  !process.env.LENS_TEST_URL &&
  process.env.LENS_LIVE !== "1" &&
  process.env.LENS_AUDIT_SEEDED !== "1"
) {
  test("trace an assessor disclosure, save a decision and reopen the same evidence", async ({
    page,
    request,
  }) => {
    expect(process.env.LENS_DATA_DIR).toBe(resolve("test-results/library"));
    execFileSync("python3", [
      "-B",
      "-c",
      `import sys
sys.path.insert(0,"tests")
from test_protocol import paper,trial,study
reg=study(nct="NCT67854321")
reg["protocolSection"]["designModule"]["designInfo"]["maskingInfo"]={"masking":"DOUBLE","whoMasked":["PARTICIPANT","OUTCOMES_ASSESSOR"]}
paper("Trial NCT67854321. Participants remained blinded. Outcome assessors were unblinded before outcome assessment. The primary outcome was 28-day mortality.",pmid="853")
trial(reg)`,
    ]);
    const data = { action: "run", ...pair, basis: "a".repeat(64), ai: false };
    expect((await request.post(api, { data })).status()).toBe(422);
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    await page.goto("/?view=integrity&" + query.slice(1));
    await expect(page.getByRole("heading", { name: "Trial integrity" })).toBeVisible();
    await expect(page.locator(".pr-meta")).toContainText("Abstract only");
    await expect(page.getByRole("button", { name: "Run local AI" })).toBeVisible();
    await page.getByRole("button", { name: "Save checks" }).click();
    await expect(page).toHaveURL(/uid=[0-9a-f]{64}/);
    await page.getByRole("button", { name: /^Blinding/ }).click();
    await expect(page.locator(".ig-line").filter({ hasText: "Participants" }).first()).toContainText(
      "Aligned",
    );
    const role = page.locator(".ig-line").filter({ hasText: "Outcome assessors" });
    await expect(role).toContainText("Review");
    await role.click();
    await expect(page.locator(".ig-detail")).toContainText("unblinded before outcome assessment");
    await page.locator(".ig-columns summary").click();
    await expect(page.locator(".ig-field").last()).toContainText("OUTCOMES_ASSESSOR");
    await page.getByText("Record decision", { exact: true }).click();
    await page.getByLabel("Reviewer", { exact: true }).fill("Trial reviewer");
    await page.getByLabel("Reason and evidence").fill("Request the unblinding record.");
    await page.getByRole("button", { name: "Save decision" }).click();
    await expect(page.locator(".ig-note")).toContainText("Trial reviewer");
    await page.reload();
    await expect(page.locator(".ig-note")).toContainText("Request the unblinding record.");
    const wait = page.waitForEvent("download");
    await page.getByRole("link", { name: "Export JSON" }).click();
    const saved = JSON.parse(await readFile(await (await wait).path(), "utf8"));
    expect(saved.uid).toBe(new URL(page.url()).searchParams.get("uid"));
    expect(saved.decisions[0].code).toBe("mask-assessor");
    expect(saved.report.ai).toBeNull();
    for (const width of [320, 390, 620, 651, 780, 781, 891, 975, 1101, 1191, 1361, 1400]) {
      await page.setViewportSize({ width, height: 810 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    }
    await page.locator(".pr-meta a").filter({ hasText: pair.nct }).click();
    await page.getByRole("link", { name: /Integrity screen/ }).click();
    await expect(page).toHaveURL(/comparison=[0-9a-f]{64}/);
    await expect(page.locator(".ig-line").filter({ hasText: "Trial reviewer" })).toBeVisible();
    expect(errors).toEqual([]);
  });
}
