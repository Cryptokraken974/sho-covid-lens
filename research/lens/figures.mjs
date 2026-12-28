import sharp from "sharp";
import { readFileSync } from "node:fs";

const files = JSON.parse(readFileSync(0, "utf8"));
if (!files.length || files.length > 12) throw Error();
const images = [];
for (const data of files) {
  const bytes = Buffer.from(data, "base64");
  const decoder = sharp(bytes, { limitInputPixels: 24000000, failOn: "error" });
  const meta = await decoder.metadata();
  if (
    !["jpeg", "png"].includes(meta.format) ||
    (meta.pages || 1) > 1 ||
    Math.min(meta.width, meta.height) < 32
  )
    throw Error();
  const {
    data: rgba,
    info: { width, height },
  } = await decoder
    .rotate()
    .resize(640, 640, { fit: "inside", withoutEnlargement: true })
    .flatten({ background: "white" })
    .ensureAlpha()
    .toColourspace("srgb")
    .raw()
    .toBuffer({ resolveWithObject: true });
  if (rgba.length !== width * height * 4) throw Error();
  images.push({
    name: "Figure " + (images.length + 1),
    rgba: new Uint8ClampedArray(rgba),
    width,
    height,
  });
}
if (process.argv[2] === "validate") console.log("true");
else {
  const { inspectPixels } = await import("../app/pixel-analysis.ts");
  console.log(
    JSON.stringify({
      ...inspectPixels(images),
      decoder: "sharp " + sharp.versions.sharp,
      dimensions: images.map(({ width, height }) => ({ sourceWidth: width, sourceHeight: height })),
    }),
  );
}
