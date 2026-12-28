"""Look for distinctive repeated result cells across and within published tables.

Six adjacent cells form one comparison window. Count/percentage pairs count
as a single cell. Within a paper a shorter series of repeated timed control
counts can explain shared comparisons. Citations use untouched source cells.
"""

from collections import defaultdict
from decimal import Decimal
import re
from typing import NamedTuple

from . import candidates

_SHAPES = ((3, 2), (2, 3), (6, 1), (1, 6))
_MAX_TABLES = 256
_MAX_CELLS = 100_000
_MAX_WINDOWS = 50_000
_MAX_COMPARISONS = 100_000
_MAX_FINDINGS = 80
_MAX_BUCKET = 24
_NUMBER = r"-?(?:[0-9]{1,12}|[0-9]{1,3}(?:,[0-9]{3}){1,3})(?:[.·][0-9]{1,8})?"
_CELL = re.compile(
    rf"({_NUMBER})(%)?(?:\s*/\s*([0-9]{{1,12}}))?"
    rf"(?:\s*(?:\(\s*({_NUMBER})\s*(%)?\s*\)|±\s*({_NUMBER})))?" + candidates._FOOTNOTE
)
_CREDIT = re.compile(
    r"\b(?:(?:reproduced|adapted|reprinted) (?:with permission )?from|"
    r"shared control (?:group|arm)|same (?:study population|cohort|control group) as)\b",
    re.I,
)


def _value(text):
    if len(text) > 96:
        return None
    match = _CELL.fullmatch(text.replace("−", "-").strip())
    if not match:
        return None
    # Keep percentages, ratios, parentheses and ± distinct. A signed value or
    # reported denominator must survive formatting normalization.
    return tuple(
        Decimal(v.replace(",", "").replace("·", ".")) if v and v != "%" else v
        for v in match.groups()
    )


class _Table(NamedTuple):
    index: int
    doc: dict
    source: dict
    headings: dict
    numbers: dict

    def labels(self, r, c):
        row = self.source["rows"][r]
        label = row[0] if c and (r, 0) not in self.numbers else ""
        return label if len(label) <= 120 else "", self.headings[r].get(c, "")

    def evidence(self, r, c):
        address = (
            self.source.get("locator") or self.source.get("label") or f"Table {self.index + 1}"
        )
        labels = [v for v in self.labels(r, c) if v]
        return dict(
            id=self.doc["id"],
            revision=self.doc["revision"],
            locator=" · ".join([address, f"R{r + 1} C{c + 1}", *labels]),
            text=self.source["rows"][r][c],
        )


def _table(doc, source, index):
    numbers, headings = {}, {}
    labels, ignored = {}, set()
    depth = 0
    for r, row in enumerate(source["rows"]):
        values = {c: v for c, text in enumerate(row) if c not in ignored and (v := _value(text))}
        if values:
            numbers.update({(r, c): v for c, v in values.items()})
            headings[r] = labels
            depth = 0
            continue
        if not depth:
            if numbers and not any(candidates._N_MARKER.search(t) for t in row):
                continue
            # A later subgroup heading can change the population size.
            labels, ignored = {}, set()
        depth += 1
        if depth <= 3:
            for c, text in enumerate(row):
                if text:
                    joined = " ".join(filter(None, [labels.get(c), text]))
                    # A cut number must never be treated as a complete group size.
                    labels[c] = joined if len(joined) <= 140 else ""
                    if re.fullmatch(
                        r"(?:patient |study |participant |subject )?(?:id|no\.|day|week|month|year|time ?point|visit)(?: number)?",
                        joined,
                        re.I,
                    ):
                        ignored.add(c)
    return _Table(index, doc, source, headings, numbers)


_CONTROL = re.compile(
    r"((?:controls?|placebo|usual care)(?: (?:arm|group|participants|patients|subjects))?)"
    r"(?:\s*\(?\s*n\s*=\s*([0-9]{1,9})\s*\)?)?",
    re.I,
)
_TIME = re.compile(r"\b(hours?|days?|weeks?|months?|years?)\s*([0-9]{1,4})\b", re.I)


def _controls(table):
    # Percentage and p-value columns can separate the fractions for each visit.
    # Require explicit time labels and a fixed denominator in a named control row.
    for r, headings in table.headings.items():
        row = table.source["rows"][r]
        label = _CONTROL.fullmatch(row[0]) if row and len(row[0]) <= 120 else None
        if not label:
            continue
        points = []
        for c in range(1, len(row)):
            heading = headings.get(c, "")
            value = table.numbers.get((r, c))
            if (
                value
                and value[2]
                and not value[1]
                and 0 <= value[0] <= value[2]
                and value[0] % 1 == 0
            ):
                stamp = _TIME.search(heading)
                if stamp:
                    normalized = _TIME.sub(r"\1\2", heading.casefold())
                    points.append(
                        (stamp[1].casefold() + stamp[2], normalized, value[0], value[2], c)
                    )
        for start in range(len(points) - 3):
            times, headers, counts, sizes, cols = zip(*points[start : start + 4])
            if len(set(times)) != 4 or len(set(sizes)) != 1 or len(set(counts)) < 3:
                continue
            if label[2] and int(label[2]) != sizes[0]:
                continue
            yield (label[1].casefold(), headers), (counts, sizes[0]), [(r, c) for c in cols]


def _control_match(first, previous, second, current):
    return dict(
        rule="table-reuse",
        state="context",
        title="Repeated control series",
        summary="Four control fractions match at the same time points in two tables from this paper.",
        detail="An overall comparison and its subgroups can legitimately reuse the same control arm. Check the treatment definitions, denominators and follow-up dates before counting controls as independent observations.",
        evidence=[first.evidence(*cell) for cell in previous]
        + [second.evidence(*cell) for cell in current],
    )


class _Block(NamedTuple):
    table: _Table
    r: int
    c: int
    h: int
    w: int
    values: tuple

    def coordinates(self):
        for i in range(self.h):
            for j in range(self.w):
                yield self.r + i, self.c + j


def _distinctive(values):
    # Avoid identical zeroes, round cut points, serial IDs and regular scales.
    primary = [v[0] for v in values]
    if len(set(primary)) < 5:
        return False
    diverse = {v for v in primary if (abs(v) >= 10 or v % 1) and abs(v) != 100}
    if len(diverse) < 3:
        return False
    if all(v % 1 == 0 and 1900 <= v <= 2100 for v in primary):
        return False
    return len({a - b for a, b in zip(primary[1:], primary)}) > 1


def _blocks(table):
    for h, w in _SHAPES:
        for r, c in table.numbers:
            values = tuple(table.numbers.get((r + i, c + j)) for i in range(h) for j in range(w))
            if None not in values and _distinctive(values):
                yield _Block(table, r, c, h, w, values)


def _link(a, b):
    x, y = a.table.doc, b.table.doc
    if x["id"] == y["id"]:
        return "Both blocks come from the same publication."
    if x.get("doi") and x["doi"].casefold() == y.get("doi", "").casefold():
        return "Both records list the same DOI."
    shared = set(x.get("trials", [])) & set(y.get("trials", []))
    if shared:
        return "The papers share a trial reference (" + ", ".join(sorted(shared)[:3]) + ")."
    for src, dst in ((x, y), (y, x)):
        for ref in src.get("related", []):
            if ref["id"] == dst["id"]:
                return "The publication records are linked (" + ref["relation"][:80] + ")."
    for table in (a.table, b.table):
        text = table.source.get("caption", "")[:4000]
        if _CREDIT.search(text) and not re.search(r"\b(?:not|no|never|neither)\b", text, re.I):
            return "A caption mentions reuse. Verify that the credit covers these data."
    return ""


def _denominator(heading):
    if len(candidates._N_MARKER.findall(heading)) == 1 and (m := candidates._N.search(heading)):
        return candidates._integer(m[1])


def _finding(a, b):
    differing = [i for i in range(6) if a.values[i] != b.values[i]]
    if len(differing) > 1:
        return
    if differing and not _distinctive([v for i, v in enumerate(a.values) if i not in differing]):
        return
    left, right = list(a.coordinates()), list(b.coordinates())
    labels = [
        (a.table.labels(*first), b.table.labels(*second))
        for first, second in zip(left, right, strict=True)
    ]
    renamed = any(
        x and y and x.casefold() != y.casefold()
        for first, second in labels
        for x, y in zip(first, second)
    )
    bases = [(_denominator(first[1]), _denominator(second[1])) for first, second in labels]
    changed = next(((x, y) for x, y in bases if x and y and x != y), None)
    link = _link(a, b)
    state, rule = "review", "table-reuse"
    if differing:
        # Keep a mismatch only if labels support a comparison at the changed cell.
        i = differing[0]
        first, second = labels[i]
        # Switching between fractions and percentages can change the display
        # while describing exactly the same observation.
        if tuple(map(type, a.values[i])) != tuple(map(type, b.values[i])):
            return
        if (
            not all(first)
            or not all(second)
            or any(x.casefold() != y.casefold() for x, y in zip(first, second))
        ):
            return
        rule = "table-conflict"
        title = "One value differs in a repeated block"
        summary = f"Five cells agree. Cell {i + 1} differs under matching row and column labels."
    elif changed:
        rule = "table-conflict"
        title = "Repeated values with different group sizes"
        summary = f"Six cells agree. Corresponding column headings give N = {changed[0]} and N = {changed[1]}."
    else:
        title = "Repeated numerical block"
        summary = "Six adjacent result cells agree after normalizing number formats."
        if renamed:
            summary += " Some labels differ."
        if link and not (renamed and a.table.doc["id"] == b.table.doc["id"]):
            state = "context"
    detail = f"Compare the {a.h} × {a.w} blocks in row order. Check arm definitions, dates, footnotes, corrections and shared controls before counting independent observations. Matching results alone cannot establish duplicate patients or intent."
    if link:
        detail = link + " " + detail
    return dict(
        rule=rule,
        state=state,
        title=title,
        summary=summary,
        detail=detail,
        evidence=[a.table.evidence(*cell) for cell in left]
        + [b.table.evidence(*cell) for cell in right],
    )


def scan(docs):
    """Count eligible table pairs, including nonoverlapping blocks in one table.

    Candidate windows with at least five identical cells must share a complete
    first or second half. Compare the full records before emitting a finding.
    Keep one example per pair and relative offset to avoid repeated alerts
    for sliding windows through the same region.
    """
    inspected = set()
    prior = defaultdict(set)
    index = defaultdict(list)
    findings = {}
    tables = cells = windows = comparisons = 0
    limited = False

    def result(truncated=False):
        return dict(
            checked=len(inspected), limited=limited or truncated, findings=list(findings.values())
        )

    seen = set()
    for doc in docs:
        key = doc["id"], doc["revision"]
        if key in seen:
            continue
        seen.add(key)
        controls = defaultdict(dict)
        for source in doc["tables"]:
            tables += 1
            if tables > _MAX_TABLES:
                return result(True)
            cells += sum(len(row) for row in source["rows"])
            if cells > _MAX_CELLS:
                return result(True)
            table = _table(doc, source, tables - 1)
            for series, values, coordinates in _controls(table):
                windows += 1
                if windows > _MAX_WINDOWS:
                    return result(True)
                previous = controls[series]
                for earlier, old_values, old_coords in previous.values():
                    comparisons += 1
                    if comparisons > _MAX_COMPARISONS:
                        return result(True)
                    if earlier is table:
                        continue
                    key = (earlier.index, table.index)
                    inspected.add(key)
                    if old_values == values and key not in findings:
                        if len(findings) >= _MAX_FINDINGS:
                            return result(True)
                        findings[key] = _control_match(earlier, old_coords, table, coordinates)
                previous[table.index, values] = (table, values, coordinates)
            bounds = {}
            for b in _blocks(table):
                windows += 1
                if windows > _MAX_WINDOWS:
                    return result(True)
                if b.h not in bounds:
                    bounds[b.h] = [b.r, b.r, b.c, b.c]
                    inspected.update((other, table.index) for other in prior[b.h])
                    prior[b.h].add(table.index)
                extent = bounds[b.h]
                extent[:] = [
                    min(extent[0], b.r),
                    max(extent[1], b.r),
                    min(extent[2], b.c),
                    max(extent[3], b.c),
                ]
                if extent[1] - extent[0] >= b.h or extent[3] - extent[2] >= b.w:
                    inspected.add((table.index, table.index))
                for start in (0, 3):
                    key = (b.h, start, b.values[start : start + 3])
                    hits = index[key]
                    for a in hits:
                        comparisons += 1
                        if comparisons > _MAX_COMPARISONS:
                            return result(True)
                        if start and a.values[:3] == b.values[:3]:
                            continue
                        if a.table is table and abs(a.r - b.r) < b.h and abs(a.c - b.c) < b.w:
                            continue
                        offset = (a.table.index, table.index, b.r - a.r, b.c - a.c)
                        if offset in findings and findings[offset]["rule"] == "table-conflict":
                            continue
                        found = _finding(a, b)
                        if found and (offset not in findings or found["rule"] == "table-conflict"):
                            if offset not in findings and len(findings) >= _MAX_FINDINGS:
                                return result(True)
                            findings[offset] = found
                    if len(hits) < _MAX_BUCKET:
                        hits.append(b)
                    else:
                        limited = True
    return result()
