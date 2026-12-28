"""Separate reported post-assignment masking by role (CONSORT 2025, items 20a–b).

A registry identifies a plan, not actual conduct. Recognize direct declarations
only. A broad design label cannot identify who knew an assignment or when.
"""

import re

from .methods import _MASK, _check, _field, _find, _passages


# A data analyst promise can be stated in the masking description even when
# the registration has no structured category for that role.
_ROLES = {
    "patient": ("Participants", "PARTICIPANT", r"participants?|patients?|subjects?"),
    "care": (
        "Care providers",
        "CARE_PROVIDER",
        r"care providers?|caregivers?|(?:treating )?(?:clinicians?|physicians?|doctors?|nurses?)",
    ),
    "investigator": ("Investigators", "INVESTIGATOR", r"(?:site |study )?investigators?"),
    "assessor": (
        "Outcome assessors",
        "OUTCOMES_ASSESSOR",
        r"(?:(?:outcomes?|endpoint) )?(?:assessors?|adjudicators?)",
    ),
    "analyst": ("Data analysts", "DATA_ANALYST", r"(?:data )?analysts?|statisticians?"),
}
_ROLE = "(?:" + "|".join(noun for _, _, noun in _ROLES.values()) + ")"
_GROUP = rf"(?P<group>\b{_ROLE}(?:(?:, *(?:and )?| and )(?:the )?{_ROLE}){{0,6}}\b)"
_TARGET = (
    r"(?:(?:the|their) )?(?:assigned |actual )?(?:(?:trial[- ]group |treatment |group |study )?"
    r"(?:assignments?|allocations?)|trial groups?|study groups?|"
    r"(?:interventions?|treatments?)(?=[.,;]|$| (?:until|before|during|throughout|after)\b)|"
    r"which (?:drug|treatment|intervention) (?:was|they|each)\b)"
)
_OBJECT = rf"(?: to {_TARGET}|(?! (?:to|of|from|participants?|patients?)\b))"
_MASKED = rf"(?:(?:blind(?:ed)?|masked){_OBJECT}|(?:unaware|not aware) of {_TARGET})"
_EXPOSED = (
    rf"(?:(?:unblinded|unmasked|not (?:blind(?:ed)?|masked)){_OBJECT}|"
    rf"(?:aware|informed) of {_TARGET}|told (?:of )?{_TARGET})"
)
_DECLARATION = re.compile(
    rf"{_GROUP} (?:(?:were|was|remained|became) (?:kept |also |inadvertently |accidentally )?"
    rf"(?:(?P<masked>{_MASKED})|{_EXPOSED})|(?:knew|learned) {_TARGET})\b",
    re.I,
)
_REVEALED = re.compile(
    rf"\b(?:treatment |group )?(?:assignments?|allocations?) (?:was|were) "
    rf"(?:accidentally |inadvertently )?(?:disclosed|revealed) to (?:the )?{_GROUP}",
    re.I,
)
_PROMISE = re.compile(
    rf"{_GROUP} (?:will (?:remain|be)|are|is|remain|were|was) (?:kept )?{_MASKED}\b", re.I
)
# Suppress claims whose attribution, polarity or object cannot be established.
_UNCERTAIN = re.compile(
    r"\b(?:whether|if|unless|hypothetical|would|could|may|might|should|will|permitted|"
    r"allowed|planned|intended|neither|nor|never|no|none|zero|0|without|guess\w*|"
    r"believ\w*|suspect\w*|assum\w*|appear(?:ed|s|ing)?|presum\w*|seem\w*|unclear|uncertain|"
    r"(?:before|until|prior to) (?:randomi[sz]ation|assignment|enrolment|enrollment)|"
    r"allocation sequence|randomi[sz]ation (?:list|sequence|schedule)|other arms?|pilot trial)\b",
    re.I,
)
_LATE = re.compile(
    r"\b(?:after|following|once) (?:the )?(?:data(?:base)? (?:was |were )?lock(?:ed)?|"
    r"(?:final|last|primary outcome) assessment|(?:trial|study) completion|"
    r"(?:all )?outcomes? (?:had been |were |was )assessed|"
    r"completion of (?:the )?(?:trial|study|follow.up|final assessment|primary assessment)|"
    r"(?:trial|study) (?:had )?ended)\b",
    re.I,
)
_EXCEPTION = re.compile(
    r"\b(?:emergenc\w*|rescue|for safety|medical necessity|serious adverse event|"
    r"monitoring (?:committee|board)|interim analysis|DSMB|DMC)\b",
    re.I,
)
_EARLY = re.compile(
    r"\b(?:before|prior to|during) (?:the )?(?:first |final |primary |outcome |endpoint |"
    r"clinical |primary outcome )?(?:assessment|evaluation|scoring|adjudication|"
    r"follow.up|treatment|database lock|data lock|completion of the trial)\b",
    re.I,
)


# A physician can be an endpoint reviewer without being the treating clinician.
_ADJUDICATOR = re.compile(
    rf"\b(?:physicians?|doctors?|clinicians?|reviewers?) who (?:were|was) {_MASKED} "
    r"(?:reviewed|adjudicated|evaluated|assessed) .{0,180}\b(?:outcomes?|events?|endpoints?|case definition)\b",
    re.I,
)


def _events(passages):
    for p in passages:
        for clause in re.split(r";|,\s+(?:whereas|but)\s+", p["text"], flags=re.I):
            reviewer = _ADJUDICATOR.search(clause)
            if reviewer and not _UNCERTAIN.search(clause[: reviewer.start()]):
                yield "outcome assessors", "masked", p
            if _UNCERTAIN.search(clause):
                continue
            for pattern in (_DECLARATION, _REVEALED):
                for match in pattern.finditer(clause):
                    if re.search(r"\bnot\b", clause[: match.start()], re.I):
                        continue
                    if match.groupdict().get("masked"):
                        state = "masked"
                    elif _EXCEPTION.search(clause):
                        state = "exception"
                    elif _LATE.search(clause) and not _EARLY.search(clause):
                        state = "late"
                    else:
                        state = "early" if _EARLY.search(clause) else "access"
                    yield match["group"], state, p


def _includes(group, noun):
    return re.search(rf"\b(?:{noun})\b", group, re.I)


def _role_check(key, planned, events, registry, open_label):
    label, _, noun = _ROLES[key]
    hits = {}
    for group, state, p in events:
        if _includes(group, noun):
            hits.setdefault(state, p)
    access = hits.get("early") or hits.get("access")
    evidence = [access, hits.get("masked"), hits.get("late"), hits.get("exception")]
    if access:
        state = "review" if planned or "masked" in hits else "documented"
        summary = (
            "The article describes access for a role listed as masked."
            if planned
            else "The article describes access for this role."
        )
        if "masked" in hits:
            summary += " A masking statement also appears."
        detail = (
            "Check the reported timing against the affected assessment or data lock."
            if "early" in hits
            else "Timing relative to the affected outcome is unresolved."
        )
        detail += " Verify the arm, reason, authorization and any impact on the outcome."
    elif "late" in hits or "exception" in hits:
        state = "documented"
        summary = (
            "A disclosure is described in an emergency, safety or monitoring context."
            if "exception" in hits
            else "The report describes access after an assessment or trial milestone."
        )
        detail = (
            "Check permitted exceptions, who received the code and which outcomes remained pending."
        )
    elif "masked" in hits:
        state = "aligned" if planned else "documented"
        summary = (
            "Both sources describe masking for this role."
            if planned
            else "The article describes masking for this role."
        )
        detail = "A description cannot verify masking throughout follow-up. Check the relevant arm and outcome."
    elif open_label and not planned:
        state = "unclear"
        summary = "The open-label registration does not require masking for this role."
        detail = "Check any separate instructions for this role. The report alone does not establish access."
    else:
        state = "unclear"
        summary = (
            "The registry specifies masking for this role. Actual access is unclear."
            if planned
            else "Role-specific masking could not be established."
        )
        detail = "Check who could see assignments and when. A trial label alone cannot resolve this role."
    if key == "assessor":
        detail += (
            " Check who judged each endpoint, including participants for self-reported outcomes."
        )
    return dict(_finding(key, label, state, summary, detail, registry, evidence), listed=planned)


def _finding(key, title, state, summary, detail, registry, evidence):
    result = _check("masking", title, state, summary, detail, registry, evidence)
    return dict(result, code="mask-" + key, role=title if key in _ROLES else "")


def _method(passages, registry, patient):
    different = _find(
        passages,
        r"\b(?:placebo|tablets?|capsules?)\b.{0,80}\b(?:visibly different|"
        r"distinguishable (?:by|from)|(?:differed|not identical) in "
        r"(?:appearance|taste|colou?r|smell|shape))\b",
        _UNCERTAIN.pattern + r"|\bnot\b(?! identical in\b)",
    )
    similar = _find(
        passages,
        r"\b(?:double[- ]dummy|(?:matching|identical|matched) placebo|"
        r"(?:placebo|tablets?|capsules?)\b.{0,80}\b(?:identical|similar|matched|indistinguishable) "
        r"(?:in|for) (?:appearance|taste|colou?r|smell|shape))\b",
        r"\b(?:not|no|without|planned|would|could|will|if)\b",
    )
    if different:
        state = "review" if patient else "documented"
        summary = "The article describes a potentially noticeable intervention difference."
    elif similar:
        state, summary = "documented", "A matching procedure is described."
    else:
        state, summary = "unclear", "No clear matching procedure was identified."
    return _finding(
        "method",
        "Intervention similarity",
        state,
        summary,
        "Check appearance, taste, packaging and recognizable effects. A difference alone cannot establish unblinding. Matching may be inapplicable to an open-label comparison.",
        registry,
        [different, similar],
    )


def _assessment(passages, registry, patient):
    # A participant's belief about treatment can influence reporting even if nobody
    # ever disclosed a code. Preserve both the survey and its qualifications.
    assessment = _find(
        passages,
        r"\b(?:masking|blinding) (?:index|questionnaire|assessment|success)|"
        r"\b(?:assessed|evaluated|measured) (?:how well |the success of )?(?:the )?(?:masking|blinding)\b",
    )
    guesses = [
        p
        for p in passages
        if re.search(
            r"\b(?:guessed|correctly identified|believed) (?:that (?:they|he|she) received|"
            r"(?:their |the )?(?:treatment|group|assignment|allocation|intervention))\b",
            p["text"],
            re.I,
        )
    ]
    cue = _find(
        passages,
        r"\b(?:side effects?|adverse (?:effects?|events?))\b.{0,100}"
        r"\b(?:more likely|times as likely|associated with) (?:to |with )?(?:believ\w*|guess\w*|identify\w*)"
        r".{0,60}\b(?:received|treatment|allocation|assignment|intervention)\b",
        r"\b(?:if|no|never|not (?:more|associated)|might|should|could|may|would|hypothe\w+)\b",
    )
    evidence = [cue, assessment, *guesses[:3]]
    if cue and patient:
        state = "review"
        summary = (
            "Side effects may have influenced which treatment participants believed they received."
        )
    elif any(evidence):
        state = "documented"
        summary = "The paper discusses assessment of masking or participants’ guesses."
    else:
        state = "unclear"
        summary = "No assessment of treatment guesses was identified."
    return _finding(
        "assessment",
        "Treatment guesses",
        state,
        summary,
        "Compare guesses, uncertainty and survey response by arm. Check when beliefs were measured relative to self-reported outcomes. Guesses cannot establish disclosure, intent or a biased result.",
        registry,
        evidence,
    )


def _release(passages, registry, planned):
    broken = _find(
        passages,
        r"\b(?:blind|blinding|(?:treatment |allocation |randomi[sz]ation )codes?) "
        r"(?:was|were) (?:inadvertently |accidentally )?(?:broken|revealed|opened)\b",
        _UNCERTAIN.pattern + r"|\bnot\b",
    )
    process = _find(
        passages,
        r"\b(?:emergency un(?:blinding|masking)|code[- ]break(?:ing)?|"
        r"unblinded pharmacists?|pharmacists? (?:was|were) un(?:blinded|masked)|"
        r"unblinded interim|correctly guessed)\b",
    )
    if broken:
        state = (
            "review"
            if (planned and _EARLY.search(broken["text"]) and not _EXCEPTION.search(broken["text"]))
            else "documented"
        )
        summary = "The report describes a code release or loss of masking."
    elif process:
        state, summary = "documented", "A masking safeguard, exception or assessment is mentioned."
    else:
        state, summary = "unclear", "Code release and exceptions could not be established."
    return _finding(
        "release",
        "Code release and exceptions",
        state,
        summary,
        "Check disclosure logs, timing, recipients and the reason. Pharmacy or monitoring access, an emergency rule or correct guesses alone do not show a breach.",
        registry,
        [broken, process],
    )


def checks(doc, protocol):
    """Return eight source-addressed checks for a selected publication and registry edition."""
    info = ((protocol.get("designModule") or {}).get("designInfo") or {}).get("maskingInfo") or {}
    roles = info.get("whoMasked") or []
    mode = info.get("masking")
    desc = _field(_MASK + "maskingDescription", info.get("maskingDescription"))
    registry = [_field(_MASK + "masking", mode), desc]
    registry.extend(_field(f"{_MASK}whoMasked[{i}]", role) for i, role in enumerate(roles))
    promises = [
        match["group"]
        for clause in re.split(r"[.;\n]", desc["text"] if desc else "")
        for match in _PROMISE.finditer(clause)
        if not re.search(
            r"\b(?:no|not|none|never|neither|if|unless|whether|except)\b",
            clause[: match.start()],
            re.I,
        )
    ]
    passages = list(_passages(doc, expanded=True))
    events = list(_events(passages))
    planned = {
        key: role in roles or any(_includes(group, noun) for group in promises)
        for key, (_, role, noun) in _ROLES.items()
    }
    return [
        *(
            _role_check(key, plan, events, registry, mode == "NONE")
            for key, plan in planned.items()
        ),
        _method(passages, registry, planned["patient"]),
        _assessment(passages, registry, planned["patient"]),
        _release(
            passages,
            registry,
            any(planned.values()) or mode in ("SINGLE", "DOUBLE", "TRIPLE", "QUADRUPLE"),
        ),
    ]
