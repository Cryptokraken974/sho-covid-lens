// Fixed numerical references only. No study data or input supplied to Node.
import { generatePrngSequence, COMMON_SEEDS } from "./forensics/generator.mts";
import { generateMatlabRandnSequence } from "./forensics/matlab.mts";

const seeds = [...COMMON_SEEDS, 5489];
const references = [];
for (const seed of seeds) {
  for (const family of ["numpy_rand", "numpy_randn", "python_random", "r_runif", "r_rnorm"]) {
    references.push([family, seed, generatePrngSequence(family, seed, 274)]);
  }
  references.push(["matlab_randn", seed, generateMatlabRandnSequence(seed, 274)]);
}
process.stdout.write(JSON.stringify(references));
