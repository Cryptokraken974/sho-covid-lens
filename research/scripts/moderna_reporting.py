"""Link significant Part A deviation categories to dated outcomes, in aggregate."""

import argparse
import json
from pathlib import Path

from scripts.moderna_day0 import iso, load, pair, require, subjects


def build(root):
    d = subjects(root)
    p = d[d.RANDFL.eq("Y") & d.DOSE1FL.eq("Y")]
    arm = p.TRT01P
    dv = load(root, "addv", ["APERIOD", "DVSIG", "DVTERM", "DVSCAT", "DVSTDTC"])
    v = dv[
        dv.USUBJID.isin(p.index) & dv.APERIOD.eq(1) & dv.DVSIG.eq("SIGNIFICANT")
    ].copy()
    v["day"] = iso(v.DVSTDTC)
    s = v[v.DVTERM.str.startswith("I12.01")]
    require(
        s.DVTERM.str.contains(
            "not reported within 24 hours of site awareness", regex=False
        ).all()
        and len(s) == 264,
        "Check code definition",
    )
    ae = load(root, "ae", ["AEDECOD", "AESTDTC"])
    ae = ae[ae.USUBJID.isin(p.index) & ae.AEDECOD.eq("COVID-19")].copy()
    ae["onset"] = iso(ae.AESTDTC)
    ae = ae[ae.onset.between(ae.USUBJID.map(p.TR01SDT), ae.USUBJID.map(p.stop))]

    def count(frame):
        return pair(arm, p.index.isin(frame.USUBJID))

    def records(frame):
        return pair(frame.USUBJID.map(arm))

    def latency(s):
        z = s.merge(ae[["USUBJID", "onset"]], on="USUBJID")
        days = (z.day - z.onset).dt.days
        return {
            "rows": records(s),
            "people": count(s),
            "with_covid_ae": count(z),
            "onset_to_deviation_days": {
                str(n): count(z[days.between(0, n)]) for n in [0, 7, 14, 28]
            },
            "after_blind": records(s[s.day.gt(s.USUBJID.map(p.stop))]),
        }

    m = v[v.DVSCAT.eq("Missing Endpoint Assessments")].copy()
    m["code"] = m.DVTERM.str[:6]
    first = m.groupby("USUBJID").day.min().reindex(p.index)
    died = p.DTHDT.between(p.TR01SDT, p.stop)
    flag = p.index.isin(m.USUBJID)
    return {
        "order": ["mRNA-1273", "Placebo"],
        "source": "P301 S3 ADDV, ADSL and AE. See moderna_day0.json for file digests and URLs.",
        "reporting_rule": "Significant Part A I12.01 deviations refer to reporting a serious event or event of special interest beyond 24 hours after site awareness. The recorded deviation date is not a verified awareness or reporting timestamp.",
        "late": latency(s),
        "also_within_blind_dates": latency(
            s[s.day.between(s.USUBJID.map(p.TR01SDT), s.USUBJID.map(p.stop))]
        ),
        "comparison": "Check whether the same participant had a dated COVID-19 term in AE during the blinded window. Intervals use days from any such onset to deviation date. There is no verified event-level link. The deviation could relate to a different event.",
        "covid_ae_people": count(ae),
        "missing": {
            "people": pair(arm, flag),
            "codes": {k: count(q) for k, q in m.groupby("code")},
            "deaths_with_flag": pair(arm, flag & died),
            "deaths_without_flag": pair(arm, ~flag & died),
            "deaths_with_earlier_flag_date": pair(arm, died & first.lt(p.DTHDT)),
            "deaths_with_earlier_flag_by_28_days": pair(
                arm, died & ((p.DTHDT - first).dt.days >= 28)
            ),
            "deaths_with_any_diary_code": pair(
                arm,
                died
                & p.index.isin(m[m.code.isin(["P07.03", "P07.04", "P07.10"])].USUBJID),
            ),
            "rule": "Exploratory subset selected after assignment. Missing endpoint assessments can include diary entries, swabs and blood tests. Follow-up or illness can affect flagging. This comparison does not estimate a treatment effect.",
        },
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    print(json.dumps(build(cli.parse_args().folder), indent=2, allow_nan=False))
