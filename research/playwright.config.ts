import { defineConfig } from "@playwright/test";

import { resolve } from "node:path";

// By default the preview and the synthetic audit share only the disposable Playwright output directory.
if (
  !process.env.LENS_TEST_URL &&
  process.env.LENS_LIVE !== "1" &&
  process.env.LENS_AUDIT_SEEDED !== "1"
) {
  process.env.LENS_DATA_DIR = resolve("test-results/library");
}

const baseURL = process.env.LENS_TEST_URL ?? "http://127.0.0.1:4598";
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  use: {
    baseURL,
    browserName: "chromium",
    launchOptions: { executablePath: process.env.LENS_CHROME },
  },
  webServer: process.env.LENS_TEST_URL
    ? undefined
    : {
        command: "npm run start -- -p 4598",
        url: baseURL,
        reuseExistingServer: false,
      },
});
