"""Build the versioned read model. An exact rebuild contains no wall-clock timestamps."""
from hashlib import sha256
from pathlib import Path
import json

from . import model, rules

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "benchmarks.json"
OUTPUT = ROOT / "app" / "generated" / "review.json"


def project(data):
    db = model.load(data)
    try:
        cases = []
        docs = {d["id"]: d for d in data["documents"]}
        for case in data["cases"]:
            comp = next(c for c in data["comparisons"] if c["id"] == case["comparison_id"])
            study = next(s for s in data["studies"] if s["id"] == comp["study_id"])
            claim = next(q for q in data["claims"] if q["id"] == comp["claim_id"])
            linked = db.execute("""
                SELECT d.id, l.role FROM documents d JOIN links l ON d.id=l.document_id
                WHERE l.comparison_id=? ORDER BY d.published_on, d.id
            """, (comp["id"],))
            sources = [dict(docs[key], role=role) for key, role in linked]
            results = sorted(
                [dict(r, checks=rules.percentages(r)) for r in data["results"] if r["comparison_id"] == comp["id"]],
                key=lambda r: docs[r["document_id"]]["published_on"],
            )
            state = rules.evaluate(case["rule"], comp["claim_id"], sources, results)
            if state != case["expected"]:
                raise ValueError(f"{case['id']}: expected {case['expected']}, observed {state}")
            public = {k: v for k, v in case.items() if k != "expected"}
            cases.append(dict(public, state=state, study=study, claim=claim,
                              comparison=comp, sources=sources, results=results))
        digest = sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()
        return {
            "schema": "covid-lens/review-v1", "ruleset": rules.VERSION, "input_sha256": digest,
            "methods": [{"id": k, "name": label, "description": detail}
                        for k, (label, detail) in rules.METHODS.items()],
            "cases": cases,
        }
    finally:
        db.close()


def main():
    report = project(json.loads(DATA.read_text(encoding="utf-8")))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    artifact = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != artifact:
        OUTPUT.write_text(artifact, encoding="utf-8")
    print(f"Checked {len(report['cases'])} benchmark cases · rules {rules.VERSION} · {report['input_sha256'][:12]}")


if __name__ == "__main__":
    main()
