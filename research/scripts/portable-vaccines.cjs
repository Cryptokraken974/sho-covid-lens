/** Build the same report as a portable HTML and a print-ready document. */
const { buildSync } = require("esbuild");
const { readFileSync, writeFileSync, mkdirSync } = require("node:fs");
const { resolve, join } = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");
const outcomes = process.argv.includes("--outcomes");
const comparison = process.argv.includes("--comparison");
const claims = process.argv.includes("--claims");
const authors = process.argv.includes("--authors");
const causes = process.argv.includes("--causes");
const ade = process.argv.includes("--ade");
const follow = process.argv.includes("--followup");
const dcci = follow || process.argv.includes("--dcci");
const older = dcci || process.argv.includes("--older");
const dayzero = claims || authors || causes || ade || older || process.argv.includes("--dayzero");
const fatality = dayzero || comparison || process.argv.includes("--fatality");
const file = claims
  ? "Public-statements"
  : authors
    ? "Ioannidis-and-Raoult"
    : causes
      ? "Causes-of-death"
      : ade
        ? "Timing-and-ADE"
        : follow
          ? "DCCI-follow-up"
          : dcci
            ? "DCCI-mortality"
            : older
              ? "Mortality-77-101"
              : dayzero
                ? "Day-zero-mortality"
                : comparison
                  ? "COVID-vaccine-comparison"
                  : fatality
                    ? "COVID-mortality"
                    : outcomes
                      ? "Real-world-outcomes"
                      : "Vaccine-audit";
const target = resolve(process.argv[2] || "out/vaccines");
mkdirSync(target, { recursive: true });
const script = buildSync({
  stdin: {
    contents: `import {createRoot} from "react-dom/client";
import Report from "./app/${claims ? "claims-report" : authors ? "authors-report" : causes ? "causes-report" : ade ? "ade-report" : dcci ? "dcci-report" : older ? "older-report" : dayzero ? "dayzero-report" : comparison ? "comparison-report" : fatality ? "fatality-report" : outcomes ? "outcome-report" : "vaccine-report"}"
createRoot(document.getElementById("report")).render(<Report portable openFollowUp={${follow}}/>)`,
    resolveDir: process.cwd(),
    loader: "tsx",
  },
  bundle: true,
  minify: true,
  write: false,
  jsx: "automatic",
  platform: "browser",
  define: { "process.env.NODE_ENV": '"production"' },
}).outputFiles[0].text;
const font = (name) =>
  `@font-face{font-family:"${name[0].toUpperCase() + name.slice(1)} Variable";font-weight:100 900;src:url(data:font/woff2;base64,${readFileSync("node_modules/@fontsource-variable/" + name + "/files/" + name + "-latin-wght-normal.woff2").toString("base64")}) format("woff2")}`;
const css =
  font("newsreader") +
  font("inter") +
  [
    "globals",
    "vaccines",
    ...(fatality
      ? [
          "outcomes",
          "fatality",
          "fatality-print",
          ...(dayzero
            ? [
                "comparison",
                "dayzero",
                "dayzero-print",
                "older",
                "older-print",
                "dcci",
                "dcci-print",
                "ade",
                "causes",
                "authors",
                "claims",
              ]
            : comparison
              ? ["comparison", "comparison-print"]
              : []),
        ]
      : outcomes
        ? ["outcomes"]
        : []),
  ]
    .map((n) => readFileSync("app/" + n + ".css", "utf8"))
    .join("\n");
const path = join(target, file + ".html");
writeFileSync(
  path,
  `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>COVID Lens · ${claims ? "Public statements" : authors ? "Ioannidis and Raoult" : causes ? "Causes of death" : ade ? "Timing and ADE" : follow ? "Follow-up in 2022–23" : dcci ? "Comorbidity and mortality" : older ? "All-cause mortality at ages 77–101" : dayzero ? "All-cause mortality from day zero" : comparison ? "COVID-19 mortality and vaccine risks" : fatality ? "COVID-19 mortality" : outcomes ? "Real-world outcomes" : "Vaccine audit"}</title><meta name="viewport" content="width=device-width,initial-scale=1"><style>${css}</style></head>
<body><main class="workspace"><div id="report" class="shell"></div></main><script>${script.replace(/<\/script/gi, "<\\/script")}</script></body></html>`,
);
if (process.argv.includes("--html-only")) process.exit(0);
(async () => {
  const b = await chromium.launch({ executablePath: process.env.LENS_CHROME });
  try {
    const p = await b.newPage({ viewport: { width: 1370, height: 940 } });
    p.on("pageerror", (e) => console.error(e.message));
    await p.goto(pathToFileURL(path).href);
    await p.waitForSelector(
      dayzero
        ? ".dz .vx-screen h1"
        : comparison
          ? ".cp .vx-screen h1"
          : fatality
            ? ".ft-hero"
            : outcomes
              ? ".rw-hero"
              : ".vx-entry",
      {
        timeout: 6000,
      },
    );
    await p.evaluate(() => document.fonts.ready);
    console.log(
      "Report entries",
      await p
        .locator(
          claims
            ? ".cl-print .cl-entry"
            : fatality
              ? ".ft-print table"
              : outcomes
                ? ".rw-print-row"
                : ".vx-print-entry",
        )
        .count(),
    );
    await p.screenshot({ path: join(target, "Preview.png") });
    await p.setViewportSize({ width: 390, height: 900 });
    await p.screenshot({ path: join(target, "Mobile.png") });
    if (outcomes || fatality) await p.setViewportSize({ width: 1250, height: 940 });
    await p.pdf({
      tagged: true,
      outline: true,
      path: join(target, file + ".pdf"),
      preferCSSPageSize: true,
      printBackground: true,
      displayHeaderFooter: !fatality,
      headerTemplate: "<div></div>",
      footerTemplate: `<div style="font:9px Arial;color:#567478;width:100%;margin:0 17mm;display:flex;justify-content:space-between"><span>COVID LENS &nbsp; / &nbsp; ${fatality ? "MORTALITY" : outcomes ? "POPULATION EVIDENCE" : "TRIAL INTEGRITY"} &nbsp; · &nbsp; ${fatality ? "28" : "27"} DEC 2026</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>`,
    });
    const [dl] = await Promise.all([
      p.waitForEvent("download"),
      p.locator(".vx-actions button").first().click(),
    ]);
    await dl.saveAs(join(target, "Evidence.json"));
  } finally {
    await b.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
