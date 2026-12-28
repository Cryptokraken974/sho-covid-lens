import { test, expect, type Page } from "@playwright/test";
import { resolve } from "node:path";
import { execFileSync } from "node:child_process";
import { readFile } from "node:fs/promises";
const api = "/api/v1/forensics",
  base = "/?view=integrity&mode=forensics";
const disposable =
  !process.env.LENS_TEST_URL && process.env.LENS_LIVE !== "1" && process.env.LENS_AUDIT_SEEDED !== "1";
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
async function exportReport(page: Page) {
  const pending = page.waitForEvent("download");
  await page.getByText("Export JSON", { exact: true }).click();
  return await readFile(await (await pending).path(), "utf8");
}

test("forensic API rejects arbitrary images, unpinned runs and unsupported input", async ({
  request,
}) => {
  const hash = "a".repeat(64),
    run = { action: "run", basis: hash, ai: false };
  for (const query of [
    "?uid=x",
    "?hash=" + hash + "&uid=" + hash,
    "?uid=" + hash + "&uid=" + hash,
    "?download=1",
  ]) {
    expect((await request.get(api + query)).status()).toBe(400);
  }
  expect(
    (
      await request.post(api, {
        data: { action: "collect", id: "117", revision: 1, filename: "../file.jpg" },
      })
    ).status(),
  ).toBe(400);
  expect((await request.post(api, { data: { ...run, path: "private.csv" } })).status()).toBe(400);
  expect(
    (await request.post(api, { data: run, headers: { origin: "https://example.com" } })).status(),
  ).toBe(403);
});

if (disposable) {
  test("archive checks preserve the evidence, rationale and exported digest", async ({
    page,
    request,
  }) => {
    expect(process.env.LENS_DATA_DIR).toBe(resolve("test-results/library"));
    execFileSync("python3", [
      "-B",
      "-c",
      "import sys; sys.path.insert(0,'tests'); from test_forensics import overlap; overlap()",
    ]);
    const bad = await request.post(api, { data: { action: "run", basis: "a".repeat(64), ai: false } });
    expect(bad.status()).toBe(422);
    await page.goto("/");
    await button(page, "Integrity").click();
    await page.getByRole("link", { name: "Forensics", exact: true }).click();
    await button(page, "Run checks").click();
    await expect(page).toHaveURL(/uid=[0-9a-f]{64}/);
    await page.locator(".fx-queue button").filter({ hasText: "Shared identifier" }).first().click();
    await expect(page.locator(".fx-evidence")).toContainText("NCT12345678");
    await page.getByText("Record decision", { exact: true }).click();
    await page.getByLabel("Reviewer", { exact: true }).fill("Offline reviewer");
    await page.getByLabel("Reason and evidence").fill("Verify shared enrollment.");
    await button(page, "Save decision").click();
    await expect(page.locator(".fx-note")).toContainText("Verify shared enrollment.");
    await page.reload();
    await expect(page.locator(".fx-note")).toContainText("Offline reviewer");
    const json = await exportReport(page);
    expect(JSON.parse(json).decisions[0].rationale).toBe("Verify shared enrollment.");
    execFileSync(
      "python3",
      [
        "-B",
        "-c",
        "import sys,json; from lens.synthesis import digest; d=json.load(sys.stdin);assert digest(d['report'])==d['uid']",
      ],
      { input: json },
    );
    await page.getByRole("button", { name: /^Papers/ }).click();
    await expect(page.locator(".fx-papers")).toContainText("Abstract only");
  });
}
test("private files stay on device and exports omit source values and names", async ({ page }) => {
  await page.goto(base + "&private=1");
  const input = page.getByLabel("Choose local files");
  await expect(input).toHaveCount(1);
  const requests: string[] = [];
  page.on("request", (r) => {
    if (/^https?:/.test(r.url()) && ["xhr", "fetch", "websocket"].includes(r.resourceType()))
      requests.push(r.url());
  });
  const demo = button(page, "Try synthetic data");
  await demo.click();
  await expect(page.locator(".fx-local-result")).toContainText("Repeated block");
  await button(page, "Clear files").click();
  const secret = "secret-original-name";
  const upload = async (name: string, buffer: Buffer, mimeType: string) => {
    await input.setInputFiles({ name, buffer, mimeType });
    await button(page, "Analyze locally").click();
  };
  await upload(
    secret + ".csv",
    Buffer.from(
      "id,measure,bp,weight\nsecretABC,144235,115,56\nB,114311,117,57\nC,117159,105,66\nD,144235,115,56\nE,114311,117,57\nF,117159,105,66",
    ),
    "text/csv",
  );
  await expect(page.locator(".fx-local-result")).toContainText("Repeated block");
  const data = await exportReport(page);
  expect(data).not.toMatch(/secretABC|144235|secret-original-name/);
  expect(JSON.parse(data).synthetic).toBe(false);
  await button(page, "Workbook formulas").click();
  const workbook = execFileSync("python3", [
    "-B",
    "-c",
    `import io,sys,zipfile
tmp=io.BytesIO()
with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_DEFLATED) as z:
 z.writestr("[Content_Types].xml",'<Types><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/></Types>')
 z.writestr("xl/workbook.xml",'<workbook xmlns:r="urn:id"><sheets><sheet name="confidential" sheetId="1" r:id="r1"/></sheets></workbook>')
 z.writestr("xl/_rels/workbook.xml.rels",'<Relationships><Relationship Id="r1" Type="urn:/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
 z.writestr("xl/worksheets/sheet1.xml",'<worksheet><sheetData><row r="2"><c r="A2"><f>RAND()</f></c><c r="B2"><f>A2*4222</f></c><c r="C2"><f>SUM(B2:B4)</f></c></row></sheetData></worksheet>')
sys.stdout.buffer.write(tmp.getvalue())`,
  ]);
  await upload(
    secret + ".xlsx",
    workbook,
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  );
  await expect(page.locator(".fx-card")).toContainText("Formulas reference random inputs");
  await expect(page.locator(".fx-card")).toContainText("C2");
  expect(await exportReport(page)).not.toMatch(/RAND\(\)|confidential|4222|secret-original-name/);
  await button(page, "Figure comparison").click();
  const png = (flip: boolean) =>
    execFileSync("python3", [
      "-B",
      "-c",
      "import sys;sys.path.insert(0,'tests');from test_figures import png; sys.stdout.buffer.write(png(flip=" +
        (flip ? "True" : "False") +
        "))",
    ]);
  await input.setInputFiles(
    [false, true].map((flip) => ({
      name: secret + flip + ".png",
      buffer: png(flip),
      mimeType: "image/png",
    })),
  );
  await button(page, "Analyze locally").click();
  await expect(page.locator(".fx-region")).toHaveCount(2);
  await expect(page.locator(".fx-card")).toContainText("reflection");
  expect(await exportReport(page)).not.toMatch(/secret-original-name|data:image/);
  for (const width of [320, 390, 780, 810, 1200]) {
    await page.setViewportSize({ width, height: 800 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
  await button(page, "Clear files").click();
  await expect(page.locator(".fx-region")).toHaveCount(0);
  expect(requests).toEqual([]);
});

if (process.env.LENS_FORENSIC_SEEDED === "1")
  test("archived control series, figures and signed source links", async ({ page }) => {
    await page.goto(base);
    await expect(page.locator(".fx-counts")).toContainText("5 / 10");
    await page.locator(".fx-queue button").filter({ hasText: "Repeated control series" }).click();
    await expect(page.locator(".fx-compare tbody tr")).toHaveCount(4);
    await expect(page.locator(".fx-compare")).toContainText("Day 6");
    await expect(page.locator(".fx-compare")).toContainText("Table 3");
    await page.getByText(/Show all 8 source/).click();
    await expect(page.locator(".fx-pair .fx-cell")).toHaveCount(8);
    await page.getByRole("button", { name: /^Figures/ }).click();
    await expect(page.locator(".fx-gallery img")).toHaveCount(5);
    await expect(page.locator(".fx-gallery img").first()).toHaveJSProperty("complete", true);
  });
