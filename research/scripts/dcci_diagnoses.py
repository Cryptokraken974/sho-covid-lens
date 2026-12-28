"""Aggregate four years of data for insured residents aged 90+.
No person-level links, ZIP or individual medical records are emitted.
"""

import json
import sys

import duckdb
from dcci_insured import PRIVATE, ROOT, extract


def audit():
    with duckdb.connect() as db:
        db.execute(
            "set threads=3;set temp_directory='';set memory_limit='850MB';set enable_progress_bar=false"
        )
        # No field in a DCCI_xxx column should be positive in an annual score zero.
        # Directly enumerate the available columns rather than assuming coverage.
        db.execute("""create temp table pop as select *
            from read_csv('/dev/stdin',header=true,all_varchar=true,strict_mode=true,delim=',')
            where rok::int between 2020 and 2023 and vek_kod='66090999'""")
        cols = [
            name[0]
            for name in db.sql("describe pop").fetchall()
            if name[0].startswith("DCCI_")
        ]
        assert len(cols) == 16
        byflag = db.sql(
            "select "
            + ",".join(
                f"countif({x} is null),coalesce(countif({x}::int>0),0)" for x in cols
            )
            + " from pop where DCCI='0'"
        ).fetchall()[0]
        # How do the same fields behave for people with a positive DCCI?
        one = " or ".join(f"coalesce({x}::int,0)>0" for x in cols)
        empty = " and ".join(f"{x} is null" for x in cols)
        control = db.sql(f"""select DCCI='0',count(*),countif({empty}),countif({one})
            from pop group by 1 order by 1 desc""").fetchall()
        cases = db.sql("""select rok::int,count(*),countif(DCCI='0'),countif(umrti_bin='1' and DCCI='0'),
            countif(umrti_bin='1' and DCCI='0' and DGP is null),
            countif(umrti_bin='1' and DCCI='0' and DGP in ('F01','F03','G30')),
            countif(umrti_bin='1' and DCCI='0' and DGP in ('E10','E11','E12','E13','E14')),
            countif(umrti_bin='1' and DCCI='0' and DGP='N18'),
            countif(umrti_bin='1' and DCCI='0' and DGP='I50'),
            countif(umrti_bin='1' and DCCI='0' and DGP between 'C00' and 'C97')
            from pop group by 1 order by 1""").fetchall()
        return {
            "columns": [
                "year",
                "insured",
                "scoreZero",
                "deathsZero",
                "noCode",
                "dementiaOrAlzheimer",
                "diabetes",
                "chronicKidney",
                "heartFailure",
                "cancer",
            ],
            "rows": cases,
            "control": control,
            "controlColumns": ["scoreZero", "annualRecords", "allBlank", "anyPositive"],
            "flags": [[f, *byflag[2 * i : 2 * i + 2]] for i, f in enumerate(cols)],
            "flagColumns": ["field", "missingAtZero", "positiveAtZero"],
            "codes": ["F01/F03/G30", "E10–E14", "N18", "I50", "C00–C97"],
            "url": "https://www.nzip.cz/data/nrhzs/metodicke-popisy/Otevrena-data-NR-04-76-polymorbidita-obyvatel-okres-bydliste-pricina-umrti-2025-01.pdf#page=5",
        }


if __name__ == "__main__":
    if "--aggregate" in sys.argv:
        print(json.dumps(audit()))
    else:
        source = PRIVATE / "cz-insured.7z"
        result = extract(source, __file__)
        print(result)
        (ROOT / "data/dcci/diagnoses.json").write_text(
            json.dumps(result, ensure_ascii=False) + "\n"
        )
