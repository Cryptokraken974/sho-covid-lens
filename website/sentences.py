"""One reading guide for each chart in the original twelve reports."""

SENTENCES = {
    "public-statements": {
        "Assessment": "Of the 82 statements reviewed, 32 went beyond what the evidence supported.",
        "Topic": "Death and transmission were the two most common topics in this selection.",
        "Speaker": "The bars count statements by the speaker’s role, so one speaker can appear more than once.",
    },
    "mortality-77-101": {
        "Record checks": "Both checks narrowed the estimated gap from 53% to 16% higher mortality in the vaccinated group.",
        "Age bands": "At each age, a ratio above 1 means the vaccinated group had the higher recorded death rate.",
        "Half-years": "Each point compares vaccinated and unvaccinated death rates during the same six months.",
    },
    "dcci-mortality": {
        "Rate ratios": "Only at a score of zero was the estimated death rate higher in the vaccinated group.",
        "Death rates": "Each pair compares deaths per 1,000 person-years among people with the same recorded health score.",
    },
    "dcci-follow-up": {
        "2022–23": "Of 566 initially unvaccinated people, 482 had no recorded dose or death over the next two years.",
        "2024 records": "Of those 482 records, 19 showed a death in 2024 and the rest provided no new evidence of follow-up.",
    },
    "covid-mortality": {
        "By age": "Each dot estimates how many people of that age died per 100,000 infections before vaccines were available.",
        "Ages 10–50": "Estimated deaths per 100,000 infections rose from about 3 at age 10 to 428 at age 50.",
        "England 75+": "Each point estimates the share of infections followed by death within 60 days of a positive test.",
        "Health history": "Within each age group, estimated deaths per infection were higher among people with a recorded condition.",
    },
    "timing-and-ade": {
        "First week": "The line tracks deaths from any cause per million person-days, starting on the date of the latest dose.",
        "ICU": "Each point compares intensive care risk in vaccinated and unvaccinated people who tested positive.",
        "Deaths": "A ratio below 1 means fewer deaths per 1,000 detected cases in the vaccinated group over the four weeks studied.",
        "Follow-up": "The estimated death rate was higher than in unvaccinated people only when follow-up stopped at the next dose.",
    },
    "causes-of-death": {
        "England · mRNA": "For each sex and dose, the interval includes the possibility of equal cardiac death rates in early and later weeks.",
        "England · Other": "A ratio above 1 means cardiac deaths were more frequent per week in the first 12 weeks than later.",
        "Florida": "Each point compares cardiac death rates in the first 28 days after the last dose with rates on days 28–174.",
        "US sites": "Each point compares cardiac death rates in the first 28 days after a dose with other periods in the same people.",
    },
    "ioannidis-and-raoult": {
        "Austria": "Each dose group is compared with previously infected adults who were still unvaccinated on the same date.",
        "Marseille": "Accounting for age changed the estimated odds of death in vaccinated versus unvaccinated cases the most.",
        "Test timing": "The bars count vaccinated people who tested positive, grouped by the time since their latest dose.",
        "Fatality": "Assuming antibodies faded faster increased estimated infections and lowered estimated deaths per infection.",
    },
    "vaccine-audit": {
        "Pfizer": "Dosing was the most common reason for excluding participants from the analysis in both trial groups.",
        "Moderna": "The bars count symptomatic and severe COVID-19 cases in the vaccine and placebo groups after dose two.",
        "AstraZeneca": "The vaccine group had one hospital admission but no cases meeting the trial’s definition of severe or critical disease.",
    },
    "real-world-outcomes": {
        "Pfizer": "At each interval after dose two, estimated effectiveness against symptoms was lower for Omicron than for Delta.",
        "Moderna": "Estimated effectiveness against Omicron symptoms fell from 75% at 2–4 weeks to 15% at 25 weeks or more.",
        "Admissions": "The study compared COVID-19 hospital admission rates for each vaccine group with matched unvaccinated adults.",
        "Deaths": "The study compared in-hospital COVID-19 death rates for each vaccine group with matched unvaccinated adults.",
    },
    "day-zero-mortality": {
        "Pfizer": "Neither group recorded a death on injection day, and most deaths in both groups occurred from day 28 onward.",
        "Moderna": "The trial recorded two deaths in the placebo group and none in the vaccine group over days 0–13.",
    },
    "covid-vaccine-comparison": {
        "Infection": "Each dot estimates 30-day deaths per million infections in people without the listed conditions on record.",
        "Myocarditis": "Each dot shows how many cases of heart muscle inflammation reviewers counted per million vaccinated people.",
        "Adolescents": "Each dot estimates how many more or fewer events occurred per million vaccinated teens than in unvaccinated peers.",
    },
}
