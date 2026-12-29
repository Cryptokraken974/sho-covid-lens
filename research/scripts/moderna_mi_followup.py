"""Reconcile P301 post-dose MI records across safety, history and exposure files.

Run python -m scripts.moderna_mi_followup PRIVATE_DIRECTORY from research.
Use the restricted input layout of moderna_mi and mi_narratives, plus the
owner-only files below in moderna-mi-followup/. Only aggregates go to stdout.
An optional --private-output FILE creates a sensitive, owner-only file in an
existing private directory outside the repository. Never publish that file.
"""

import argparse
import json
import os
import re
from collections import Counter
from pathlib import Path

import pandas as pd

from scripts.moderna_assessments import EXTRA, RISK
from scripts.moderna_day0 import INPUTS, RELEASE, iso, load, require
from scripts.moderna_mi import KEY, S27, events, participants

FOLLOWUP = {
    "pr": (
        "moderna-p301-s3-pr.jmp",
        "2204343328732",
        "e6d6f00f407e47b2c95ca74b72585befcb2afa31701723d8390794453997fa12",
    ),
    "ec": (
        "moderna-p301-s3-ec.xpt",
        "2204342594332",
        "7966482e5d50077279d0a29542cfd02a01380f4a9e03e7b043e09050c1652417",
    ),
    "suppds": (
        "moderna-p301-s3-suppds.xpt",
        "2204342623132",
        "d02787cb4b2800911c29f1bbc5c1b03560e9492e1809878aae34d98724b58a90",
    ),
    "suppdm": (
        "moderna-p301-s3-suppdm.xpt",
        "2204342577532",
        "81cf04069d741167a1fac5857e192fa81c8d76641c714380d6a147fc64775700",
    ),
    "adex": (
        "moderna-p301-s3-adex.xpt",
        "2204343218332",
        "8cf683911675600a7769ead4c763ff59a66568a342f1ef958340ddc925a90f68",
    ),
}
FILES = {
    **{k: INPUTS[k] for k in ("ae", "adsl", "dm", "ex")},
    **{k: EXTRA[k] for k in ("adae", "mh", "admh", "ho")},
    "ds": (
        "moderna-p301-s3-ds.jmp",
        "2204343347932",
        "1aaec29bcd7be7fc1f1739170b3e1feead3fb0e6c669104ac25e455921b5a3e0",
    ),
    "suppae": (
        "moderna-p301-s3-suppae.xpt",
        "2204342551132",
        "b8cbfe16a1db3b719b137730be7666e9d5e40a233ac60b238fabb8a5c7567c9d",
    ),
    "s27_ae": S27,
    **FOLLOWUP,
}
# Distinct people with a history entry in each category. Categories can overlap.
HISTORY = {
    "Prior MI": {"Myocardial infarction", "Acute myocardial infarction"},
    "Coronary artery disease": {"Coronary artery disease"},
    "Hypertension": {"Hypertension"},
    "High blood lipids": {
        "Hyperlipidaemia",
        "Hypercholesterolaemia",
        "Blood cholesterol increased",
    },
    "Type 2 diabetes": {"Type 2 diabetes mellitus"},
    "Atrial fibrillation": {"Atrial fibrillation"},
    "Stroke": {"Ischaemic stroke", "Cerebrovascular accident"},
    "Heart failure or cardiomyopathy": {"Cardiac failure", "Ischaemic cardiomyopathy"},
    "Chronic kidney disease": {"Chronic kidney disease"},
    "Coronary bypass": {"Coronary artery bypass"},
    "Peripheral arterial disease": {"Peripheral arterial occlusive disease"},
    "Previous tobacco use": {"Ex-tobacco user"},
    "Sleep apnoea": {"Sleep apnoea syndrome"},
}
AGE = ["18–54", "55–64", "65–74", "75+"]
DAYS = ["0–6", "7–13", "14–27", "28–55", "56+"]
ID = "USUBJID"


def table(root, k, columns, ids):
    folder = root / "moderna-mi-followup" if k in FOLLOWUP else root
    data = load(folder, k, columns.split(), inputs=FILES)
    return data[data[ID].isin(ids)].copy()


def selected(root):
    p = participants(root)
    all_mi, _, _ = events(root, p)
    second = (
        all_mi.blind
        & all_mi.arm.eq("mRNA-1273")
        & all_mi.start.ge(all_mi.id.map(p.DOSE2DT))
        & all_mi.elapsed.between(7, 27)
    )
    crossed = (
        ~all_mi.blind
        & all_mi.arm.eq("Placebo")
        & all_mi.start.ge(all_mi.id.map(p.open_vaccine))
    )
    require(second.sum() == 4 and crossed.sum() == 7, "Review selection")
    cases = all_mi[second | crossed].copy()
    require(cases.id.is_unique, "Multiple records per person")
    cases["cohort"] = cases.blind.map({True: "dose2", False: "crossover"})
    return p.loc[cases.id].copy(), cases


def disposition(root, p, cases):
    dm = table(root, "dm", "AGE SEX", p.index)
    require(
        len(dm.merge(p.reset_index(), on=[ID, "AGE", "SEX"], validate="1:1")) == len(p),
        "Demographic linkage",
    )
    supp = (
        table(root, "suppdm", "QNAM QVAL", p.index)
        .pivot(index=ID, columns="QNAM", values="QVAL")
        .reindex(p.index)
    )
    derived = pd.to_numeric(supp.AGE_DER)
    require(
        derived.sub(p.AGE).abs().le(1).all() and supp.UNBLNDYN.eq("Y").all(),
        "Age or unblinding record",
    )
    bins = [17, 54, 64, 74, 130]
    require(pd.cut(derived, bins).eq(pd.cut(p.AGE, bins)).all(), "Age band")
    d = table(root, "ds", "DSSEQ DSDECOD DSSTDTC EPOCH", p.index)
    for code, field in [("RANDOMIZED", "RANDDT"), ("TREATMENT UNBLINDED", "UBLDDT")]:
        z = d[d.DSDECOD.eq(code)]
        require(
            len(z) == len(p)
            and z[ID].is_unique
            and iso(z.DSSTDTC).eq(z[ID].map(p[field])).all(),
            "Disposition dates",
        )
    aux = table(root, "suppds", "IDVARVAL QNAM QVAL", p.index)
    aux = aux[aux.QNAM.eq("IRTVISDT")].copy()
    aux["DSSEQ"] = pd.to_numeric(aux.IDVARVAL)
    joined = aux.merge(d, on=[ID, "DSSEQ"], validate="1:1")
    require(
        len(joined) == len(aux)
        and joined[ID].nunique() == len(p)
        and iso(joined.QVAL).eq(joined[ID].map(p.UBLDDT)).all(),
        "IRT dates",
    )
    complete = d[d.DSDECOD.eq("COMPLETED")]
    crossover = cases.loc[~cases.blind, "id"]
    require(
        set(complete.loc[complete.EPOCH.eq("BLINDED TREATMENT"), ID]) == set(p.index),
        "Blinded treatment status",
    )
    require(
        set(complete.loc[complete.EPOCH.eq("OPEN LABEL TREATMENT"), ID])
        == set(crossover)
        and set(supp.index[supp.UNBLMRNA.eq("Y")]) == set(crossover),
        "Open-label treatment status",
    )
    require(
        p.EOSSTT.eq("ONGOING").all() and p.EOSDT.isna().all() and p.DTHDT.isna().all(),
        "Follow-up status",
    )
    return {
        "dm_age_sex": len(dm),
        "other_age_disagreements": int(derived.ne(p.AGE).sum()),
        "treatment_completions": len(complete),
        "unblinding_records": len(aux),
        "ongoing": len(p),
    }


def injections(root, p, cases):
    columns = "VISIT EXTRT EXDOSE EXSTDTC EXDOSU"
    ex = table(root, "ex", columns + " EXLNKID", p.index)
    ec = table(root, "ec", "VISIT ECTRT ECDOSE ECSTDTC ECDOSU ECLNKID ECOCCUR", p.index)
    ec = ec.rename(
        columns={"ECTRT": "EXTRT", "ECSTDTC": "EXSTDTC", "ECLNKID": "EXLNKID"}
    )
    ad = table(root, "adex", columns, p.index)
    require(len(ex) == len(ec) == len(ad), "Dose files differ")
    require(
        len(
            ex.merge(
                ec, on=[ID, "VISIT", "EXTRT", "EXSTDTC", "EXLNKID"], validate="1:1"
            )
        )
        == len(ex),
        "Collected exposure",
    )
    require(
        len(ex.merge(ad, on=[ID, *columns.split()], validate="1:1")) == len(ex),
        "Analysis exposure",
    )
    require(
        ec.ECOCCUR.eq("Y").all()
        and ec.ECDOSE.eq(0.5).all()
        and ec.ECDOSU.eq("mL").all(),
        "Recorded injection volume",
    )
    ex["active"] = ex.EXTRT.eq("mRNA-1273")
    require(
        ex.EXTRT.isin(["mRNA-1273", "PLACEBO"]).all()
        and ex.EXDOSE.eq(ex.active.astype(int) * 100).all()
        and ex.EXDOSU.eq("ug").all(),
        "Recorded dose",
    )
    ex["given"] = iso(ex.EXSTDTC)
    ex["open_label"] = ex.VISIT.str.contains("OL-")
    require(
        ex.given.notna().all() and not ex.duplicated([ID, "given"]).any(),
        "Injection order",
    )
    ex = ex.sort_values("given")
    records = {}
    for t in cases.itertuples():
        all_doses = ex[ex[ID].eq(t.id)]
        rows = all_doses[all_doses.given.le(t.start)]
        active = rows[rows.active]
        require(
            len(active) > 0
            and rows.active.iloc[-1]
            and t.start > active.given.iloc[-1],
            "Active dose order",
        )
        require(
            all_doses.given.iloc[0] == p.at[t.id, "TR01SDT"]
            and all_doses.given.iloc[1] == p.at[t.id, "DOSE2DT"],
            "Blinded dose dates",
        )
        require(
            len(all_doses) == (2 if t.blind else 4)
            and all_doses.active.tolist()
            == ([True, True] if t.blind else [False, False, True, True]),
            "Exposure sequence",
        )
        require(active.open_label.eq(not t.blind).all(), "Active period")
        if not t.blind:
            require(
                p.at[t.id, "UBLDDT"]
                <= active.given.iloc[0]
                == p.at[t.id, "open_vaccine"],
                "Crossover date",
            )
        records[t.id] = {
            "dose": len(active),
            "injection": len(rows),
            "day": int((t.start - active.given.iloc[-1]).days),
            "from_first": int((t.start - active.given.iloc[0]).days),
            "from_first_injection": int((t.start - rows.given.iloc[0]).days),
            "later_active_doses": int(
                (all_doses.active & all_doses.given.gt(t.start)).sum()
            ),
        }
    return records, len(ex)


def history(root, p):
    fields = "MHSEQ MHCAT MHDECOD MHENRTPT"
    mh = table(root, "mh", fields + " MHENTPT MHSTDTC", p.index)
    ad = table(root, "admh", fields, p.index)
    mh = mh[mh.MHCAT.eq("GENERAL")]
    ad = ad[ad.MHCAT.eq("GENERAL")]
    require(
        len(mh)
        == len(ad)
        == len(mh.merge(ad, on=[ID, *fields.split()], validate="1:1")),
        "General history codes",
    )
    ongoing = mh[mh.MHENRTPT.eq("ONGOING")]
    require(
        pd.to_datetime(ongoing.MHENTPT, format="%m/%d/%Y")
        .le(ongoing[ID].map(p.TR01SDT))
        .all(),
        "Ongoing baseline flags",
    )
    # Use latest plausible start date for year/month precision, never impute onset.
    y = mh.MHSTDTC.str.fullmatch(r"\d{4}", na=False)
    m = mh.MHSTDTC.str.fullmatch(r"\d{4}-\d{2}", na=False)
    latest = pd.to_datetime(mh.MHSTDTC, format="mixed", errors="coerce")
    latest.loc[y] = latest.loc[y] + pd.offsets.YearEnd(0)
    latest.loc[m] = latest.loc[m] + pd.offsets.MonthEnd(0)
    verified = mh[latest.lt(mh[ID].map(p.TR01SDT)) | mh.MHENRTPT.eq("ONGOING")]
    require(mh[ID].nunique() == len(p), "Missing medical histories")
    require(
        p[RISK].notna().any(axis=1).eq(p.RISKGR1.eq("At Risk")).all(),
        "Screening risk flags",
    )
    for terms in HISTORY.values():
        require(
            set(verified.loc[verified.MHDECOD.isin(terms), ID])
            == set(mh.loc[mh.MHDECOD.isin(terms), ID]),
            "Unverified history could affect counts",
        )
    records = {}
    for key in p.index:
        row = p.loc[key]
        terms = set(verified.loc[verified[ID].eq(key), "MHDECOD"])
        conditions = [label for label, match in HISTORY.items() if match & terms]
        if float(row.BMIBL) >= 30:
            conditions.append("BMI ≥30")
        records[key] = {
            "conditions": conditions,
            "screening_risk": bool(row[RISK].notna().any()),
            "screening_cardiac": bool(pd.notna(row.RSKF2)),
            "ongoing_conditions": int(ongoing[ID].eq(key).sum()),
            "baseline_covid_negative": bool(row.SCOV2BL == "Negative"),
        }
    return records, {
        "history_rows": len(mh),
        "verified_history_rows": len(verified),
        "ongoing_history_rows": len(ongoing),
    }


def clinical(root, cases, doses):
    ids = cases.id
    source = "AESEQ AESER AESDTH AEREL AERELNST AESLIFE AESHOSP AETOXGR AEOUT AEDECOD AESTDTC AEENDTC"
    ae = table(root, "ae", source, ids)
    analysis = table(
        root,
        "adae",
        source + " AREL ICUAD ICUDAY AEHSTDTC AEHENDTC MDOSREF MRDSTDY DOS2DTM",
        ids,
    )
    require(iso(ae.AESTDTC).notna().all(), "Partial adverse-event dates")
    idx = cases[KEY]
    selected_ae = ae.merge(idx, on=KEY, validate="1:1")
    selected_ad = analysis.merge(idx, on=KEY, validate="1:1")
    for col in source.split():
        left = selected_ae.set_index(KEY, drop=False).sort_index()[col]
        right = selected_ad.set_index(KEY, drop=False).sort_index()[col]
        require(
            left.fillna("").eq(right.fillna("")).all(), "Discordant serious-event data"
        )
    sup = table(root, "suppae", "IDVAR IDVARVAL QNAM QVAL", ids)
    sup = sup[sup.IDVAR.eq("AESEQ")].copy()
    sup["AESEQ"] = pd.to_numeric(sup.IDVARVAL, errors="coerce")
    values = (
        sup.merge(idx, on=KEY)
        .pivot(index=KEY, columns="QNAM", values="QVAL")
        .reset_index()
    )
    full = selected_ad.merge(values, on=KEY, validate="1:1")
    require(
        len(full) == len(cases)
        and full.AEREL.eq(full.AREL).all()
        and full.AERELNST.eq("NOT RELATED").all(),
        "Causality fields",
    )
    ho = table(root, "ho", "HOSPID HODECOD HOOCCUR HOSTDTC HOENDTC", ids)
    visits = ho[ho.HOOCCUR.eq("Y")].merge(
        full, left_on=[ID, "HOSPID"], right_on=[ID, "HOSPIDX"], validate="many_to_one"
    )
    hospital = visits[visits.HODECOD.eq("HOSPITAL")]
    icu = visits[visits.HODECOD.eq("ICU")]
    require(
        set(hospital[ID]) == set(ids) and hospital[ID].is_unique, "Admission linkage"
    )
    require(
        hospital.HOSTDTC.eq(hospital.AEHOSPST).all()
        and hospital.HOENDTC.eq(hospital.AEHOSPEN).all(),
        "Hospital and supplemental dates",
    )
    require(
        full.AEHSTDTC.eq(full.AEHOSPST).all() and full.AEHENDTC.eq(full.AEHOSPEN).all(),
        "Analysis dates",
    )
    require(
        full.AEICUSTD.isin(["Y", "N"]).all()
        and set(icu[ID]) == set(full.loc[full.AEICUSTD.eq("Y"), ID])
        and full.AEICUSTD.eq(full.ICUAD.fillna("N")).all(),
        "ICU checks",
    )
    require(
        full.AESER.eq("Y").all()
        and full.AESHOSP.eq("Y").all()
        and full.AETRTEM.eq("Y").all(),
        "Seriousness",
    )
    require(
        full.AECVDIAG.eq("No").all() and full.AESOFL.eq("N").all(),
        "Event classification",
    )
    require(full.AESEVSTD.str[6].eq(full.AETOXGR).all(), "Grade corroboration")
    records = {}
    for row in full.itertuples():
        dose = doses[row.USUBJID]
        stage = "OL Vaccination" if dose["injection"] > 2 else "Vaccination"
        elapsed = dose["day"]
        if len(row.AESTDTC) > 10:
            require(row.MDOSREF == "Vaccination 2", "Time-stamped event needs review")
            time_delta = pd.Timestamp(row.AESTDTC) - pd.Timestamp(row.DOS2DTM)
            elapsed = time_delta.days
            require(elapsed in [dose["day"] - 1, dose["day"]], "Check partial day")
        require(
            row.MDOSREF == f"{stage} {dose['dose']}" and row.MRDSTDY == elapsed + 1,
            "Most recent dose",
        )
        start = pd.Timestamp(row.AESTDTC[:10])
        others = ae[ae[ID].eq(row.USUBJID) & ae.AESEQ.ne(row.AESEQ)]
        days = (start - iso(others.AESTDTC)).dt.days
        previous = others[days.between(1, 27)]
        same = others[days.eq(0)]
        records[row.USUBJID] = {
            "hospitalized": row.AESHOSP == "Y",
            "icu": row.AEICUSTD == "Y",
            "icu_days_documented": bool(pd.notna(row.ICUDAY)),
            "life_threatening": row.AESLIFE == "Y",
            "grade": int(row.AETOXGR),
            "admission_offset": (pd.Timestamp(row.AEHOSPST) - start).days,
            "discharge_offset": (pd.Timestamp(row.AEHOSPEN) - start).days,
            "prior_27d_events": sorted(set(previous.AEDECOD)),
            "prior_27d_serious": sorted(
                set(previous.loc[previous.AESER.eq("Y"), "AEDECOD"])
            ),
            "same_day_events": sorted(set(same.AEDECOD)),
            "other_covid_code_nearby": bool(
                others.loc[days.between(0, 27), "AEDECOD"]
                .str.contains("covid|sars", case=False)
                .any()
            ),
            "other_treatment_related": row.AERELNST == "RELATED",
        }
    return records, {
        "onset_with_time": int(full.AESTDTC.str.len().gt(10).sum()),
        "hospital_records": len(hospital),
        "icu_records": len(icu),
        "suppae_links": len(full),
    }


def procedures(root, cases, narr, patterns):
    """Match dated procedures across two representations of the sponsor records."""
    pr = table(root, "pr", "PRSEQ PRTRT PRCAT PRSTDTC", cases.id)
    require(not pr.duplicated([ID, "PRSEQ"]).any(), "Duplicate procedures")
    lag = (iso(pr.PRSTDTC) - pr[ID].map(cases.set_index(ID).start)).dt.days
    undated = pr.loc[lag.isna(), "PRTRT"]
    require(
        not undated.str.contains(
            "|".join(patterns.values()) + "|heart cath", case=False, na=False
        ).any(),
        "Undated cardiac procedure",
    )
    near = pr[lag.between(0, 7)]
    require(near.PRCAT.eq("CONCOMITANT PROCEDURES").all(), "Review procedure scope")
    result = {
        "procedure_rows": len(pr),
        "undated_procedure_rows": len(undated),
        "procedure_rows_days_0_7": len(near),
        "people_with_procedure_days_0_7": near[ID].nunique(),
    }
    for key in ["coronary_procedure", "echo", "ecg"]:
        match = near.PRTRT.str.contains(patterns[key], case=False, na=False)
        people = set(near.loc[match, ID])
        require(
            people == {person for person in narr if narr[person][key]},
            "Procedure linkage",
        )
        result["pr_" + key] = len(people)
    # Broader search only. Heart catheterization alone does not establish coronary intervention.
    cardiac = near.PRTRT.str.contains(r"heart cath", case=False, na=False)
    coronary = near.PRTRT.str.contains(
        patterns["coronary_procedure"], case=False, na=False
    )
    result["pr_coronary_or_heart_catheterization"] = near.loc[
        cardiac | coronary, ID
    ].nunique()
    return result


def core(root):
    p, cases = selected(root)
    checks = disposition(root, p, cases)
    doses, n = injections(root, p, cases)
    checks["injection_rows"] = n
    histories, m = history(root, p)
    checks.update(m)
    outcomes, k = clinical(root, cases, doses)
    checks.update(k)
    return p, cases, doses, histories, outcomes, checks


def margins(rows):
    def distribution(field, labels=None):
        counts = Counter(str(row[field]) for row in rows)
        labels = list(map(str, labels)) if labels is not None else sorted(counts)
        require(set(counts) <= set(labels), "Unexpected margin value")
        return {key: counts[key] for key in labels}

    def intervals(field, bins, labels):
        counts = Counter(pd.cut([row[field] for row in rows], bins, labels=labels))
        require(set(counts) <= set(labels), "Unexpected interval")
        return {key: counts[key] for key in labels}

    counts = Counter(k for row in rows for k in set(row["conditions"]))
    return {
        "n": len(rows),
        "dose": distribution("dose", [1, 2]),
        "injection": distribution("injection", [1, 2, 3, 4]),
        "day_band": intervals("day", [-1, 6, 13, 27, 55, 999], DAYS),
        "age_band": intervals("age", [17, 54, 64, 74, 130], AGE),
        "sex": distribution("sex", ["M", "F"]),
        "grade": distribution("grade", [3, 4]),
        "term": distribution("term"),
        "related": distribution("related", ["NOT RELATED", "RELATED"]),
        "conditions": {k: counts[k] for k in [*HISTORY, "BMI ≥30"]},
        **{
            k: sum(bool(row[k]) for row in rows)
            for k in [
                "serious",
                "fatal",
                "hospitalized",
                "icu",
                "icu_days_documented",
                "life_threatening",
                "screening_risk",
                "screening_cardiac",
                "baseline_covid_negative",
                "prior_27d_events",
                "prior_27d_serious",
                "same_day_events",
                "other_covid_code_nearby",
                "other_treatment_related",
                "later_active_doses",
            ]
        },
        "prior_mi_cad_or_bypass": sum(
            bool(
                {"Prior MI", "Coronary artery disease", "Coronary bypass"}
                & set(row["conditions"])
            )
            for row in rows
        ),
        "any_condition": sum(bool(row["conditions"]) for row in rows),
        "recovered": sum(row["outcome"] == "RECOVERED/RESOLVED" for row in rows),
        "admitted_before_mi": sum(row["admission_offset"] < 0 for row in rows),
        "admitted_same_day": sum(row["admission_offset"] == 0 for row in rows),
        "no_reason_recorded": sum(not row["reason"] for row in rows),
    }


METHODS = [
    "Count each person once. Select the four blinded vaccine recipients with a coded MI on days 7–27 after dose two and all original placebo recipients with an MI after open-label vaccination in the released records. These windows have different durations.",
    "Match EC, EX and ADEX by participant, visit, product and timestamp. Count injections through onset, including placebo, and count active doses separately. Day 0 is the latest active injection. Day bands use calendar dates. The one timed onset agrees with the sponsor’s relative day using completed 24-hour intervals plus one. The ten date-only records agree using calendar days plus one.",
    "Check randomization and unblinding against DS, SUPPDS and ADSL. Treatment completion concerns injections. All eleven remained in follow-up at this data cut. DM and ADSL agree on age and sex. One supplemental derived age differs by one year within the same age band.",
    "Reconcile MH and ADMH general history. Count coded conditions documented as ongoing at baseline or known to start before the first blinded injection even at the latest possible day of a partial date. Add baseline BMI ≥30 kg/m² from ADSL. Each condition counts distinct people, and categories overlap. Including the ten remaining general history rows with uncertain timing changes none of the category counts. Missing entries cannot establish absence.",
    "Screening risk flags concern the study’s predefined COVID-19 risk factors. The cardiac flag is for significant cardiac disease. Neither flag is a complete cardiovascular risk assessment.",
    "Compare AE and ADAE seriousness, investigator attribution, outcome and event dates. Link SUPPAE and HO for hospital and intensive care admissions. The life-threatening seriousness criterion and the severity grade are separate fields. Recovery describes the recorded event outcome and does not establish a lack of lasting effects.",
    "Check the same dated procedure patterns against the PR procedure file from onset through day 7. Three undated procedures were excluded. None matched the cardiac patterns. A broader search also includes heart catheterization, which alone cannot establish that a coronary intervention took place.",
    "Count other dated adverse events starting in the prior 27 calendar days separately from same-day events. Search other coded terms for COVID or SARS from day −27 to onset inclusive. A negative baseline result or absent code cannot rule out intervening infection.",
]

FINDINGS = [
    "Two placebo injections preceded open-label vaccination in all seven crossover recipients. One MI occurred between active doses one and two. The other six followed the second active dose. Counting all injections would mislabel these as third or fourth vaccine doses.",
    "All eleven MIs were serious, linked to hospital stays and recorded as recovered or resolved. One admission began before the recorded onset, nine on the same day and one later. Six involved intensive care. No death was attributed to these events.",
    "Nine people had a documented history of elevated blood lipids, seven had hypertension and four had prior MI. These histories provide clinical context. They cannot establish an individual trigger or rule out a contribution from vaccination.",
    "The procedure file matches the narrative entries for coronary procedures or angiography, ECG and cardiac ultrasound. A broader search including heart catheterization identifies five people compared with four under the narrower definition. These records come from the same trial.",
    "Investigators also classified all eleven events as unrelated to non-study treatment. Three people had another serious adverse event start in the preceding 27 days. The sequence alone cannot establish what caused the MI.",
    "The events are selected for timing and exposure. Their distribution cannot estimate excess risk without comparable denominators, observation time and controls.",
]


def response_checks(root, reply):
    """Independently verify the 28-day scope using sponsor ADAE window flags."""
    from scripts.mi_narratives import TERMS
    from scripts.moderna_day0 import pair

    p = participants(root)
    fields = ["AESEQ", "AESTDTC", "AEDECOD", "AESER", "AEREL"]
    ae = load(root, "ae", fields)
    ad = load(root, "adae", [*fields, "D28FL", "TRTEMFL", "APERIOD"], inputs=FILES)

    def blinded(frame):
        subset = frame[frame[ID].isin(p.index) & frame.AEDECOD.isin(TERMS)].copy()
        start = iso(subset.AESTDTC)
        require(start.notna().all(), "Partial reply onset")
        return subset[start.between(subset[ID].map(p.TR01SDT), subset[ID].map(p.stop))]

    ae = blinded(ae)
    ad = blinded(ad)
    joined = ae.merge(ad, on=[ID, *fields], validate="1:1")
    require(
        len(joined) == len(ae) == len(ad)
        and joined.TRTEMFL.eq("Y").all()
        and joined.APERIOD.eq(1).all(),
        "Blinded reply scope",
    )
    joined["arm"] = joined[ID].map(p.TRT01P)
    start = iso(joined.AESTDTC)
    after2 = (start - joined[ID].map(p.DOSE2DT)).dt.days
    joined["day"] = after2.where(
        after2.ge(0), (start - joined[ID].map(p.TR01SDT)).dt.days
    )
    joined["dose"] = after2.ge(0).astype(int) + 1
    window = joined.day.between(0, 27)
    require(
        window.equals(joined.D28FL.eq("Y").fillna(False).astype(bool)),
        "Sponsor window differs",
    )
    eligible = joined[window]
    require(
        not (
            eligible.AEDECOD.eq("Myocardial infarction") & eligible.AEREL.eq("RELATED")
        ).any(),
        "Review attribution",
    )
    result = {
        "order": ["mRNA-1273", "Placebo"],
        "blinded_rows": len(joined),
        "d28fl": pair(eligible.arm),
        "unique_people": pair(eligible.drop_duplicates(ID).arm),
    }
    for number, field in [(1, "in_reply"), (2, "after_second")]:
        rows = eligible[eligible.dose.eq(number)]
        require(pair(rows.arm) == reply[field], "Dose in reply comparison")
        result[f"dose{number}"] = {
            "events": pair(rows.arm),
            "people": pair(rows.drop_duplicates(ID).arm),
            "day0": pair(rows.arm, rows.day.eq(0)),
            "day28_excluded": pair(
                joined.arm, joined.dose.eq(number) & joined.day.eq(28)
            ),
            "serious": pair(rows.arm, rows.AESER.eq("Y")),
            "related": pair(rows.arm, rows.AEREL.eq("RELATED")),
            "related_mi": pair(
                rows.arm,
                rows.AEREL.eq("RELATED") & rows.AEDECOD.eq("Myocardial infarction"),
            ),
        }
    require(
        result["dose2"]["related"] == [4, 0] and result["dose2"]["people"] == [13, 13],
        "Reply details",
    )
    return result


def build(root):
    from scripts import mi_narratives as evidence

    p, cases, doses, histories, outcomes, checks = core(root)
    narr = evidence.narrative_evidence(root, cases)
    require(set(narr) == set(cases.id), "Missing narrative")
    checks.update(procedures(root, cases, narr, evidence.PROCEDURES))
    rows = []
    for event in cases.itertuples():
        key = event.id
        report = narr[key]
        require(report["assessment"] == event.AEREL, "Narrative attribution")
        rows.append(
            {
                "cohort": event.cohort,
                "product": "Moderna",
                **doses[key],
                **histories[key],
                **outcomes[key],
                "age": int(p.at[key, "AGE"]),
                "sex": p.at[key, "SEX"],
                "term": event.term,
                "serious": bool(event.serious),
                "fatal": bool(event.fatal),
                "related": event.AEREL,
                "outcome": event.AEOUT,
                "reason": report["reason"],
                "notes": report["notes"],
                **{
                    field: report[field]
                    for field in (
                        "sender_unrelated",
                        "sender_context",
                        "cioms_troponin",
                        "ecrf_troponin",
                    )
                    if isinstance(report.get(field), bool)
                },
            }
        )
    text = json.dumps(rows, allow_nan=False)
    require(
        not any(key in text for key in cases.id)
        and not re.search(r"\b\d{4}-\d{2}-\d{2}\b", text),
        "Sensitive fields",
    )
    groups = {}
    for cohort in ["dose2", "crossover"]:
        subset = {key: narr[key] for key in cases.loc[cases.cohort.eq(cohort), "id"]}
        groups[cohort] = {
            **margins([row for row in rows if row["cohort"] == cohort]),
            "narratives": evidence.narrative_counts(subset),
        }
    combined = margins(rows)
    require(
        combined["n"]
        == combined["serious"]
        == combined["hospitalized"]
        == combined["recovered"]
        == 11
        and combined["admitted_before_mi"] == 1
        and combined["admitted_same_day"] == 9
        and combined["prior_27d_serious"] == 3
        and combined["icu"] == 6
        and combined["fatal"] == 0,
        "Outcome counts",
    )
    require(
        combined["conditions"]["Prior MI"] == 4
        and combined["conditions"]["High blood lipids"] == 9
        and combined["conditions"]["Hypertension"] == 7,
        "History counts",
    )
    require(
        groups["crossover"]["dose"] == {"1": 1, "2": 6}
        and groups["crossover"]["later_active_doses"] == 1,
        "Crossover status",
    )
    result = {
        "trial": "Moderna mRNA-1273-P301 (COVE)",
        "groups": groups,
        "all": combined,
        "checks": checks,
        "narratives": evidence.narrative_counts(narr),
        "response45": evidence.response_audit(root),
        "methods": [*METHODS, *evidence.METHODS],
        "findings": [*FINDINGS, *evidence.FINDINGS],
        "sources": [
            {
                "title": "COVE trial registry",
                "url": "https://clinicaltrials.gov/study/NCT04470427",
            },
            {
                "title": "CDC · Heart disease risk factors",
                "url": "https://www.cdc.gov/heart-disease/risk-factors/",
            },
            *[
                {"title": f"P301 · {key.upper()}", "url": RELEASE + file_id}
                for key, (_, file_id, _) in FILES.items()
            ],
            *evidence.SOURCES,
        ],
        "sha256": {key: digest for key, (_, _, digest) in FILES.items()},
    }
    add_response_checks(root, result)
    return result, rows


def add_response_checks(root, result):
    result["response45_checks"] = response_checks(root, result["response45"])
    result["methods"].append(
        "For the three requested terms, compare blinded AE and ADAE fields and independently check the sponsor’s D28FL flag against days 0–27 from the latest dose. Count people once per window and once overall. Repeated events remain in record counts."
    )
    result["findings"].append(
        "All 48 records match the sponsor’s 28-day flag, including the 29 after dose two in 13 people per arm. Four second-dose records were assessed as related, all chest pain or discomfort in vaccine recipients. Neither of the two second-dose MI records under the requested term was marked related."
    )


def write_private(path, rows):
    parent = path.parent.resolve(strict=True)
    require(
        not parent.is_relative_to(Path(__file__).resolve().parents[2]),
        "Use a location outside this repository",
    )
    require(
        parent.stat().st_uid == os.getuid() and not parent.stat().st_mode & 0o077,
        "Use a private directory",
    )
    content = json.dumps(rows, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    fd = os.open(parent / path.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        file.write(content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--private-output", type=Path)
    opts = parser.parse_args()
    public, private = build(opts.root)
    if opts.private_output is not None:
        write_private(opts.private_output, private)
    print(json.dumps(public, indent=2, ensure_ascii=False))
