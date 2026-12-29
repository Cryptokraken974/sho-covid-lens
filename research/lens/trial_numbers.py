"""Offline trial screens. Only aggregate coverage and counts leave this module."""

import re
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat
from openpyxl.utils import column_index_from_string, get_column_letter

from .number_screen import read_book, screen, sha

TESTS = {
    "LB": "LB",
    "IS": "IS",
    "VS": "VS",
    "EG": "EG",
    "MB": "MB",
    "FAHO": "FA",
    "FAAE": "FA",
    "FAOT": "FA",
    "FAEF": "FA",
    "MO": "MO",
    "FACE": "FA",
}
EVENTS = {
    "AE": ["AESTDY", "AEENDY"],
    "ADAE": ["ASTDY", "AENDY", "ADURN"],
    "CE": ["CESTDY", "CEENDY"],
    "ADCEVD": ["CESTDY", "CEENDY", "ADURN"],
    "DS": ["DSSTDY"],
    "ADDS": ["ASTDY"],
    "HO": ["HOSTDY", "HOENDY"],
    "DD": ["DDDY"],
    "EX": ["EXSTDY", "EXENDY"],
}
LAB = {
    "LB",
    "IS",
    "VS",
    "EG",
    "MB",
    "MO",
    "ADLB",
    "ADVA",
    "ADVS",
    "SUPPLB",
    "SUPPIS",
    "ADIS",
    "ADMB",
}
DEATHS = {"ADSL", "ADSLSF", "DM", "DD", "DS", "ADDS", "SUPPDS", "SUPPDD"}
ADVERSE = {
    "AE",
    "ADAE",
    "ADAESMQ",
    "FAAE",
    "SUPPAE",
    "ADARP7D",
    "ADARSUM",
    "ADAR",
    "ADAR1",
    "ADAR2",
    "ADFACEVD",
    "FACE",
    "CE",
    "ADCEVD",
    "HO",
    "FAHO",
    "FAOT",
}
REDACT = re.compile(r"^[\s]*(?:[<>≤≥]|BLQ|BQL|ULOQ|LLOQ)", re.IGNORECASE)


def category(domain):
    if domain in LAB or domain == "lab":
        return "Labs"
    if domain in DEATHS:
        return "Deaths"
    if domain in ADVERSE:
        return "Adverse events"
    if domain in ("EX", "ADEX"):
        return "Exposure"
    return "Efficacy"


def read_fields(path, wanted):
    if path.suffix.lower() == ".jmp":
        import jmp_convert

        df = jmp_convert.read_jmp(path).to_pandas()
        return df[[c for c in df if c in wanted]]
    if path.suffix.lower() != ".xpt":
        raise ValueError("Expected XPT or JMP")
    data, _ = pyreadstat.read_xport(
        str(path),
        encoding="LATIN1",
        disable_datetime_conversion=True,
        usecols=sorted(wanted | {"STUDYID"}),
    )
    return data


def fields(domain):
    if domain in TESTS:
        prefix = TESTS[domain]
        return (
            [prefix + "STRESN"],
            [prefix + s for s in ("TESTCD", "STRESU", "SPEC", "METHOD", "TSTDTL")],
            [prefix + "ORRES", prefix + "STRESC"],
        )
    if domain in EVENTS:
        return EVENTS[domain], [], []
    if domain in ("ADSL", "ADSLSF"):
        return ["DTHDT", "TR01SDT", "TRTSDT"], [], []
    if domain == "DM":
        return ["DTHDTC", "RFXSTDTC"], [], []
    if domain.startswith("SUPP"):
        return [], [], []
    if domain == "ADEFF":
        return ["ADY"], ["PARAMCD", "APERIOD"], []
    if domain.startswith("ADTT"):
        return ["AVAL"], ["PARAMCD", "APERIOD", "CNSR"], []
    if domain in ("ADVA", "ADVS", "ADLB", "ADIS", "ADMB"):
        return ["AVAL"], ["PARAMCD", "AVALU", "ISTSTDTL"], ["AVALC"]
    return ["AVAL", "ADY", "ASTDY", "AENDY"], ["PARAMCD", "APERIOD"], ["AVALC"]


def numbers(v):
    return pd.to_numeric(v, errors="coerce").to_numpy(dtype=float, na_value=np.nan)


def intervals(df, domain):
    if domain == "DM":
        if not {"RFXSTDTC", "DTHDTC"}.issubset(df):
            return None

        def date(col):
            return pd.to_datetime(
                df[col].astype("string").str[:10], format="%Y-%m-%d", errors="coerce"
            )

        return (date("DTHDTC") - date("RFXSTDTC")).dt.days
    start = "TR01SDT" if "TR01SDT" in df else "TRTSDT"
    if "DTHDT" not in df or start not in df:
        return None
    if pd.api.types.is_numeric_dtype(df.DTHDT) and pd.api.types.is_numeric_dtype(
        df[start]
    ):
        return df.DTHDT - df[start]
    return (
        pd.to_datetime(df.DTHDT, errors="coerce")
        - pd.to_datetime(df[start], errors="coerce")
    ).dt.days


def summarize(columns, **metadata):
    tested = screen(columns)
    hits = tested.pop("hits")
    # Independent private adjudication required for any hit. No fitted values,
    # subject numbers, row spans, assay labels or field contents on the website.
    return {
        **metadata,
        **tested,
        "flags": len(hits),
        "families": dict(Counter(x["family"] for x in hits)),
    }


def inspect_file(path, domain):
    """Analyze designated clinical fields within stable test/unit strata in file order."""
    path = Path(path)
    values, groups, qualifiers = fields(domain)
    data = read_fields(path, set(values + groups + qualifiers))
    groups = [g for g in groups if g in data]
    if domain in ("DM", "ADSL", "ADSLSF"):
        elapsed = intervals(data, domain)
        values = []
        if elapsed is not None:
            data["Days to death"] = elapsed
            values = ["Days to death"]
    values = [v for v in values if v in data]
    indices = (
        list(
            data.groupby(
                groups, sort=False, dropna=False, observed=True
            ).indices.values()
        )
        if groups
        else [np.arange(len(data))]
    )
    columns = {}
    excluded = 0
    by_field = {}
    for field in values:
        v = numbers(data[field]).copy()
        if field.endswith("STRESN") or field == "AVAL":
            for q in qualifiers:
                if q in data:
                    censored = (
                        data[q]
                        .astype("string")
                        .str.match(REDACT, na=False)
                        .to_numpy(dtype=bool)
                    )
                    excluded += int(np.sum(censored & np.isfinite(v)))
                    v[censored] = np.nan
        by_field[field] = int(np.isfinite(v).sum())
        for i, ix in enumerate(indices):
            y = v[ix]
            valid = np.flatnonzero(np.isfinite(y))
            if len(valid):
                columns[i, field] = list(zip((valid + 1).tolist(), y[valid].tolist()))
    return summarize(
        columns,
        rows=len(data),
        fields=by_field,
        groups=groups,
        qualified_removed=excluded,
        formulas=None,
        random_formulas=None,
    )


def inspect_figure(path, selection):
    """AZ data releases include both figure points and aggregate tables."""
    columns, meta = read_book(path)
    if selection == "C and G on first sheet":
        columns = {k: v for k, v in columns.items() if k in ((1, "C"), (1, "G"))}
    elif selection != "all numeric":
        start, *end = selection.split(":")
        letters = {
            get_column_letter(i)
            for i in range(
                column_index_from_string(start),
                column_index_from_string(end[0] if end else start) + 1,
            )
        }
        columns = {k: v for k, v in columns.items() if k[1] in letters}
    book = path.suffix.lower() == ".xlsx"
    return summarize(
        columns,
        rows=None,
        fields={},
        groups=[],
        selection=selection,
        formulas=meta["formulas"] if book else None,
        random_formulas=len(meta["calls"]) if book else None,
        formula_text=meta["text_calls"],
    )


def inspect_checked(path, source):
    if path.stat().st_mode & 0o077:
        raise ValueError("Use owner-only input permissions")
    if sha(path) != source["sha256"]:
        raise ValueError("Check file integrity")
    if "selection" in source:
        report = inspect_figure(path, source["selection"])
    else:
        report = inspect_file(path, source["domain"])
    if sha(path) != source["sha256"]:
        raise ValueError("Input changed")
    return report
