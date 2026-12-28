// COVID Lens bridge. Only the two pinned PubBug modules supply the numerical calculation.
import { calculate } from "./proof.mts";

let input = "";
for await (const bytes of process.stdin) input += bytes;
const results = JSON.parse(input).map((proof) => {
  try {
    if (!proof) throw new Error("Unsupported PubBug inputs.");
    return { ...calculate(proof), error: "" };
  } catch (error) {
    return { result: "", formula: "", mismatch: false, inconclusive: true, error: error.message };
  }
});
process.stdout.write(JSON.stringify(results));
