import { expect, test, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { createHash } from "node:crypto";

const endpoint = "/api/v1/protocols";
async function shot(page: Page, name: string) {
  await page.evaluate(() => document.fonts.ready);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  if (process.env.LENS_CAPTURE)
    await page.screenshot({
      path: process.env.LENS_CAPTURE + "/protocol-" + name + ".png",
      animations: "disabled",
    });
}
test("protocol API rejects unpinned and foreign writes", async ({ request }) => {
  const data = { action: "save", pmid: "881", nct: "NCT12345678" };
  expect((await request.post(endpoint, { data })).status()).toBe(400);
  expect(
    (await request.post(endpoint, { data, headers: { origin: "https://example.com" } })).status(),
  ).toBe(403);
  expect(
    (
      await request.get(endpoint + "?kind=pdf&nct=NCT12345678&registry=1&filename=../collect.pdf")
    ).status(),
  ).toBe(400);
  expect((await request.get(endpoint)).ok()).toBeTruthy();
});
if (
  !process.env.LENS_TEST_URL &&
  process.env.LENS_LIVE !== "1" &&
  process.env.LENS_AUDIT_SEEDED !== "1"
) {
  test("review, annotate, import a role change and re-open the original decision", async ({ page }) => {
    expect(process.env.LENS_DATA_DIR).toBe(resolve("test-results/library"));
    const old = execFileSync("python3", [
      "-B",
      "-c",
      `import sys,json
sys.path.insert(0,'tests')
from test_protocol import trial,study,paper,EARLY
paper(pmid='881')
trial()
record=study(posted=EARLY)
m=record['protocolSection']['outcomesModule']
m['primaryOutcomes'],m['secondaryOutcomes']=m['secondaryOutcomes'],m['primaryOutcomes']
print(json.dumps(record))`,
    ]);
    await page.goto("/?view=protocols&pmid=881");
    await page.getByRole("button", { name: "Save comparison" }).click();
    await expect(page.locator(".pr-card")).toContainText("28-day mortality");
    const pin = page.url();
    await page.getByRole("button", { name: "Record decision" }).click();
    await page.locator(".pr-note select").selectOption("defer");
    await page.getByLabel("Reviewer", { exact: true }).fill("Fixture reviewer");
    await page.getByLabel("Rationale").fill("Check original edition.");
    await page.getByRole("button", { name: "Save decision" }).click();
    await expect(page.getByText("Check original edition.", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Versions", exact: true }).click();
    await page
      .locator(".pr-upload input")
      .setInputFiles({ name: "earlier.json", mimeType: "application/json", buffer: old });
    await expect(page.getByText(/File imported/)).toBeVisible();
    await page.getByRole("combobox", { name: "Earlier edition" }).selectOption({ index: 1 });
    await page.getByRole("button", { name: "Save comparison" }).click();
    await expect(page.getByText("Changes between editions")).toBeVisible();
    await expect(page.locator(".pr-compare")).toHaveCount(2);
    await shot(page, "changes");
    await page.getByRole("button", { name: /Checks 4/ }).click();
    await expect(page.getByText("Check original edition.")).toHaveCount(0);
    await page.goto(pin);
    await expect(page.getByText("Check original edition.")).toBeVisible();
    const waiting = page.waitForEvent("download");
    await page.getByRole("link", { name: "Export", exact: true }).click();
    const exported = JSON.parse(await readFile(await (await waiting).path(), "utf8"));
    expect(exported.decisions[0].reviewer).toBe("Fixture reviewer");
    execFileSync(
      "python3",
      [
        "-B",
        "-c",
        "import json,sys,hashlib; from lens.archive import encode; d=json.load(sys.stdin); assert hashlib.sha256(encode(d['report']).encode()).hexdigest()==d['uid']",
      ],
      { input: JSON.stringify(exported) },
    );
  });
}
if (process.env.LENS_AUDIT_SEEDED === "1") {
  test("study pairs, plan page evidence, masking and secondary outcomes across screens", async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    await page.setViewportSize({ width: 1410, height: 1010 });
    await page.goto("/");
    await page.getByRole("button", { name: "Protocols", exact: true }).click();
    await expect(page.locator(".pr-card")).toContainText(/incidence over 14 days/);
    await shot(page, "desktop");
    await page.getByRole("button", { name: "Changes", exact: true }).click();
    const versions = page.locator(".pr-version-table tbody tr");
    await expect(versions).toHaveCount(5);
    await expect(versions.first()).toContainText("Incidence of COVID19*");
    await page.getByRole("button", { name: "Read page 49", exact: true }).click();
    await expect(page.locator(".pr-pages pre")).toContainText(/Primary Endpoint/);
    await shot(page, "plan");
    await page.getByLabel("Search PDF pages").fill("intention");
    await expect(page.locator(".pr-pages pre")).toContainText(/intention/i);
    const waiting = page.waitForEvent("download");
    await page.getByRole("link", { name: "Saved PDF" }).click();
    const bytes = await readFile(await (await waiting).path());
    await page.getByText("File details").click();
    await expect(page.locator(".passage")).toContainText(
      createHash("sha256").update(bytes).digest("hex"),
    );
    await page.locator(".pr-links a").filter({ hasText: "ORCHID" }).click();
    await page.getByRole("button", { name: /Outcome 2/ }).click();
    await expect(page.locator(".pr-card")).toContainText("mortality as secondary");
    await page.reload();
    await expect(page.locator(".pr-card")).toContainText("mortality as secondary");
    await page.getByRole("button", { name: /Analysis population/ }).click();
    await expect(page.locator(".pr-card")).toContainText("433 of 479");
    await shot(page, "population");
    await page.getByRole("button", { name: /Outcomes/ }).click();
    await page.getByLabel("Search registered outcomes").fill("mortality");
    await expect(page.locator(".pr-card .passage").first()).toBeVisible();
    await page.locator(".pr-links a").filter({ hasText: "RECOVERY" }).first().click();
    await page.getByRole("button", { name: /Masking/ }).click();
    await expect(page.locator(".pr-card")).toContainText("open-label");
    await page.getByRole("button", { name: "Switch to dark mode" }).click();
    for (const width of [1150, 940, 820, 781, 620, 390, 320]) {
      await page.setViewportSize({ width, height: 800 });
      await shot(page, String(width));
    }
    await page.getByRole("button", { name: /Analysis population/ }).click();
    await page.reload();
    await expect(page.locator(".pr-links a[aria-current]")).toBeInViewport({ ratio: 0.95 });
    // Scroll vertically to the row without moving its horizontal selection.
    await page.locator(".pr-checks").scrollIntoViewIfNeeded();
    await expect(page.locator(".pr-checks button[aria-pressed=true]")).toBeInViewport({ ratio: 0.95 });
    await page.getByRole("button", { name: "Versions", exact: true }).click();
    await shot(page, "versions");
    expect(errors).toEqual([]);
  });
}
