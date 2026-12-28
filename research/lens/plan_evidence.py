"""Locate candidate plan excerpts by topic. A keyword match never decides compliance."""

from hashlib import sha256
import re

from . import archive, plans


# Require both a topic and its role or mechanism in the same passage. A design
# label by itself says little about who had access to the treatment assignments.
_MASK = r"(?:un)?(?:blind(?:ed|ing)?|mask(?:ed|ing))|unaware|aware of|open[- ]label"
_ASSIGN = r"randomi[sz]\w*|allocat\w*|assignment|random sequence"
_BLOCKS = r"sequence|permuted|blocks?|stratif\w*|random number|computer.generated|minimi[sz]ation"
_CONCEAL = r"conceal\w*|opaque|sealed|central\w*|secure|inaccessible|not (?:be )?available|web.based|interactive (?:voice|web)"
_ROLES = {
    "mask-patient": r"participants?|subjects?|patients?",
    "mask-care": r"care providers?|clinicians?|physicians?|nurses?|treating (?:staff|team)",
    "mask-investigator": r"investigators?|(?:study|trial|research) (?:personnel|staff|team)",
    "mask-assessor": r"assessors?|adjudicators?|evaluators?|adjudication committee",
    "mask-analyst": r"(?:bio)?statisticians?|analysts?|(?:bio)?statistical team",
}
_RULES = {
    **{code: (_MASK, role) for code, role in _ROLES.items()},
    "mask-assessment": (_MASK, r"guess\w*|assess\w*|evaluat\w*|questionnaire|belie\w*"),
    "mask-method": (
        r"placebos?|" + _MASK,
        r"identical|match\w*|similar|appearance|packag\w*|tast\w*|color|colour|distinguish\w*|label[l]?ing",
    ),
    "mask-release": (
        r"un(?:blind|mask)\w*|break\w* the (?:blind|code)|code.break\w*|unlock\w*",
        "",
    ),
    "randomization": (_ASSIGN + "|random number", _BLOCKS),
    "concealment": (_ASSIGN, _CONCEAL),
    "implementation": (
        r"randomi[sz]\w*|allocat\w*|assign(?:ed|ing)?|sequence",
        r"implementation of (?:the )?allocation|enrol\w*|pharmac\w*|investigators?|personnel|statisticians?",
    ),
    "allocation": (_ASSIGN, _BLOCKS + "|" + _CONCEAL),
    "masking": (_MASK, ""),
    "exclusions": (plans.TOPICS["exclusions"] + r"|eligibility criteria|will be excluded", ""),
    "population": (plans.TOPICS["population"] + r"|analy[sz]ed as|m?ITT|per.protocol", ""),
    "changes": (plans.TOPICS["changes"], ""),
}


def _pattern(pattern):
    return re.compile(r"\b(?:" + pattern + r")\b", re.I)


_DESIGN = _pattern(r"(?:single|double|triple|quadruple)[- ](?:blind|mask)(?:ed|ing)?")
_PRIORITY = {
    "randomization": r"permuted|blocks?|random number generator|computer.generated sequence",
    "implementation": r"(?:randomi[sz]ation|allocation) (?:code|list|schedule|system|ID|sequence)|generate\w* (?:the )?sequence",
    "masking": r"(?:remain|be|are|were|is|was) (?:fully |all )?(?:un)?(?:blinded|masked|unaware)|(?:blinded|masked) to",
    "mask-release": r"safety|emergency|deterioration|at the request|rescue",
    "mask-method": r"identical|packag\w*|appearance|tast\w*|indistinguishable",
    "exclusions": r"excluded|exclusion criteria",
    "population": r"intention.to.treat|intent.to.treat|analysis (?:set|population)|mITT|per.protocol",
}
_ENDPOINTS = {
    "mortality": r"(?:\d+[ -]day |all.cause )mortality|mortality (?:at|through|by|on)",
    "clinical status": r"clinical status|ordinal (?:outcomes? )?scale",
    "time to sustained recovery": r"time to sustained recovery",
    "COVID-19 illness": r"incidence of (?:confirmed |symptomatic )?(?:COVID|SARS)",
}


def _rule(check):
    topic = check["topic"]
    code = check.get("code")
    if topic == "outcome":
        title = check.get("title", "")
        role = "secondary" if title.lower().startswith("secondary") else "primary"
        label = role + r" (?:efficacy )?(?:end[ -]?points?|outcomes?|measures?)"
        family = _ENDPOINTS.get(title.partition(" · ")[2])
        anchors = [family, label] if family else [label]
        preferred = [_pattern(word) for word in anchors]
        preferred.append(_pattern(label + r" (?:is|will be defined|defined as)"))
        return _pattern("|".join(anchors + [role + " analysis"])), None, preferred
    rule = _RULES.get(code, _RULES.get(topic))
    if rule:
        anchor, qualifier = rule
        preference = _PRIORITY.get(code, _PRIORITY.get(topic))
        return (
            _pattern(anchor),
            _pattern(qualifier) if qualifier else None,
            [_pattern(preference)] if preference else [],
        )
    return None


def _pinned(review):
    trial = review["trial"]
    pages = {}
    for plan in review["plans"]:
        saved = plan["saved"]
        if saved is None:
            continue
        name = plan["filename"]
        if name in pages or not plans.NAME.fullmatch(name):
            raise ValueError("Check the pinned plan filenames.")
        args = trial["id"], trial["revision"], name
        raw = plans.raw(*args)
        payload = plans.read(*args)
        texts = payload["pages"]
        if (
            saved["hash"] != payload["hash"]
            or sha256(raw).hexdigest() != saved["hash"]
            or sha256(archive.encode(texts).encode()).hexdigest() != saved["text_hash"]
            or len(texts) != saved["pages"]
        ):
            raise ValueError("Plan file or page text does not match the saved comparison.")
        pages[name] = texts
    return pages


def _passages(page):
    # Preserve the exact words and punctuation on one physical page. Discard
    # table-of-contents entries, page furniture and isolated section labels.
    if (
        re.search(r"\btable of contents\b", page[:500], re.I)
        or len(re.findall(r"(?m)^ *\d[\d.]* +\w.{1,190} {3,}\d+ *$", page)) >= 4
    ):
        return
    for block in re.split(r"\n\s*\n", page):
        if re.search(r"\.{3,}|(?:\. ){4}", block):
            continue
        lines = block.splitlines()
        # Multi-column layout is often a summary of other trials. Flattening it
        # can attach a role in one column to language in an unrelated column.
        if (
            lines
            and sum(len(re.findall(r" {3,}", line.strip())) >= 2 for line in lines) > len(lines) / 2
        ):
            continue
        for sentence in re.split(r"(?<=[.!?]) (?=[A-Z0-9])", " ".join(block.split())):
            # Bound long lists without losing a key phrase at a chunk boundary.
            for pos in range(0, len(sentence), 300):
                text = sentence[pos : pos + 500]
                if pos:
                    text = text.partition(" ")[2]
                if pos + 500 < len(sentence):
                    text = text.rpartition(" ")[0]
                words = len(text.split())
                if words >= 5 or (words >= 3 and _DETAIL.search(text)):
                    yield text
                if pos + 500 >= len(sentence):
                    break


_DETAIL = _pattern(r"will|shall|must|remain|until|only|cannot|should|are|is|was|were")
_CONTEXT = _pattern(
    r"assignment|placebo|treatment|group|database|eligibility|code|criteria|allocation|safety|emergency"
)


def match(review, checks):
    """Return up to two candidate excerpts per check, ordered like checks."""
    rules = [(_rule(check), check.get("code") in _ROLES) for check in checks]
    best = [[] for _ in rules]
    for name, pages in _pinned(review).items():
        for page, raw in enumerate(pages, 1):
            for text in _passages(raw):
                for (rule, role), hits in zip(rules, best):
                    if not rule:
                        continue
                    anchor, qualifier, preferred = rule
                    if not anchor.search(text) or (qualifier and not qualifier.search(text)):
                        continue
                    if role and not anchor.search(_DESIGN.sub("", text)):
                        continue
                    if any(ref["text"] == text for _, ref in hits):
                        continue
                    score = 3 * bool(_DETAIL.search(text)) + min(3, len(_CONTEXT.findall(text)))
                    # Prefer direct descriptions over references to a method.
                    # For outcomes, reward passages with both the endpoint
                    # and its primary/secondary designation.
                    score += sum(7 for term in preferred if term.search(text))
                    hits.append((score, dict(filename=name, page=page, text=text)))
                    hits.sort(key=lambda hit: hit[0], reverse=True)
                    del hits[2:]
    return [[ref for _, ref in hits] for hits in best]


def verify(review, rows):
    """Reject candidate excerpts outside the exact PDF editions of this comparison."""
    documents = _pinned(review)
    for refs in rows:
        if not isinstance(refs, list) or len(refs) > 2:
            raise ValueError("Invalid plan passage list.")
        for ref in refs:
            if (
                not isinstance(ref, dict)
                or ref.keys() != {"filename", "page", "text"}
                or not isinstance(ref["filename"], str)
            ):
                raise ValueError("Invalid plan passage.")
            pages = documents.get(ref["filename"], [])
            page, text = ref["page"], ref["text"]
            if (
                type(page) is not int
                or not 1 <= page <= len(pages)
                or not isinstance(text, str)
                or not 1 <= len(text) <= 500
                or text != " ".join(text.split())
                or text not in " ".join(pages[page - 1].split())
            ):
                raise ValueError("Plan excerpt could not be located on the pinned page.")
