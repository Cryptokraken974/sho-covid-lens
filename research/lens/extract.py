"""Extract plain text and source addresses from a single JATS article."""

import re
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from xml.parsers import expat


_FLOATS = {"fig", "table-wrap", "supplementary-material", "inline-supplementary-material"}
_BREAKS = {"p", "title", "list-item", "break", "br", "sec", "fn", "license-p"}
_UNSAFE = re.compile(r"[\x7f-\x9f\u200b\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
_HREF = "http://www.w3.org/1999/xlink}href"


def parse_xml(raw: bytes) -> ET.Element:
    """Parse bounded provider XML without retrieving or expanding any declared entity."""
    # PMC often names an external JATS DTD. Never load it, resolve entities or
    # accept an internal subset, including declarations in non-UTF-8 encodings.
    if len(raw) > 16 * 1024 * 1024:
        raise ValueError("XML document exceeds 16 MiB")
    parser = expat.ParserCreate(namespace_separator="}")
    tree = ET.TreeBuilder()
    depth = count = 0

    def reject(*args):
        raise ValueError("Unsupported XML entity or internal DTD")

    def start(tag, attrs):
        nonlocal depth, count
        depth += 1
        count += 1
        if depth > 96 or count > 150_000:
            raise ValueError("XML structure exceeds extraction limits")
        tree.start(tag.rsplit("}", 1)[-1], attrs)

    def end(tag):
        nonlocal depth
        tree.end(tag.rsplit("}", 1)[-1])
        depth -= 1

    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    parser.StartDoctypeDeclHandler = lambda name, system, public, internal: internal and reject()
    parser.ExternalEntityRefHandler = parser.EntityDeclHandler = parser.SkippedEntityHandler = (
        reject
    )
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = tree.data
    try:
        parser.Parse(raw, True)
    except (expat.ExpatError, LookupError) as error:
        raise ValueError("Malformed provider XML") from error
    return tree.close()


def _clean(text):
    return " ".join(_UNSAFE.sub("", text).split())


def _parts(node):
    if node.tag in _FLOATS or node.tag in {"script", "style", "graphic", "ref-list"}:
        return
    if node.tag in _BREAKS:
        yield "\n"
    if node.text:
        yield node.text
    for child in node:
        # Keep a reference adjacent to a number from changing that number.
        if child.tag == "xref" and child.get("ref-type") in {"bibr", "fn", "table-fn"}:
            yield " ["
            yield from _parts(child)
            yield "]"
        elif child.tag == "sup" and child.find("xref") is None:
            yield "^("
            yield from _parts(child)
            yield ")"
        else:
            yield from _parts(child)
        if child.tail:
            yield child.tail
    if node.tag in _BREAKS:
        yield "\n"


def plain_text(node):
    """Keep inline scientific notation readable, omit nested figures and tables."""
    return _clean("".join(_parts(node))) if node is not None else ""


def _ids(article):
    ids = {}
    for field in article.findall("front/article-meta/article-id"):
        key = field.get("pub-id-type", "")
        value = plain_text(field)
        if key in {"pmcid", "pmc"} and re.fullmatch(r"(?:PMC)?[0-9]+", value, re.I):
            key, value = "pmcid", "PMC" + value.upper().removeprefix("PMC")
        elif key == "pmid" and re.fullmatch(r"[0-9]+", value):
            pass
        elif key == "doi" and re.fullmatch(r'10\.[0-9]{4,9}/[^\s<>"\\]+', value):
            value = value.lower()
        else:
            continue
        if ids.setdefault(key, value) != value:
            raise ValueError(f"Conflicting JATS {key} identifiers")
    return ids


def _locator(node, path):
    key = node.get("id", "")
    return f"{path} #{key}" if re.fullmatch(r"[A-Za-z0-9_.:-]{1,160}", key) else path


def _sections(parent, path="body", headings=()):
    # Emit each block of prose once, preserving order around nested sections.
    lines = [_clean(parent.text or "")]
    index = block = 0
    heading = " › ".join(headings) or "Article body"
    for child in parent:
        if child.tag == "sec":
            if any(lines):
                block += 1
                yield dict(
                    heading=heading,
                    locator=_locator(parent, f"{path}/block[{block}]"),
                    text="\n\n".join(filter(None, lines)),
                )
            index += 1
            title = (
                plain_text(child.find("title"))
                or plain_text(child.find("label"))
                or f"Section {index}"
            )
            yield from _sections(child, f"{path}/sec[{index}]", (*headings, title[:300]))
            lines = []
        elif child.tag not in {"title", "label"}:
            lines.append(plain_text(child))
        lines.append(_clean(child.tail or ""))
    if any(lines):
        yield dict(
            heading=heading,
            locator=_locator(parent, f"{path}/block[{block + 1}]"),
            text="\n\n".join(filter(None, lines)),
        )


def _rows(table, warnings):
    # Reserve positions covered by earlier cells without duplicating a
    # reported value across groups. Reject unbounded span expansion.
    rows = []
    reserved = {}
    allocated = 0
    for i, row in enumerate(table.iter("tr")):
        reserved = {pos: end for pos, end in reserved.items() if end > i}
        cells = [""] * (max(reserved, default=-1) + 1)
        pos = 0
        for cell in row:
            if cell.tag not in {"th", "td"}:
                continue
            while pos in reserved:
                pos += 1
            spans = [cell.get(key, "1") for key in ("colspan", "rowspan")]
            if not all(re.fullmatch(r"[1-9][0-9]{0,3}", span) for span in spans):
                warnings.add("A table uses unsupported cell spans. Check its source.")
                return []
            width, height = map(int, spans)
            if width > 1 or height > 1:
                warnings.add(
                    "Merged table cells use blank placeholders. Verify alignment in the article."
                )
            if pos + width > 512 or any(j in reserved for j in range(pos, pos + width)):
                warnings.add("A table exceeds the supported column layout. Check its source.")
                return []
            cells.extend([""] * (pos + width - len(cells)))
            cells[pos] = plain_text(cell)
            if height > 1:
                reserved.update({j: i + height for j in range(pos, pos + width)})
            pos += width
        allocated += len(cells)
        if allocated > 150_000:
            raise ValueError("Extracted table exceeds cell limit")
        if cells:
            rows.append(cells)
    return rows


def _supplements(article):
    hints = {}
    for tag in ("supplementary-material", "inline-supplementary-material"):
        for node in article.iter(tag):
            label = plain_text(node.find("label")) or plain_text(node.find("caption/title"))
            files = []
            for item in node.iter():
                href = item.get(_HREF) or item.get("href")
                if href:
                    try:
                        name = urlsplit(href).path.rsplit("/", 1)[-1]
                    except ValueError:
                        continue
                    if re.fullmatch(r"[\w.() -]{1,255}", name):
                        files.append(name)
            for name in files or [""]:
                hint = " · ".join(filter(None, [label, name]))
                hints[hint or _locator(node, f"Supplement {len(hints) + 1}")] = None
    return list(hints)


def extract_jats(raw: bytes) -> dict:
    """Parse a bare article or a single-article response from OAI-PMH or EFetch."""
    articles = list(parse_xml(raw).iter("article"))
    if len(articles) != 1:
        raise ValueError("Expected one JATS article")
    article = articles[0]
    warnings = set()
    abstract = "\n\n".join(
        filter(None, map(plain_text, article.findall("front/article-meta/abstract")))
    )
    licenses = article.findall("front/article-meta/permissions/license")
    license_text = "\n".join(
        filter(None, (plain_text(n) or n.get(_HREF) or n.get("license-type") for n in licenses))
    )
    body = article.find("body")
    sections = list(_sections(body)) if body is not None else []
    if not sections:
        warnings.add("No article body text was extracted.")
    for i, fig in enumerate(article.iter("fig"), 1):
        caption = plain_text(fig.find("caption"))
        if caption:
            sections.append(
                dict(
                    heading=plain_text(fig.find("label")) or f"Figure {i}",
                    locator=_locator(fig, f"fig[{i}]"),
                    text=caption,
                )
            )
        warnings.add("Figure images were not analyzed.")

    tables = []
    for i, wrap in enumerate(article.iter("table-wrap"), 1):
        label = plain_text(wrap.find("label")) or f"Table {i}"
        caption = plain_text(wrap.find("caption"))
        foot = plain_text(wrap.find("table-wrap-foot"))
        rows = _rows(wrap, warnings)
        if not rows:
            warnings.add("Some tables have no machine-readable rows. Check the original article.")
        tables.append(
            dict(
                label=label,
                locator=_locator(wrap, f"table-wrap[{i}]"),
                caption="\n".join(filter(None, [caption, foot])),
                rows=rows,
            )
        )

    supplements = _supplements(article)
    if supplements:
        warnings.add("Supplement references were found. Their files were not retrieved.")
    return dict(
        ids=_ids(article),
        license=license_text,
        abstract=abstract,
        sections=sections,
        tables=tables,
        supplements=supplements,
        warnings=sorted(warnings),
    )
