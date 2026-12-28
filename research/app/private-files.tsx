"use client";
import { useRef, useState } from "react";
import {
  Download,
  FileSpreadsheet,
  Image as ImageIcon,
  LockKeyhole,
  Play,
  Table2,
  Upload,
  X,
} from "lucide-react";
import { inspectData } from "./data-analysis";
import { inspectWorkbooks } from "./workbook-analysis";
import { inspectPixels, type PixelImage } from "./pixel-analysis";
import { Badge, Region } from "./forensics-view";
const modes = {
  data: {
    name: "Patient records",
    icon: Table2,
    accept: ".csv,.tsv",
    types: /\.(csv|tsv)$/i,
    limit: 8,
    unit: "records",
    tip: "CSV or TSV · Up to 8 files and 8 MB total",
    description:
      "Compare numeric records for repeated blocks, transformed columns, cycles and unusual final digits. Use one header row. Column labels help align measurements between files.",
  },
  workbook: {
    name: "Workbook formulas",
    icon: FileSpreadsheet,
    accept: ".xlsx",
    types: /\.xlsx$/i,
    limit: 8,
    unit: "formula cells",
    tip: "XLSX · Up to 8 workbooks and 16 MiB total",
    description:
      "Trace random formulas to cells that reference them, including supported ranges and references between worksheets. No formula or macro is executed.",
  },
  images: {
    name: "Figure comparison",
    icon: ImageIcon,
    accept: ".jpg,.jpeg,.png",
    types: /\.(png|jpe?g)$/i,
    limit: 12,
    unit: "image comparisons",
    tip: "JPEG or PNG · Up to 12 images and 32 MiB total",
    description:
      "Look for repeated panels and copied regions within or across images, including rotated and reflected areas. For best results compare individual panels.",
  },
} as const;
type Mode = keyof typeof modes;
type Finding =
  | ReturnType<typeof inspectData>["findings"][number]
  | ReturnType<typeof inspectPixels>["findings"][number];
type Result = { checked: number; limited: boolean; findings: Finding[] };
type Preview = { src: string; width: number; height: number };
async function decode(file: File, i: number) {
  const sig = new Uint8Array(await file.slice(0, 8).arrayBuffer());
  if (
    !(sig[0] === 255 && sig[1] === 216 && sig[2] === 255) &&
    !(sig[0] === 137 && sig[1] === 80 && sig[2] === 78 && sig[3] === 71)
  )
    throw Error("Select a PNG or JPEG image.");
  const source = await createImageBitmap(file).catch(() => {
    throw Error("Image " + (i + 1) + " could not be decoded.");
  });
  try {
    if (source.width * source.height > 24000000) throw Error("Use image files up to 24 megapixels.");
    const scale = Math.min(1, 640 / Math.max(source.width, source.height)),
      w = Math.max(1, Math.round(source.width * scale)),
      h = Math.max(1, Math.round(source.height * scale));
    const canvas = document.createElement("canvas");
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw Error("Image processing unavailable in this browser.");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, w, h);
    ctx.drawImage(source, 0, 0, w, h);
    return {
      pixels: { name: "Image " + (i + 1), width: w, height: h, rgba: ctx.getImageData(0, 0, w, h).data },
      preview: { width: w, height: h, src: canvas.toDataURL("image/png") },
    };
  } finally {
    source.close();
  }
}
export function PrivateFiles() {
  const [mode, setMode] = useState<Mode>("data"),
    [files, setFiles] = useState<File[]>([]),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [result, setResult] = useState<Result>(),
    [previews, setPreviews] = useState<Preview[]>([]),
    [demo, setDemo] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const current = modes[mode];
  function reset() {
    setFiles([]);
    setError("");
    setPreviews([]);
    setResult(undefined);
    setDemo(false);
    if (picker.current) picker.current.value = "";
  }
  function choose(batch: File[]) {
    reset();
    if (
      batch.length > current.limit ||
      batch.some((f) => !current.types.test(f.name)) ||
      batch.reduce((n, f) => n + f.size, 0) >
        (mode === "data" ? 8000000 : (mode === "workbook" ? 16 : 32) * 1024 * 1024)
    ) {
      setError("Check file types and sizes. " + current.tip);
      return;
    }
    setFiles(batch);
  }
  async function run(batch: File[], example: boolean) {
    setError("");
    setResult(undefined);
    setPreviews([]);
    setBusy(true);
    setDemo(example);
    try {
      await new Promise((resolve) => setTimeout(resolve, 25));
      if (mode === "data") {
        const inputs = await Promise.all(batch.map(async (f) => ({ name: "", text: await f.text() })));
        setResult(inspectData(inputs));
      } else if (mode === "workbook") {
        setResult(await inspectWorkbooks(batch));
      } else {
        const data: PixelImage[] = [],
          thumbs: Preview[] = [];
        for (const [i, file] of batch.entries()) {
          const { pixels, preview } = await decode(file, i);
          data.push(pixels);
          thumbs.push(preview);
        }
        setResult(inspectPixels(data));
        setPreviews(thumbs);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "The selected files could not be analyzed.");
    } finally {
      setBusy(false);
    }
  }
  function example() {
    const file = new File(
      [
        "id,age,bp,weight\n1,45,128,63\n2,33,119,70\n3,52,136,68\n4,29,111,58\n5,45,128,63\n6,33,119,70\n7,52,136,68\n8,29,111,58",
      ],
      "synthetic-records.csv",
    );
    choose([file]);
    void run([file], true);
  }
  function save() {
    if (!result) return;
    const blob = new Blob(
      [
        JSON.stringify(
          {
            schema: "covid-lens/private-forensics-v1",
            version: "1.0.0",
            mode,
            synthetic: demo,
            files: files.length,
            ...result,
          },
          null,
          2,
        ),
      ],
      { type: "application/json" },
    );
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "lens-" + mode + "-review.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  return (
    <>
      <div className="pr-mast">
        <h1>Private files</h1>
        <p>Screen de-identified data or source figures on this device.</p>
      </div>
      <div className="fx-private">
        <div className="panel fx-picker">
          <div className="fx-modes">
            {(Object.keys(modes) as Mode[]).map((k) => {
              const Icon = modes[k].icon;
              return (
                <button
                  key={k}
                  aria-pressed={k === mode}
                  disabled={busy}
                  onClick={() => {
                    if (mode !== k) {
                      reset();
                      setMode(k);
                    }
                  }}
                >
                  <Icon size={17} />
                  {modes[k].name}
                </button>
              );
            })}
          </div>
          <p>{current.description}</p>
          <div
            className="fx-drop"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              if (!busy) choose(Array.from(e.dataTransfer.files));
            }}
          >
            <Upload size={23} />
            <b>{files.length ? "Replace files" : "Choose or drop files"}</b>
            <small>{current.tip}</small>
            <input
              aria-label="Choose local files"
              type="file"
              ref={picker}
              disabled={busy}
              multiple
              accept={current.accept}
              onChange={(e) => choose(Array.from(e.target.files ?? []))}
            />
          </div>
          {files.map((f, i) => (
            <div className="fx-file" key={i}>
              <small>File {i + 1}</small>
              {f.name}
            </div>
          ))}
          {!!error && (
            <p role="alert" className="problem">
              {error}
            </p>
          )}
          <div className="between">
            <button
              disabled={busy || !files.length}
              className="ig-primary"
              onClick={() => run(files, demo)}
            >
              <Play size={15} />
              {busy ? "Analyzing…" : "Analyze locally"}
            </button>
            {files.length > 0 ? (
              <button disabled={busy} className="action" onClick={reset}>
                <X size={15} />
                Clear files
              </button>
            ) : (
              mode === "data" && (
                <button className="action" onClick={example}>
                  Try synthetic data
                </button>
              )
            )}
          </div>
          <div className="fx-private-note">
            <LockKeyhole size={16} />{" "}
            <span>
              Files stay in this tab. The report omits filenames, patient values, formulas and images.
              Clearing files or leaving this page removes the results from view.
            </span>
          </div>
        </div>
        <section className="fx-local-result">
          {!result ? (
            <div className="fx-empty panel" role="status">
              <current.icon size={32} />
              <h2>{busy ? "Checking files…" : "Local results"}</h2>
              <p>
                {mode === "data"
                  ? "Row numbers include the header. Columns are numbered from left to right. IDs are excluded where recognized."
                  : mode === "workbook"
                    ? "Results show worksheet numbers, cell addresses and dependency paths. Named ranges and dynamic references can limit coverage."
                    : "Matches will appear in pairs, with the compared regions outlined. Cropping, scaling, blur or compression can hide similarities."}
              </p>
            </div>
          ) : (
            <>
              <div className="panel fx-local-head between">
                <div>
                  <h2>{demo ? "Synthetic example" : "Local results"}</h2>
                  <p>
                    {result.checked.toLocaleString("en-US")} {current.unit} · {result.findings.length}{" "}
                    findings
                  </p>
                </div>
                <button className="action" onClick={save}>
                  <Download size={15} />
                  Export JSON
                </button>
              </div>
              {result.limited && (
                <p className="fx-info">
                  Partial coverage. File structure, image detail or search limits restricted this scan.
                </p>
              )}
              {!result.findings.length && (
                <div className="panel fx-empty">
                  <p>No matching patterns found. A negative screen cannot verify data authenticity.</p>
                </div>
              )}
              {result.findings.map((item, k) => (
                <article key={k} className="fx-card panel">
                  <Badge state={item.state} />
                  <h2>{item.title}</h2>
                  <p>{item.summary}</p>
                  <div className="fx-evidence">
                    {item.evidence.map((e, i) => (
                      <div key={i} className="fx-cell">
                        <small>
                          File {e.index + 1} · {"locator" in e ? e.locator : "Region " + (i + 1)}
                        </small>
                        {"x" in e && previews[e.index] && <Region {...previews[e.index]} box={e} />}
                        <p>{e.text}</p>
                      </div>
                    ))}
                  </div>
                  <div className="fx-why">
                    <b>What to verify</b>
                    <p>{item.detail}</p>
                  </div>
                </article>
              ))}
            </>
          )}
        </section>
      </div>
    </>
  );
}
