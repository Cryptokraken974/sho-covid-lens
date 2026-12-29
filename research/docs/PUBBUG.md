# PubBug numerical replay

The separate [random number screen](SYNTHETIC.md) uses a newer pin for the statistical reference sequences. The arithmetic calculator below remains unchanged.

COVID Lens supplies explicit numbers and printed precision to the [PubBug proof calculator](https://github.com/dnncha/pubbug/blob/bcc1caa090725979751f8b8b1f119720918ccbdb/src/lib/proof.ts). Lens owns source selection, extraction and interpretation. The replay can check the arithmetic for the supplied numbers. Two calculators can agree while using the wrong population or an incorrectly extracted value.

## Try a replay

Run this example in the research directory using Python 3.11 or later with Node.js 22.12 or later on your PATH. The adapter runs offline without a PubBug account, companion app, API key or separate package installation.

```sh
python3 - <<'PY'
from lens.pubbug import replay
print(replay([
    {"method": "percent", "inputs": [3, 8], "operator": "=", "reported": "75.0"},
    {"method": "percent", "inputs": [3, 8], "operator": "=", "reported": "37.5"},
]))
PY
python3 -m unittest discover -s tests -p test_pubbug.py -v
```

In this synthetic example the calculated result is 37.5% for both entries. The first is a mismatch. The second matches. The returned `formula` and `result` preserve the calculator’s output. Check `error` and `inconclusive` before reading `mismatch`. A failed or unsupported calculation always has `inconclusive` set.

Keep the reported value as a decimal string without a percent sign. For `percent`, the checker accepts a difference of up to half the final printed unit, with a small allowance for floating-point arithmetic. One out of 16 is exactly 6.25%. Both 6.2% and 6.3% fall on the boundary at one decimal place. A report of 6.20% has tighter precision. The separate Lens decimal half-up calculation can disagree at a tie. Inspect the rounding method before interpreting any discrepancy.

The [adapter](../lens/pubbug.py) allows equality checks for `percent`, `frequency`, `ciBound`, `oddsRatio2x2`, `sum`, `difference`, `ratio` and `product`. This list describes adapter capabilities. Each audit chooses which checks to request. An odds ratio from crude counts cannot reproduce an adjusted model. A check on interval bounds alone cannot reconstruct a confidence interval.

## Provenance and execution

The [vendored code](../vendor/pubbug/) comes from [dnncha/pubbug at bcc1caa090725979751f8b8b1f119720918ccbdb](https://github.com/dnncha/pubbug/tree/bcc1caa090725979751f8b8b1f119720918ccbdb) under the included [MIT license](../vendor/pubbug/LICENSE). The two TypeScript files use the `.mts` extension for Node’s module loader. The only source edit adds this extension to the calculator’s relative import. The helper is unchanged. The local `replay.mjs` script passes structured inputs to `calculate` and serializes the results.

| Upstream file | Original SHA-256 |
| --- | --- |
| [src/lib/proof.ts](https://github.com/dnncha/pubbug/blob/bcc1caa090725979751f8b8b1f119720918ccbdb/src/lib/proof.ts) | `95b5c660673e510c70061db0ceeb8773c5a4387feaf9addc09b7f3f3cb4c4c77` |
| [src/lib/forensics/statcheck.ts](https://github.com/dnncha/pubbug/blob/bcc1caa090725979751f8b8b1f119720918ccbdb/src/lib/forensics/statcheck.ts) | `11904c05487c600193002c3f8edc665dc6b25cde5131ed007b94356d937a8e84` |

Before launching Node, Lens compares the SHA-256 of the concatenated local files against `SOURCE_SHA256`. Reproduce the digest from the research directory with this command.

```sh
cat vendor/pubbug/proof.mts vendor/pubbug/forensics/statcheck.mts vendor/pubbug/replay.mjs | shasum -a 256
```

Each child process receives at most 512 proofs through standard input. It has a five-second timeout, an empty environment and Node file read permission for the checker directory. The fixed modules have no network calls. They receive only the method, numeric inputs, equality operator and reported decimal string. Original documents and source identifiers stay in Lens.

When updating the pin, verify the upstream license and files, review the numerical and execution changes, update the revision and hashes, and run the [replay tests](../tests/test_pubbug.py). Keep previous audit records tied to their original revision.
