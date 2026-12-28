"""Passage-level allocation screens based on CONSORT 2025 items 17–19.

The registration describes the intended design. Even a detailed publication
cannot independently establish implementation or exclude selection bias.
"""

import re

from .methods import _check, _field, _passages

_ALLOCATION = "protocolSection.designModule.designInfo.allocation"
_SEQUENCE = r"(?:(?:random|treatment) )?(?:allocation|randomi[sz]ation|assignment) (?:list|sequence|schedule)"
_ASSIGNED = r"(?:assigned|allocated|randomi[sz]ed)(?: (?:participants|patients|subjects|people))?"
_STAFF = (
    r"(?:recruiters?|(?:enrolling|recruiting) (?:staff|personnel|investigators?|clinicians?|nurses?)|"
    r"(?:staff|personnel|investigators?|nurses?) who (?:enrolled|assigned|recruited) (?:participants|patients))"
)
_FUTURE = rf"(?:{_SEQUENCE}|next (?:treatment |group )?(?:allocation|assignment))"
_EXCLUDE = re.compile(
    r"\b(?:if|would|could|may|might|will|should|planned|proposed|hypothetical|recommended|"
    r"rather than|instead of|unlike|earlier|prior studies|elsewhere|other research|for example|"
    r"(?<!until )(?:after|once)|following|post[- ](?:enrolment|enrollment|assignment|randomi[sz]ation)|database lock)\b",
    re.I,
)
_NEGATED = re.compile(
    r"\b(?:not|no|never|neither|without|denied|avoided|prevented|false|incorrect|didn['’]t)\b", re.I
)


def _first(passages, pattern):
    regex = re.compile(rf"\b(?:{pattern})\b", re.I)
    for p in passages:
        text = p["text"]
        match = regex.search(text)
        # Keep explicit denials such as "had no access" only for rules that
        # specifically match them. Suppress surrounding negation.
        if match and not _NEGATED.search(text[: match.start()] + " " + text[match.end() :]):
            return p
    return None


def _result(code, title, state, summary, detail, planned, *quotes):
    finding = _check("allocation", title, state, summary, detail, [planned], quotes)
    return dict(finding, code=code, role="")


def _generation(passages, plan, planned):
    predictable = _first(
        passages,
        rf"(?:{_ASSIGNED}|(?:allocation|assignment|randomi[sz]ation) was)"
        r"(?: to (?:the )?(?:two )?(?:groups|treatment arms|treatments|arms))? "
        r"(?:by|using|based on|according to) (?:their |the )?(?:alternation|(?:date|day) of (?:birth|admission)|order of admission|"
        r"(?:(?:last digit of (?:their |the )?)|(?:odd (?:or|and) even ))?(?:hospital |medical )?record numbers?)|"
        r"(?:alternately (?:assigned|allocated)|(?:assigned|allocated) alternately)|"
        r"non[- ]?randomi[sz]ed (?:controlled |clinical )?(?:trial|study)|"
        r"(?:allocation|assignment) was (?:non[- ]?random|not random)(?:i[sz]ed)?",
    )
    generated = _first(
        passages,
        rf"(?:generated|used) (?:a |the )?permuted[- ]block {_SEQUENCE}|"
        rf"computer[- ]generated (?:{_SEQUENCE}|random sequence)|"
        rf"{_SEQUENCE} was (?:computer[- ]generated|generated (?:by|using|with) (?:a )?computer)|"
        rf"(?:{_ASSIGNED}|{_SEQUENCE} was generated) (?:by|using|with) "
        r"(?:a )?(?:random[- ]number (?:generator|table)|computer[- ]generated random numbers|table of random numbers|coin toss)",
    )
    label = _first(
        passages,
        r"randomly (?:assigned|allocated)|(?<!non[- ])randomi[sz]ed (?:controlled |clinical )?(?:trial|study)",
    )
    if predictable and (plan == "RANDOMIZED" or generated or label):
        state, summary = (
            "review",
            "Check a possible conflict between the assignment rule and the randomized design.",
        )
    elif plan == "NON_RANDOMIZED" and (generated or label):
        state, summary = (
            "review",
            "The article mentions randomization despite a nonrandom allocation entry.",
        )
    elif generated or predictable:
        state, summary = (
            "documented",
            "The report describes an assignment method or a nonrandom design.",
        )
    else:
        state, summary = "unclear", "No specific sequence generation method was identified."
    return _result(
        "randomization",
        "Random sequence generation",
        state,
        summary,
        "Verify the arm, registration date, chance mechanism and any blocking or stratification. A randomized label alone cannot verify the sequence.",
        planned,
        predictable,
        generated,
        label,
    )


def _concealment(passages, plan, planned):
    gap = _first(
        passages,
        rf"(?:{_SEQUENCE}|allocation) was (?:not|never) concealed(?: from {_STAFF}| (?:before|at|during) (?:enroll?ment|recruitment)|(?=[.]?$))|"
        r"allocation concealment was (?:not used|absent)|"
        r"(?:allocation|assignment) envelopes were (?:unsealed|transparent|translucent) (?:before|at|during) (?:enroll?ment|recruitment)",
    )
    mechanism = _first(
        passages,
        rf"(?:{_SEQUENCE}|allocation) was (?:kept )?concealed(?: from {_STAFF}| until| (?:before|at|during) (?:enroll?ment|recruitment)|(?=[.]?$))|"
        r"(?:treatment )?assignments were concealed from (?:the )?(?:investigators|enrolling staff|recruiters)|"
        r"central(?:i[sz]ed)? (?:web[- ]based |telephone |computer(?:i[sz]ed)? )?(?:randomi[sz]ation|allocation)|"
        r"(?:randomi[sz]ation|allocation) was (?:performed |implemented )?centrally|"
        r"sequentially numbered,? (?:opaque,? (?:and )?sealed|sealed,? (?:and )?opaque) (?:envelopes|containers)",
    )
    if gap and (plan == "RANDOMIZED" or mechanism):
        state, summary = "review", "The report describes a possible gap in allocation concealment."
    elif gap or mechanism:
        state, summary = (
            "documented",
            "The publication addresses concealment or an allocation procedure.",
        )
    else:
        state, summary = "unclear", "No clear account of pre-assignment concealment was identified."
    return _result(
        "concealment",
        "Allocation concealment",
        state,
        summary,
        "Check whether enrollment was irreversible before the next assignment became visible. Even open-label trials can conceal upcoming allocations.",
        planned,
        gap,
        mechanism,
    )


def _implementation(passages, plan, planned):
    access = _first(
        passages,
        rf"{_STAFF} (?:had access to|saw|knew|accessed|were shown|were aware of) (?:the )?{_FUTURE}|"
        rf"{_FUTURE} was (?:visible|available|disclosed|shown) to (?:the )?{_STAFF}",
    )
    restricted = _first(
        passages,
        rf"{_STAFF} (?:had no access to|did not have access to|did not know|were unaware of) (?:the )?{_FUTURE}|"
        rf"{_FUTURE} was (?:concealed|withheld|hidden) from (?:the )?{_STAFF}",
    )
    custody = _first(
        passages,
        rf"only (?:the )?(?:research )?(?:pharmacies|pharmacists?|pharmacy) had access to (?:the )?{_FUTURE}",
    )
    if access and (plan == "RANDOMIZED" or restricted):
        state, summary = "review", "Check reported access to assignments by enrollment personnel."
    elif restricted or access:
        state, summary = (
            "documented",
            "The report describes staff access to the allocation sequence.",
        )
    else:
        state, summary = "unclear", "Recruiter access to upcoming assignments remains unclear."
    return _result(
        "implementation",
        "Enrollment staff access",
        state,
        summary,
        "Identify who generated the list, who enrolled participants and who assigned treatment. Verify timing against enrollment and assignment logs.",
        planned,
        access,
        restricted,
        custody,
    )


def checks(doc, protocol):
    design = protocol.get("designModule") or {}
    plan = (design.get("designInfo") or {}).get("allocation")
    planned = _field(_ALLOCATION, plan)
    passages = [p for p in _passages(doc, expanded=True) if not _EXCLUDE.search(p["text"])]
    return [
        _generation(passages, plan, planned),
        _concealment(passages, plan, planned),
        _implementation(passages, plan, planned),
    ]
