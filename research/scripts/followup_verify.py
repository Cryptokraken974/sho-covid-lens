"""Independent SQL check of the DCCI 0 baseline, age 87–101 in 2021.

Use DuckDB 2.0.1 and Python 3.12. Aggregate JSON goes to stdout. The weekly
COVID record is the unit of analysis. No cross-record identity is inferred.
"""

import hashlib
import json
import math
from pathlib import Path

import duckdb

INPUT = Path.home() / ".covid-lens-inputs/cz-20241011.csv.gz"
DIGEST = "a4e94aa6e589e576e6d9e0b928a89bf0e6b2d32cd0f146332f9da782afd39ac0"

COHORT = """
create temporary table eligible as
with possible as (
  select
    RokNarozeni as birth_band, Pohlavi as sex,
    monday(DatumPozitivity) as positive,
    monday(DatumVysledku) as result_date,
    monday(Vylecen) as recovery,
    monday(Umrti) as surveillance,
    monday(DatumUmrtiLPZ) as lpz,
    monday(Long_COVID) as long_claim,
    monday(Datum_Prvni_davka) as first_dose,
    OckovaciLatkaKod_Prvni_davka in ('CO01','CO02','CO03') as in_scope,
    least(monday(Datum_Druha_davka), monday(Datum_Treti_davka),
          monday(Datum_Ctvrta_davka), monday(Datum_Pata_davka),
          monday(Datum_Sesta_davka), monday(Datum_Sedma_davka)) as next_dose,
    greatest(first_dose, monday(Datum_Druha_davka), monday(Datum_Treti_davka),
             monday(Datum_Ctvrta_davka), monday(Datum_Pata_davka),
             monday(Datum_Sesta_davka), monday(Datum_Sedma_davka)) as last_dose,
    greatest(monday(min_Hospitalizace), monday(max_Hospitalizace),
             monday(min_STAN), monday(max_STAN), monday(min_JIP), monday(max_JIP),
             monday(min_Kyslik), monday(max_Kyslik), monday(min_HFNO), monday(max_HFNO),
             monday(min_UPV_ECMO), monday(max_UPV_ECMO)) as last_hospital,
    greatest(positive + 28,
             date_trunc('week',make_date(isoyear(positive)+1,1,7))::date) as entry,
    floor(date_diff('week',date '2020-12-21',positive)/13) as infection_block
  from read_csv(?, header=true, all_varchar=true)
  where Infekce = '1' and Pohlavi in ('1','2') and DCCI = '0'
    and DatumPozitivity is not null and TypTestu is not null
    and left(RokNarozeni,4) in ('1920','1925','1930')
)
select *, greatest(last_hospital,long_claim) as last_clinical
from possible
where entry < date '2024-01-01'
  and (lpz is null or lpz >= entry) and (surveillance is null or surveillance >= entry)
  and (first_dose is null or first_dose >= entry)
  and (next_dose is null or next_dose >= first_dose)
"""

# Monday dates give explicit one-row-per-week at-risk intervals. Other products
# end unvaccinated follow-up at the first injection and add no vaccinated time.
WEEKS = """
create temporary table weeks as
with weekly as (
  select birth_band, sex, infection_block, t.w::date as wk,
         year(wk) as yr, coalesce(first_dose <= wk, false) as exposed,
         coalesce(lpz = wk, false) as event,
         lpz, last_dose, last_clinical, recovery, result_date, positive
  from eligible, lateral generate_series(entry,
        least(lpz,date '2023-12-31'), interval 7 day) as t(w)
  where first_dose is null or first_dose > t.w or in_scope
)
select *, count(distinct exposed) over (
  partition by birth_band,sex,infection_block,wk
) = 2 as matched
from weekly
"""

STRATA = """
create temporary table strata as
select yr,wk,birth_band,sex,infection_block,
       count(*) filter (exposed) as v,
       count(*) filter (exposed and event) as a,
       count(*) filter (not exposed) as u,
       count(*) filter (not exposed and event) as b
from weeks group by all
"""

# The aggregate check also distinguishes unshared person-time from matching.
TOTALS = """
with intervals as (
 select * from (values ('2021–23',2021,2023), ('2022–23',2022,2023),
 ('2021',2021,2021),('2022',2022,2022),('2023',2023,2023)) as t(period,y0,y1)
)
select period, min(wk)::varchar as firstMonday, max(wk)::varchar as lastMonday,
  sum(a) as allVDeaths, sum(v) as allVTime, sum(b) as allUDeaths, sum(u) as allUTime,
  sum(a) filter(u>0) as vDeaths, sum(v) filter(u>0) as vTime,
  sum(b) filter(v>0) as uDeaths, sum(u) filter(v>0) as uTime,
  count(*) filter(v>0 and u>0) as strata,
  sum(a*u/(u+v)) as R, sum(b*v/(u+v)) as S,
  sum(v*u/(v+u)) as overlapWeight,
  sum((a+b)*v*u/((v+u)^2)) as varianceTerm
from strata join intervals on yr between y0 and y1
group by period order by period
"""

# Check for reported events strictly later than the LPZ week anywhere in the
# release, including late data outside the survival analysis. Same-week
# events have no identifiable day order. Result/recovery can be administrative.
CHRONOLOGY = """
select count(*) as eligible,
       count(lpz) as anyLPZ,
       count(*) filter (lpz < date '2024-01-01') as through2023LPZ,
       count(*) filter (last_dose > lpz) as laterDose,
       count(*) filter (last_hospital > lpz) as laterHospital,
       count(*) filter (long_claim > lpz) as laterLongClaim,
       count(*) filter (recovery > lpz) as laterRecovery,
       count(*) filter (result_date > lpz) as laterResult,
       count(*) filter (positive > lpz) as laterPositive,
       count(*) filter (last_dose = lpz) as sameWeekLastDose,
       count(*) filter (surveillance is not null) as surveillanceReported
from eligible
"""

# For the last Monday of each year, separate deaths in that week from
# records assumed to be alive at year-end. A later LPZ date or contact can
# support survival, but these markers cannot establish residence. Do not
# select risk sets with future markers or use them to calculate mortality.
AT_END = """
select yr as year, wk::varchar as lastMonday, exposed, scope,
    count(*) as atRiskInLastWeek,
    count(*) filter(event) as deathsInLastWeek,
    count(*) filter(not event) as presumedSurvivors,
    count(*) filter(lpz>wk) as laterLPZ,
    count(*) filter(last_clinical>wk) as laterHospitalOrLongClaim,
    count(*) filter(last_dose>wk) as laterDose,
    count(*) filter(greatest(lpz,last_clinical)>wk) as laterLPZOrClinical,
    count(*) filter(greatest(lpz,last_clinical,last_dose)>wk) as laterAny,
    count(*) filter(greatest(lpz,last_clinical,last_dose,result_date,recovery,positive)>wk)
        as laterIncludingAdministrative
from weeks cross join (values ('all'),('matched')) as choices(scope)
where (scope='all' or matched)
  and wk=date_trunc('week',make_date(yr,12,31))
group by all order by year,scope,exposed
"""


# Follow the subset already eligible and still undosed in the opening week
# of 2022. This flow table uses the whole cohort before matching. The three
# categories are mutually exclusive. A dose and death in the same week
# count as a switch first, preserving the original exposure convention.
FLOW = """
with opening as (
 select *,
        coalesce(first_dose < date '2024-01-01',false) as switched,
        coalesce(lpz < date '2024-01-01',false) as died
 from eligible
 where entry <= date '2022-01-03'
   and (lpz is null or lpz >= date '2022-01-03')
   and (first_dose is null or first_dose > date '2022-01-03')
)
select '2022-01-03' as firstMonday, '2023-12-25' as lastMonday,
    count(*) as unvaccinatedAtStart,
    count(*) filter(switched) as startedAnyProduct,
    count(*) filter(not switched and died) as unvaccinatedDeaths,
    count(*) filter(not switched and not died) as presumedSurvivorsStillUnvaccinated,
    count(*) filter(not switched and not died and lpz >= date '2024-01-01')
        as laterLPZ,
    count(*) filter(not switched and not died and last_dose >= date '2024-01-01')
        as laterDose,
    count(*) filter(not switched and not died and last_clinical >= date '2024-01-01')
        as laterHospitalOrLongClaim,
    count(*) filter(not switched and not died and
        greatest(lpz,last_dose,last_clinical) >= date '2024-01-01') as laterAny
from opening
"""


def records(db, query):
    result = db.execute(query)
    names = [col[0] for col in result.description]
    return [dict(zip(names, row, strict=True)) for row in result.fetchall()]


def run():
    if INPUT.stat().st_mode & 0o077:
        raise ValueError("Check file permissions")
    with INPUT.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != DIGEST:
            raise ValueError("Unexpected weekly release")
    with duckdb.connect() as db:
        db.execute(
            "set threads=2; set memory_limit='850MB'; set temp_directory=''; set enable_progress_bar=false"
        )
        db.execute("create macro monday(x) as strptime(x||'-1','%G-%V-%u')::date")
        db.execute(COHORT, [str(INPUT)])
        db.execute(WEEKS)
        db.execute(STRATA)
        totals = records(db, TOTALS)
        (chronology,) = records(db, CHRONOLOGY)
        end = records(db, AT_END)
        (flow,) = records(db, FLOW)
    if flow["unvaccinatedAtStart"] != sum(
        flow[key]
        for key in (
            "startedAnyProduct",
            "unvaccinatedDeaths",
            "presumedSurvivorsStillUnvaccinated",
        )
    ):
        raise ValueError("Unvaccinated opening group does not reconcile")
    for item in end:
        if not (
            item["laterAny"]
            <= item["laterIncludingAdministrative"]
            <= item["presumedSurvivors"]
        ):
            raise ValueError("Invalid later event count")
        if (
            item["atRiskInLastWeek"]
            != item["presumedSurvivors"] + item["deathsInLastWeek"]
        ):
            raise ValueError("Last week does not reconcile")
    for row in totals:
        r, s = row["R"], row["S"]
        rr = r / s
        factor = math.exp(1.95996398454 * math.sqrt(row["varianceTerm"] / (r * s)))
        row.update(
            ratio=rr,
            low=rr / factor,
            high=rr * factor,
            weightedV=r / row["overlapWeight"] * 365250 / 7,
            weightedU=s / row["overlapWeight"] * 365250 / 7,
        )
        for key, val in row.items():
            if isinstance(val, float):
                row[key] = round(val, 8)
    full = next(row for row in totals if row["period"] == "2021–23")
    if chronology["eligible"] != 1387 or [
        full[k] for k in ["vDeaths", "vTime", "uDeaths", "uTime", "ratio"]
    ] != [152, 64189, 99, 59159, 1.93090345]:
        raise ValueError("Baseline failed to reproduce")
    return {
        "sha256": DIGEST,
        "chronology": chronology,
        "totals": totals,
        "yearEnd": end,
        "openingFlow": flow,
        "definitions": {
            "dates": "ISO weeks assigned by Monday. Exposure and death weeks are included. A same-week first dose and death count as vaccinated.",
            "totals": "All person-weeks before matching use the all prefix. Other fields require both exposure groups in the same week, sex, five-year birth band and 13-week first-positive block. Rates are per 1,000 person-years.",
            "yearEnd": "Scope matched uses the final week only. Later markers come from the same first-episode record, strictly after the last Monday through the end of the available release. The horizon is shorter for 2023.",
            "laterAny": "A later LPZ death, dose, hospital field or Long COVID claim. Later marker categories may overlap. The administrative alternative also counts test and recovery fields. These checks do not establish residence or continuous medical observation.",
            "openingFlow": "All eligible records still unvaccinated during the first Monday week of 2022, before matching. Later markers describe only presumed survivors who remained undosed through 2023.",
        },
    }


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, allow_nan=False, indent=2))
