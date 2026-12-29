"""Recalculate aggregate death counts and person-days in two FDA disclosures.

Run in this repository with the private files described in data/dossiers/micro.json:
uv run --python 3.12 --with pyreadstat==1.3.9 --with pandas==3.1.2 --with jmp-convert==0.1.0 python scripts/dayzero_trials.py

No participant records are written. No data are downloaded by this script.
"""

import hashlib
import itertools
import json
from pathlib import Path

import jmp_convert
import numpy as np
import pandas as pd
import pyreadstat

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/dayzero/trials.json"
PRIVATE = Path.home() / ".covid-lens-inputs"
META = ROOT / "data/dossiers"
DOSSIERS = ROOT / "data/raw/dossiers"
SOURCES = []
DAYS = [
    ("Blinded", 0, None),
    ("0–13", 0, 13),
    ("0–6", 0, 6),
    ("7–13", 7, 13),
    ("0", 0, 0),
    ("1–6", 1, 6),
    ("14–27", 14, 27),
    ("0–27", 0, 27),
    ("28+", 28, None),
]
HEALTH = "None recorded"


def require(cond, message):
    if not cond:
        raise ValueError(message)


def read_source(module, key):
    (record,) = [
        x
        for x in json.loads((META / (module + ".json")).read_text())["sources"]
        if x["id"] == key
    ]
    path = (PRIVATE if module == "micro" else DOSSIERS) / record["file"]
    if module == "micro":
        require(
            not path.is_symlink()
            and not PRIVATE.is_symlink()
            and not ((PRIVATE.stat().st_mode | path.stat().st_mode) & 0o077),
            "Keep trial disclosures private",
        )
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if module == "micro":
        require(
            digest == record["sha256"] and path.stat().st_size == record["bytes"],
            "Disclosure changed",
        )
    SOURCES.append(
        dict(record, id="trial-" + key, sha256=digest, bytes=path.stat().st_size)
    )
    if path.suffix == ".pdf":
        return
    if path.suffix == ".jmp":
        frame = jmp_convert.read_jmp(path).to_pandas()
    else:
        frame, _ = pyreadstat.read_xport(
            str(path),
            disable_datetime_conversion=True,
            encoding="LATIN1",
            output_format="pandas",
        )
    require(
        frame.USUBJID.is_unique and frame.USUBJID.notna().all(),
        "Missing or duplicate trial IDs",
    )
    return frame.set_index("USUBJID").sort_index()


def ref(id, at):
    return {"id": "trial-" + id, "at": at}


def aggregate(p, mode="Main"):
    # Inclusive calendar-day intervals. No 7-day grace period. End is already
    # truncated at death, administrative cutoff and the trial's own blinded exit.
    require(
        (p.end >= p.start).all()
        and (p.death.dropna() >= p.start[p.death.notna()]).all(),
        "Invalid observation interval",
    )
    require(
        (p.death.isna() | p.end.le(p.death)).all(), "Survival time extends beyond death"
    )
    require(
        p.vac.notna().all()
        and p.sex.isin(["M", "F"]).all()
        and p.age.between(12, 110).all(),
        "Invalid demographic variable",
    )
    age = pd.cut(
        p.age,
        [11, 17, 39, 59, 74, 110],
        labels=["12–17", "18–39", "40–59", "60–74", "75+"],
    )
    sex = p.sex.map({"M": "Male", "F": "Female"})
    strata = []
    for vector in [age, sex, p.prior]:
        strata.append(
            [("All", np.ones(len(p), bool))]
            + [
                (str(k), vector.eq(k).to_numpy(dtype=bool))
                for k in sorted(vector.unique())
            ]
        )
    rows = []
    end = (p.end - p.start).dt.days.to_numpy()
    died = p.death.eq(p.end).to_numpy(dtype=bool)
    v = p.vac.to_numpy(dtype=bool)
    windows = []
    for label, lo, hi in DAYS:
        hi = end.max() if hi is None else hi
        days = np.clip(end - lo + 1, 0, hi - lo + 1)
        windows.append((label, days, died & (end >= lo) & (end <= hi)))
    # For calendar-period rows each arm starts its own risk time at the
    # later of the date of injection and 1 January. Participants may span years.
    for y in [2020, 2021]:
        a = p.start.clip(lower=pd.Timestamp(y, 1, 1))
        b = p.end.clip(upper=pd.Timestamp(y, 12, 31))
        windows.append(
            (
                str(y),
                (b - a).dt.days.clip(lower=-1).to_numpy() + 1,
                died & p.death.dt.year.eq(y).to_numpy(dtype=bool),
            )
        )
    health = [("All", np.ones(len(p), bool)), (HEALTH, p.low.to_numpy(dtype=bool))]
    for (group, h), (a, am), (s, sm), (prior, pm) in itertools.product(health, *strata):
        if mode != "Main" and (a != "All" or s != "All" or prior != "All"):
            continue
        subset = h & am & sm & pm
        arms = [np.flatnonzero(subset & v), np.flatnonzero(subset & ~v)]
        # Do not publish small risk sets. Broad margins are calculated from
        # all records separately, so a hidden subgroup never drops from its parent.
        if min(map(len, arms)) < 100:
            continue
        for label, days, events in windows:
            r = {
                "age": a,
                "sex": s,
                "prior": prior,
                "health": group,
                "window": label,
                "group": mode,
            }
            for prefix, index in zip(("v", "c"), arms):
                r[prefix + "N"] = int(np.count_nonzero(days[index]))
                r[prefix + "Days"] = int(days[index].sum())
                r[prefix + "Deaths"] = int(events[index].sum())
            if min(r["vN"], r["cN"]) >= 100:
                rows.append(r)
    return rows


def pfizer(observe=None):
    d = read_source("micro", "pfizer-s6")
    early = read_source("micro", "pfizer-s1")
    cols = [
        "PHASE",
        "RAND1FL",
        "RANDFL",
        "VAX101",
        "VAX101DT",
        "VAX102",
        "VAX102DT",
        "VAX10U",
        "VAX10UDT",
        "DTHDT",
        "BDCSRDT",
        "COMBODFL",
        "COVBLST",
        "BMICAT",
        "HIVFL",
        "TRT01P",
        "VAX201DT",
        "TR01SDT",
        "AGEGR1",
        "SAF1FL",
        "AGETR01",
        "SEX",
        "OBESEFL",
        "UNBLNDDT",
    ]
    require(
        early[cols].equals(d[cols]),
        "S1 and S6 source data differ after aligning participant IDs",
    )
    del early
    read_source("pfizer", "pfizer-youth")
    p = d[d.PHASE.ne("Phase 1") & d.RAND1FL.eq("Y") & d.VAX101.ne("")].copy()
    require(
        len(p) == 46317 and p.RANDNO.is_unique and p.RANDFL.eq("Y").all(),
        "Reconcile randomization",
    )
    require(
        p.VAX101DT.eq(p.TR01SDT).all()
        and not p.UNBLNDDT.le(p.BDCSRDT).any()
        and not p.VAX201DT.le(p.BDCSRDT).any(),
        "Check initial dose or crossover",
    )
    require(p.DTHFL.eq("Y").equals(p.DTHDT.notna()), "Inconsistent death flags")

    def sas(k):
        return pd.to_datetime(k, origin="1960-01-01", unit="D")

    p = p.assign(
        start=sas(p.VAX101DT),
        end=sas(p.BDCSRDT),
        death=sas(p.DTHDT),
        vac=p.TRT01P.str.startswith("BNT162b2"),
        age=p.AGETR01,
        sex=p.SEX,
        prior=p.COVBLST.map(
            {"NEG": "Baseline negative", "POS": "Baseline positive", "": "Unknown"}
        ),
    )
    noflag = p.COMBODFL.eq("N")
    notobese = (
        p.age.ge(16) & p.BMICAT.isin(["Underweight", "Normal weight", "Overweight"])
    ) | (p.age.lt(16) & p.OBESEFL.eq("N"))
    p = p.assign(low=noflag & notobese)
    actual = p.VAX101.str.startswith("BNT162b2")
    require(
        actual.ne(p.vac).sum() == 6 and p.prior.notna().all(),
        "Review treatment or baseline",
    )
    rows = aggregate(p)
    if observe is not None:
        observe("Pfizer", p)
    rows += aggregate(p.assign(vac=actual), "As received")
    rows += aggregate(p.assign(low=noflag), "Trial flags only")
    rows += aggregate(p[p.SAF1FL == "Y"], "SAF1FL")
    return {
        "id": "trial-pfizer",
        "product": "Pfizer",
        "trial": "C4591001 · Phase 2/3",
        "period": "27 Jul 2020 – 13 Mar 2021",
        "summary": "46,317 participants aged 12–91 with an identified first injection. The S1 and S6 trial files agree after alignment by participant ID. They represent one cohort.",
        "method": "Main uses random assignment among recipients. We count from VAX101DT through the blinded censor date BDCSRDT inclusive, including death on that date. Age is AGETR01. As received uses VAX101, which differs from assignment for six people. SAF1FL reproduces the separate safety population.",
        "limitations": "Of 46,441 randomized records, RAND1FL removes 12 multiple enrollments. A further 112 lack an identified first injection, including three with a date but no product. The main cohort retains 10 dosed records outside the safety set. SAF1FL also excludes a separate group of 200 HIV-positive participants with one death in each arm, explaining 15 versus 14 instead of 16 versus 15. The blinded comparison ends before crossover and cannot assess later mortality.",
        "healthDefinition": "COMBODFL=N and documented non-obese status. We use BMICAT below obesity at age 16+ and OBESEFL=N below 16. The FDA screen covers Charlson conditions and obesity. Trial flags only uses COMBODFL=N alone and includes obesity. Conditions outside the screen remain possible.",
        "priorDefinition": "COVBLST, the baseline SARS-CoV-2 result. Negative status cannot exclude prior infection. Unknown results remain separate.",
        "refs": [
            ref(
                "pfizer-s6", "ADSL · first dose, assigned arm, blinded censor and death"
            ),
            ref("pfizer-s1", "ADSL · aligned release check"),
            ref("pfizer-youth", "FDA · pp. 17–19, comorbidity and obesity criteria"),
        ],
        "rows": rows,
    }


def moderna(observe=None):
    m = read_source("micro", "moderna-adsl")
    d = read_source("micro", "moderna-dm")
    read_source("moderna", "moderna-sap")
    read_source("moderna", "moderna-final")
    require(
        len(m) == 30423 and len(d) == 32102 and m.index.isin(d.index).all(),
        "Incomplete matching",
    )
    for k in [
        "DTHDT",
        "TR01SDT",
        "TR02SDT",
        "AP01EDT",
        "UBLDDT",
        "CUTOFFDT",
        "EUAVACDT",
        "EOSDT",
    ]:
        m[k] = pd.to_datetime(m[k], errors="raise")
    dm = d.loc[m.index]
    for x, y in [("TR01SDT", "RFXSTDTC"), ("DTHDT", "DTHDTC")]:
        a = m[x]
        b = pd.to_datetime(dm[y].str[:10], errors="coerce")
        require(
            (a.eq(b) | (a.isna() & b.isna())).all(),
            "Date disagreement between source files",
        )
    for k in ["SEX", "ARM", "ACTARM"]:
        require(
            m[k].fillna("").eq(dm[k].fillna("")).all(),
            "Disposition or sex disagreement between files",
        )
    require(
        m.AGE.fillna(-1).eq(dm.AGE.fillna(-1)).all()
        and m.DTHDT.notna().equals(dm.DTHFL.eq("Y"))
        and m.DTHDT.notna().sum() == 44,
        "Check death or age data",
    )
    p = m[m.RANDFL.eq("Y") & m.DOSE1FL.eq("Y")].copy()
    require(
        len(p) == 30346 and p.SAFFL.eq("Y").all() and p.TR01SDT.notna().all(),
        "Incorrect Moderna population",
    )
    flag = p.RISKGR1.eq("Not At Risk")
    require(
        flag.equals(~p[["RSKF" + str(i) for i in range(1, 7)]].notna().any(axis=1)),
        "Risk flags disagree",
    )
    bmi = pd.to_numeric(p.BMIBL, errors="coerce")
    require(
        bmi.isna().sum() == 183 and p.AP01EDT.isna().sum() == 320,
        "Review missing fields",
    )
    end = p.AP01EDT.fillna(p.CUTOFFDT).clip(upper=p.CUTOFFDT)
    require(
        not (end.ge(p.UBLDDT) | end.ge(p.TR02SDT) | end.gt(p.EOSDT)).any(),
        "Exit or crossover within analysis period",
    )
    p = p.assign(
        start=p.TR01SDT,
        end=end,
        death=p.DTHDT,
        vac=p.TRT01P.eq("mRNA-1273"),
        age=p.AGE,
        sex=p.SEX,
        prior=p.SCOV2BL.map(
            {"Negative": "Baseline negative", "Positive": "Baseline positive"}
        ).fillna("Unknown"),
        low=flag & bmi.lt(30),
    )
    actual = p.TRT01A.eq("mRNA-1273")
    require(actual.ne(p.vac).sum() == 10, "Check actual treatment assignment")
    rows = aggregate(p)
    if observe is not None:
        observe("Moderna", p)
    rows += aggregate(p.assign(vac=actual), "As received")
    rows += aggregate(p.assign(low=flag), "Trial flags only")
    # Outside vaccinations should not contribute placebo person-time after the shot.
    # One external date predates trial treatment. It remains in the main analysis.
    external = p[p.EUAVACDT.isna() | p.EUAVACDT.gt(p.start)].copy()
    earlier = (external.EUAVACDT - pd.Timedelta(days=1)).fillna(external.end)
    external["end"] = external.end.clip(upper=earlier)
    require(
        len(p) - len(external) == 1
        and (earlier < end.loc[external.index]).sum() == 571,
        "Review outside exposure censoring",
    )
    rows += aggregate(external, "Censor outside doses")
    # One placebo recipient died after their recorded study exit. Investigate
    # the count at the administrative cut using disclosure as the only censor.
    pre = p.death.le(p.CUTOFFDT) & (p.UBLDDT.isna() | p.death.lt(p.UBLDDT))
    extra = pre & p.death.gt(p.end)
    require(
        pre.sum() == 32
        and extra.sum() == 1
        and p.loc[extra, "death"].gt(p.loc[extra, "EOSDT"]).all()
        and not p.loc[extra, "vac"].any(),
        "Review death after exit",
    )
    return {
        "id": "trial-moderna",
        "product": "Moderna",
        "trial": "COVE · P301",
        "period": "27 Jul 2020 – 26 Mar 2021",
        "summary": "30,346 participants aged 18–95 with a first injection and eligible random assignment. We decoded the ADSL table and verified death dates and first exposure against the independent DM file from the same trial.",
        "method": "Main uses random assignment from TR01SDT through AP01EDT, capped at 26 March 2021. The 320 open periods without an end date run through cutoff. All end dates precede recorded unblinding and trial crossover. As received uses TRT01A, any Part A vaccine exposure, which differs from assignment for ten participants. It can reflect a later injection.",
        "limitations": "Of 30,423 records, 72 had no first dose and five dosed participants lacked the eligible randomization flag. Main retains 572 external vaccine dates on or before exit. Censor outside doses stops before 571 such dates and omits one inconsistent pre-entry date. Ignoring study exit and counting through unblinding or cutoff adds one placebo death after recorded exit, yielding 16 vs 16. The published safety appendix also includes an event that began blinded but ended in death later. Date of death determines the endpoint here.",
        "healthDefinition": "RISKGR1=Not At Risk plus known BMI below 30. The trial flags chronic lung disease, significant heart disease, severe obesity, diabetes, liver disease and HIV. Trial flags only drops the added BMI filter. There are 183 missing or redacted BMI values. Other conditions may be present.",
        "priorDefinition": "SCOV2BL, baseline SARS-CoV-2 status. Negative tests cannot exclude past infection. Missing status remains separate.",
        "refs": [
            ref(
                "moderna-adsl",
                "ADSL · risk flags, exposure, blinded follow-up and DTHDT",
            ),
            ref("moderna-dm", "DM · exposure and death date check"),
            ref("moderna-sap", "SAP · pp. 28–29 and 78, Part A and mortality"),
            ref(
                "moderna-final",
                "Supplement · PDF p. 54, Table S19 and fatal event footnote",
            ),
        ],
        "rows": rows,
    }


def validate(cohort, expected):
    rows = cohort["rows"]
    for health, goal in zip(["All", HEALTH], expected):
        r = {
            x["window"]: x
            for x in rows
            if x["health"] == health
            and x["group"] == "Main"
            and x["age"] == x["sex"] == x["prior"] == "All"
        }
        require(
            [r["Blinded"][k] for k in ["vN", "vDeaths", "cN", "cDeaths"]] == goal,
            "Check mortality totals",
        )
        for arm in ["v", "c"]:
            for metric in ["Deaths", "Days"]:
                k = arm + metric
                for target, parts in [
                    ("Blinded", ["2020", "2021"]),
                    ("Blinded", ["0–27", "28+"]),
                    ("0–27", ["0–13", "14–27"]),
                    ("0–13", ["0", "1–6", "7–13"]),
                ]:
                    require(
                        sum(r[i][k] for i in parts) == r[target][k],
                        "Totals do not match",
                    )
    for r in rows:
        for arm in ["v", "c"]:
            require(
                0 <= r[arm + "Deaths"] <= r[arm + "N"] <= r[arm + "Days"]
                and r[arm + "N"] >= 100,
                "Invalid cell",
            )
    print(cohort["product"], len(rows))


if __name__ == "__main__":
    cohorts = [pfizer(), moderna()]
    validate(cohorts[0], [[23159, 16, 23158, 15], [12783, 4, 12840, 4]])
    validate(cohorts[1], [[15180, 16, 15166, 15], [8036, 7, 8019, 8]])
    OUT.parent.mkdir(exist_ok=True, parents=True)
    OUT.write_text(
        json.dumps(
            {"sources": SOURCES, "cohorts": cohorts}, indent=2, ensure_ascii=False
        )
        + "\n"
    )
