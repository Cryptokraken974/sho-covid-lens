# Trial mortality explorer

The [aggregate grid](../data/dayzero/explorer_trials.json) compares deaths from any cause under vaccine assignment and placebo assignment among trial participants who received a first injection. The [original analysis](DAYZERO.md) describes selection, death dates and censoring. The [source inventory](../data/dayzero/trials.json) gives the FDA disclosures, download references, file hashes and checks. This extension uses the same recipients, baseline measures, assigned arms and blinded follow-up.

These analyses are exploratory. Some people received a different product than assigned. The Moderna analysis also retains outside vaccinations, including 572 recorded on or before exit. The placebo arm cannot stand for people who remained unvaccinated throughout follow-up. Later doses select people who survived and returned, and the many subgroup comparisons have few events. A zero count can occur even when the underlying risk is positive.

## Counting time

Both arms count the calendar day of injection as day 0 and count the death day when death occurs within observation. Dates cannot resolve the sequence of events within one day. The planned spacing was 21 days in [Pfizer C4591001](https://www.fda.gov/media/152255/download#page=4), including [adolescents](https://www.fda.gov/media/160340/download#page=4), and 28 days in [Moderna P301](https://www.fda.gov/media/144673/download#page=13). We use each documented date, including deviations from schedule.

| Dose filter | Days included | Origin for the selected window |
| --- | --- | --- |
| First | Entire observed interval, including time after another injection | First injection |
| Dose 1 | Through the day before the second documented study injection or end of observation | First injection |
| Dose 2 | From the second documented study injection through end of observation | Second injection |

Pfizer uses VAX101DT through BDCSRDT inclusive. The S1 and S6 releases agree on VAX102, VAX102DT and the unplanned injection fields VAX10U and VAX10UDT. The second injection needs a date and a documented intervention within follow-up. One date lacks a product and so leaves follow-up in Dose 1. One blinded unplanned injection with a product qualifies as the second injection. The analysis excludes later crossover injections.

Moderna uses TR01SDT through AP01EDT, using CUTOFFDT for a missing or later end. DOSE2DT agrees with DOSE2FL and the date in DOS2DTM. Open-label injections do not define the second dose here. The original code verifies that the end precedes recorded unblinding and crossover.

We intersect the selected follow-up interval with both the window in days and the calendar year of observation. For example, a 2021 selection can include day 7 after an injection in December 2020. A participant contributes one day per included date. The vTime and cTime columns count person-days, vDeaths and cDeaths count deaths, and vN and cN count people contributing at least one day in each arm. The prefix v denotes vaccine assignment and c denotes placebo. For 0+ follow-up, deaths and time in Dose 1 and Dose 2 add up to First. People can appear in both intervals and in both years.

## Baseline filters

- Age and sex come from the trial records. Prior infection uses baseline SARS-CoV-2 status (COVBLST or SCOV2BL). A negative result can miss a previous infection, and unknown status remains separate.
- Pfizer uses COMBODFL and obesity status from BMICAT at ages 16+ or OBESEFL below 16. Moderna uses RISKGR1 and a BMI threshold of 30. Risk recorded means a positive trial flag or recorded obesity. None recorded requires a negative trial flag and documented absence of obesity under these definitions. Illnesses outside each screen can still be present. Incomplete screens can contribute to All without qualifying for either category.
- Each published row requires at least 100 contributors in **each** arm after all filters. A missing row can reflect insufficient contributors or an unsupported combination. It cannot be read as zero deaths. Each broader group is calculated independently using all eligible observations.

## Reproduction

From the research directory, verify the exported rows with the standard library.

```sh
python3 -m unittest discover -s tests -p test_explorer_trials.py
```

With independently obtained trial disclosures in a protected directory and the three corresponding PDFs in a separate dossier directory, set TRIAL_INPUTS and TRIAL_PDFS to those locations. The source filenames and checksums are listed in the [inventory](../data/dayzero/trials.json). Restrict the input directory to its owner and keep participant files out of the repository and web root.

```sh
umask 077
uv run --python 3.12 --with pyreadstat==1.3.9 --with pandas==3.1.2 --with jmp-convert==0.1.0 python scripts/explorer_trials.py --private "$TRIAL_INPUTS" --dossiers "$TRIAL_PDFS"
```

The script verifies the original tables and input hashes before writing aggregates. The tests compare the overlapping cells to the original analysis and reconcile times and deaths across non-overlapping windows, doses and years where every part is available.
