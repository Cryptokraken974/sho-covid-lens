"""Reconcile released event, outcome and death files. Aggregate output only."""

import argparse
import json
from collections import Counter
from pathlib import Path

import pandas as pd
from lens.trial_numbers import read_fields, sha

ROOT = Path(__file__).resolve().parents[1] / "data/trial-integrity"


def read(folder, key, cols):
    meta = next(
        r for r in json.loads((ROOT / "files.json").read_text()) if r["id"] == key
    )
    p = folder / (key + "." + meta["format"])
    if p.stat().st_mode & 0o077 or sha(p) != meta["sha256"]:
        raise ValueError("Check file permissions and release digest")
    table = read_fields(p, set(cols.split()) | {"USUBJID"})
    if table.USUBJID.isna().any() or table.USUBJID.eq("").any():
        raise ValueError("Missing subject key")
    return table


def read_event(folder, name):
    f = read(
        folder,
        name,
        "AESEQ AESER AESDTH AEOUT AESTDY AEENDY AECAT AEDECOD AETERM AESTDTC AEENDTC",
    )
    for col in ["AESER", "AESDTH", "AEOUT", "AEDECOD", "AETERM", "AECAT"]:
        if col in f:
            f[col] = f[col].fillna("")
    return f.set_index(["USUBJID", "AESEQ"])


def bag(table, fields):
    # Preserve multiplicity. Distinct subjects can have identical event terms.
    return Counter(
        table.reset_index()[["USUBJID"] + fields]
        .astype("string")
        .fillna("")
        .itertuples(index=False, name=None)
    )


def reconcile(e, ad):
    src = e.index
    if not src.is_unique or not ad.index.is_unique:
        raise ValueError("Duplicate event keys")
    left = e[~src.isin(ad.index)]
    shared = e.index.intersection(ad.index)
    diff = {
        k: int(e.loc[shared, k].ne(ad.loc[shared, k]).sum())
        for k in ("AESER", "AESDTH", "AEOUT", "AEDECOD")
    }
    return {
        "reported": len(e),
        "people": e.index.get_level_values(0).nunique(),
        "analysis": len(ad),
        "matched": len(shared),
        "analysis_only": len(ad) - len(shared),
        "source_only": len(left),
        "solicited": int(left.AECAT.eq("REACTOGENICITY").sum()),
        "other": len(left) - int(left.AECAT.eq("REACTOGENICITY").sum()),
        "missing_seriousness": int(left.AESER.eq("").sum()),
        "flagged_serious": int(left.AESER.eq("Y").sum()),
        "flagged_fatal": int((left.AESDTH.eq("Y") | left.AEOUT.eq("FATAL")).sum()),
        "serious_events": int(e.AESER.eq("Y").sum()),
        "fatal_outcomes": int(e.AEOUT.eq("FATAL").sum()),
        "linked_death_events": int(e.AESDTH.eq("Y").sum()),
        "disagreements": diff,
    }


def version_check(e, b):
    if not e.index.is_unique or not b.index.is_unique or set(e.index) != set(b.index):
        raise ValueError("Incompatible event keys across releases")
    common = ["AETERM", "AESTDY", "AEENDY", "AESER", "AESDTH", "AEOUT"]
    x = bag(e, common)
    y = bag(b, common)
    # S27 sometimes adds a month to a missing date or a time without a date.
    # Preserve every fully specified day, and retain every clock time.
    dates = ["AESTDTC", "AEENDTC"]
    comparable = b.copy()
    for col in dates:
        comparable[col] = (
            b[col]
            .fillna("")
            .str.replace(r"^\d{4}-\d{2}$", "", regex=True)
            .str.replace(r"^\d{4}-\d{2}--T", "-----T", regex=True)
        )
    return {
        "s3": len(e),
        "s27": len(b),
        "same_key": len(e.index.intersection(b.index)),
        "same_key_fatal_flag_differences": int(
            e.AESDTH.ne(b.loc[e.index, "AESDTH"]).sum()
        ),
        "same_clinical_fields": sum((x & y).values()),
        "same_after_partial_date_normalization": sum(
            (bag(e, common + dates) & bag(comparable, common + dates)).values()
        ),
        "same_plus_dates": sum(
            (
                bag(e, common + ["AESTDTC", "AEENDTC"])
                & bag(b, common + ["AESTDTC", "AEENDTC"])
            ).values()
        ),
    }


def safety(folder, manufacturer):
    pfizer = manufacturer == "pfizer"
    stem = "pfizer" if pfizer else "moderna-p301-s3"
    a = read(folder, "pfizer-s1" if pfizer else "moderna-adsl", "DTHDT DTHFL TR01SDT")
    dm = read(folder, manufacturer + "-dm", "DTHFL DTHDTC RFXSTDTC")
    dd = read(folder, stem + "-dd", "DDDTC")
    ds = read(folder, stem + "-ds", "DSDECOD")
    e, ad = (read_event(folder, stem + "-" + s) for s in ("ae", "adae"))
    out = reconcile(e, ad)
    if not pfizer:
        out["versions"] = version_check(e, read_event(folder, "moderna-p301-s27-ae"))
    else:
        suppl = read_event(folder, "pfizer-ae-supp")
        compared = reconcile(suppl, read_event(folder, "pfizer-adae-supp"))
        keys = [
            "AETERM",
            "AESTDY",
            "AEENDY",
            "AESER",
            "AESDTH",
            "AEOUT",
            "AECAT",
            "AESTDTC",
            "AEENDTC",
        ]
        left, right = bag(e, keys), bag(suppl, keys)

        def reactions(diff):
            return sum(n for k, n in diff.items() if k[-3] == "REACTOGENICITY")

        out["supplement"] = {
            "events": compared,
            "added_people": len(
                set(suppl.index.get_level_values(0)) - set(e.index.get_level_values(0))
            ),
            "same_clinical_fields_and_dates": sum((left & right).values()),
            "main_only_reactions": reactions(left - right),
            "supplement_only_reactions": reactions(right - left),
        }
    analysis = a.set_index("USUBJID")
    demo = dm.set_index("USUBJID")
    if not analysis.index.is_unique or not demo.index.is_unique:
        raise ValueError("Duplicate subject key")
    date = pd.to_datetime(demo.DTHDTC.str[:10], format="%Y-%m-%d", errors="coerce")
    death = (
        pd.to_datetime(analysis.DTHDT, unit="D", origin="1960-01-01")
        if pfizer
        else pd.to_datetime(analysis.DTHDT)
    )
    ids = set(death.dropna().index)
    if not ids.issubset(date.index):
        raise ValueError("Unlinked death")

    def unique(table, col, key):
        return set(table[table[col].eq(key)].index.get_level_values(0))

    sets = {
        "demographics": set(demo.index[demo.DTHFL.eq("Y")]),
        "detail": set(dd.USUBJID),
        "disposition": set(ds.loc[ds.DSDECOD.eq("DEATH"), "USUBJID"]),
        "fatal_outcome": unique(e, "AEOUT", "FATAL"),
        "death_flag": unique(e, "AESDTH", "Y"),
        "analysis_flag": unique(ad, "AESDTH", "Y"),
        "analysis_fatal": unique(ad, "AEOUT", "FATAL"),
    }
    if pfizer:
        other = read(folder, "pfizer-s6", "DTHFL")
        sets["later_subject_file"] = set(other.loc[other.DTHFL.eq("Y"), "USUBJID"])
    gap = (
        pd.to_datetime(dd.DDDTC.str[:10], format="%Y-%m-%d", errors="coerce")
        - dd.USUBJID.map(date)
    ).dt.days
    out.update(
        deaths=len(ids),
        sources={
            k: {"people": len(v), "absent": len(ids - v), "extra": len(v - ids)}
            for k, v in sets.items()
        },
        details=len(dd),
        collection_later=int(gap.gt(0).sum()),
        collection_earlier=int(gap.lt(0).sum()),
        collection_unknown=int(gap.isna().sum()),
        date_mismatch=int(death.dropna().ne(date.reindex(death.dropna().index)).sum()),
    )
    return out


def efficacy(folder):
    z = read(
        folder,
        "pfizer-adc19ef",
        "PARAMCD AVALC PDP27FL EVALEFFL FILOCRFL ILD27FL NMPDOCFL ARMCD",
    )
    eligible = z.PARAMCD.eq("C19ONST") & z.AVALC.eq("POS")
    for col in ("PDP27FL", "EVALEFFL", "FILOCRFL", "ILD27FL"):
        eligible &= z[col].eq("Y")
    a = read(folder, "pfizer-s1", "HIVFL")
    x = z[eligible].merge(
        a[["USUBJID", "HIVFL"]], on="USUBJID", how="left", validate="one_to_one"
    )
    if not x.HIVFL.isin(["Y", "N"]).all():
        raise ValueError("Unresolved cohort")

    def counts(t):
        return [int(t.ARMCD.eq(key).sum()) for key in ["B2_P23_30", "PLACEBO"]]

    return {
        "eligible": counts(x),
        "restricted": counts(x[x.NMPDOCFL.eq("Y") & x.HIVFL.eq("N")]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    folder = parser.parse_args().inputs
    report = {k: safety(folder, k) for k in ["pfizer", "moderna"]}
    report["pfizer"]["efficacy"] = efficacy(folder)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
