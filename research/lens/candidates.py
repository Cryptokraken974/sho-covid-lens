"""Recognize possible crude count/percentage pairs in extracted article tables.

Addresses are one-based in the stored grid, including merged-cell placeholders.
Never choose a denominator by working backwards from a displayed percentage.
"""

import re
from collections import defaultdict
from typing import NamedTuple


# Counts must be integers with optional *consistent* thousands separators.
_INTEGER = r"(?:[0-9]{1,12}|[0-9]{1,3}(?: [0-9]{3}){1,3}|[0-9]{1,3}(?:,[0-9]{3}){1,3})"
_DECIMAL = r"[0-9]{1,3}(?:[.·][0-9]{1,6})?"
_FOOTNOTE = r"(?: *(?:\[[a-zA-Z0-9*†‡§¶‖]{1,6}\]|\^\([a-zA-Z*†‡§¶‖]\)|[*†‡§¶‖])){0,3}"
_PAIR = re.compile(rf"({_INTEGER})(?: */ *({_INTEGER}))? *\( *({_DECIMAL}) *(%?) *\){_FOOTNOTE}")
_FRACTION = re.compile(rf"({_INTEGER}) */ *({_INTEGER}){_FOOTNOTE}")
_PERCENT = re.compile(rf"({_DECIMAL}) *(%?){_FOOTNOTE}")
_N_MARKER = re.compile(r"\bn *=", re.I)
_N = re.compile(rf"\bn *= *({_INTEGER}) *(?=\)|$|\[|\]|[,;] [^0-9])", re.I)
_FORMAT = re.compile(
    r"\b(?:n|no\.?|number|count)(?: */ *(?:total *)?(?:n|no\.?|number)?)? *"
    r"\( *(?:%|percent(?:age)?) *\)",
    re.I,
)
_UNIT = re.compile(r"(?:%|percent(?:age)?(?: *\(%\))?)", re.I)
_MODEL = re.compile(
    r"\b(?:adjusted|weighted|standardi[sz]ed|imputed|model.based|kaplan.meier|actuarial|"
    r"cumulative incidence|survival estimates?|survey weights?)\b",
    re.I,
)
_OTHER = re.compile(
    r"\b(?:means?|median|sd|se|standard deviation|standard error|iqr|interquartile|"
    r"ci|confidence interval|hazard ratio|risk ratio|odds ratio|p.value)\b",
    re.I,
)


class Cell(NamedTuple):
    row: int
    col: int
    text: str


def _integer(raw):
    return int(raw.replace(" ", "").replace(",", ""))


def _header(rows):
    """Read only the first few non-numeric header rows, keeping exact alignment."""
    columns = defaultdict(list)
    common = None
    depth = 0
    for i, row in enumerate(rows[:3], 1):
        filled = [Cell(i, j, s) for j, s in enumerate(row, 1) if s]
        if len(filled) == 1 and filled[0].col == 1:
            break
        if any(re.match(r"[-+−<>≤≥]?[0-9]", cell.text) for cell in filled):
            break
        # A single format entry with empty placeholders can label multiple arms.
        if filled and (
            (len(filled) == 1 and _FORMAT.fullmatch(filled[0].text))
            or (filled[0].col == 1 and _FORMAT.search(filled[0].text))
        ):
            common = filled[0]
        for cell in filled:
            columns[cell.col].append(cell)
        depth = i
    return depth, columns, common


def _denominator(labels, column, group, refs):
    matches = [
        (basis, cell)
        for basis, cells in (("row", labels), ("column", column))
        for cell in cells
        if _N_MARKER.search(cell.text)
    ]
    refs.extend(cell for _, cell in matches)
    if group and _N_MARKER.search(group.text):
        refs.append(group)
        return None, "unknown", "A subgroup total may change the denominator. Check its definition."
    if not matches:
        return None, "unknown", "No explicit denominator is aligned with this count."
    if len(matches) == 1:
        basis, cell = matches[0]
        found = _N.search(cell.text)
        if found and len(_N_MARKER.findall(cell.text)) == 1:
            return _integer(found[1]), basis, ""
    return None, "unknown", "The denominator labels are ambiguous or unsupported."


def _clean(value):
    # Never mistake a cropped prefix of a large field for a complete number.
    return " ".join(value.split()) if len(value) <= 1024 else "…"


def _adjacent(cell, row, columns, refs):
    """A fraction can pair with a percentage in the next column, never a later column."""
    j = cell.col
    right = _PERCENT.fullmatch(row[j]) if j < len(row) else None
    unit = next((c for c in columns[j + 1] if _UNIT.fullmatch(c.text)), None)
    if right and (unit or (right[2] and not columns[j + 1])):
        refs.append(cell)
        if unit:
            refs.append(unit)
        return j + 1, "adjacent", right[1], ""
    return j, "inline", None, "The fraction has no associated percentage."


def candidates(table: dict):
    """Yield proposed counts with evidence cells, or explain why arithmetic is unsafe."""
    rows = [[_clean(s) for s in row] for row in table["rows"]]
    depth, columns, common = _header(rows)
    caption = table.get("label", "") + " " + table.get("caption", "")
    caution = (
        len(caption) > 16000
        or _MODEL.search(caption)
        or any(_MODEL.search(c.text) for c in columns[1])
    )
    caption_unit = not caution and _FORMAT.search(caption) and not _OTHER.search(caption)
    group = None
    for i, row in enumerate(rows, 1):
        if i <= depth:
            continue
        filled = [Cell(i, j, s) for j, s in enumerate(row, 1) if s]
        if not filled:
            group = None
            continue
        first = filled[0]
        # A later block may introduce a different set of arms. Do not retain
        # the initial denominator where a new heading appears.
        if any(c.col > 1 and _N_MARKER.search(c.text) for c in filled) and not any(
            _PAIR.fullmatch(c.text) or _FRACTION.fullmatch(c.text) for c in filled
        ):
            if (group and _MODEL.search(group.text)) or _MODEL.search(first.text):
                caution = True
            columns = defaultdict(list)
            common = group = None
            for c in filled:
                columns[c.col].append(c)
            continue
        if len(filled) == 1 and first.col <= 2 and not re.match(r"[0-9]", first.text):
            group = first
            continue
        labelled = not (
            _PAIR.fullmatch(first.text)
            or _FRACTION.fullmatch(first.text)
            or _PERCENT.fullmatch(first.text)
        )
        for cell in filled:
            if len(cell.text) > 96:
                continue
            pair = _PAIR.fullmatch(cell.text)
            values = pair or _FRACTION.fullmatch(cell.text)
            if not values:
                continue
            refs = []
            j = cell.col
            numerator = _integer(values[1])
            denominator = _integer(values[2]) if values[2] else None
            if pair:
                target = j
                basis = "inline" if denominator is not None else "unknown"
                reported = pair[3]
                reason = ""
            else:
                target, basis, reported, reason = _adjacent(cell, row, columns, refs)
            labels = [first] if labelled and first.col < j else []
            column = columns[j] + (columns[target] if target != j else [])
            local = labels + column + ([group] if group else [])
            context = " ".join(c.text for c in local)
            explicit = not pair or bool(pair[4])
            signal = next((c for c in local if _FORMAT.search(c.text)), common)
            if not explicit and not signal and not caption_unit:
                # A pair of numbers could just as well represent a mean and SD.
                if _OTHER.search(context) or not (
                    denominator is not None or _N_MARKER.search(context)
                ):
                    continue
                reason = "The second value has no clear percentage label."
            if not explicit and signal:
                refs.append(signal)
            if denominator is None:
                denominator, basis, issue = _denominator(labels, column, group, refs)
                reason = reason or issue
            if caution or _MODEL.search(context) or any(c.text == "…" for c in local):
                reason = (
                    "Verify that these are crude counts. The context may require another method."
                )
            elif _OTHER.search(context):
                reason = "The labels suggest another statistic. Check the original table."
            col_titles = [c.text for c in column if not _UNIT.fullmatch(c.text)]
            yield dict(
                row=i,
                column=target,
                row_label=first.text[:180] if labels else f"Row {i}",
                column_label=" · ".join(col_titles)[:180] or f"Column {target}",
                numerator=numerator,
                denominator=denominator,
                reported=reported.replace("·", ".") if reported else None,
                basis=basis,
                context=[[c.row, c.col] for c in dict.fromkeys(refs)],
                reason=reason,
            )
