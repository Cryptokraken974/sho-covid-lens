"""Conservative, passage-backed trial conduct screens for one registration and report.

The design fields describe plans. Labels and enrollment totals cannot establish
what happened to a given participant, arm or outcome.
"""

import re


_DESIGN = "protocolSection.designModule."
_MASK = _DESIGN + "designInfo.maskingInfo."
_ROLES = {
    "PARTICIPANT": r"participants?|patients?|subjects?",
    "CARE_PROVIDER": r"care providers?|treating (?:clinicians?|physicians?)",
    "INVESTIGATOR": r"investigators?",
    "OUTCOMES_ASSESSOR": r"(?:outcome[s]? |endpoint )?(?:assessors?|adjudicators?)",
}
_N = r"(?:[0-9]{1,3}(?:,[0-9]{3}){1,3}|[0-9]{1,12})"
_RANDOM = r"randomi[sz](?:ation|ed)"
_ITT = r"(?:intent(?:ion)?[-‐‑ ]to[-‐‑ ]treat|ITT)"
_SET_NAMES = {
    "modified": ("modified intention to treat", rf"modified[-‐‑ ]?{_ITT}|mITT"),
    "itt": ("intention to treat", _ITT),
    "protocol": ("a per-protocol analysis", r"per[-‐‑ ]protocol (?:analys[ie]s|population|set)"),
    "treated": ("an as-treated analysis", r"as[-‐‑ ]treated (?:analys[ie]s|population|set)"),
    "complete": ("a complete-case analysis", r"complete[-‐‑ ]case (?:analys[ie]s|population|set)"),
}
_SET_PATTERN = r"\b(?:" + "|".join(f"(?P<{k}>{v[1]})" for k, v in _SET_NAMES.items()) + r")\b"
_OTHER_STUDY = r"\b(?:previous|other|prior|another|earlier|unrelated) (?:\w+[ -]){0,3}(?:trials?|studies|study)\b"
_NON_EVENT = (
    r"\b(?:would|could|may|might|will|should|planned|permitted|allowed|if|"
    r"neither|not|never|no|without|zero)\b"
)


def _quote(locator, text):
    return {"locator": locator, "text": text}


def _field(parent, value):
    if type(value) not in (str, int) or not str(value).strip():
        return None
    return _quote(parent, str(value)[:650].strip())


def _passages(doc, *, expanded=False):
    # Prefer methods, results and figure captions to summaries of other studies.
    sources = []
    for section in doc.get("sections", []):
        extra = expanded and re.search(
            r"\b(?:allocation|concealment|sequence generation|recruitment|enrolment|enrollment|"
            r"unmasking|unblinding|assessment|adjudication|procedures?|implementation)\b",
            section.get("heading", ""),
            re.I,
        )
        if extra or re.search(
            r"\b(?:methods?|results?|findings|participants?|patients?|randomi[sz]ation|"
            r"eligibility|masking|blinding|interventions?|analysis|design|figure)\b",
            section.get("heading", ""),
            re.I,
        ):
            sources.append((section["locator"], section["text"]))
    sources.extend((key, doc.get(key) or "") for key in ("abstract", "article_abstract"))
    for locator, text in sources:
        for line in re.split(r"(?<=[.!?])\s+|\n+", text):
            line = line.strip()
            if 0 < len(line) <= 650 and not re.search(_OTHER_STUDY, line, re.I):
                yield _quote(locator, line)


def _find(passages, pattern, skip=None):
    for p in passages:
        if re.search(pattern, p["text"], re.I) and not (skip and re.search(skip, p["text"], re.I)):
            return p
    return None


def _check(topic, title, state, summary, detail, registry, passages):
    quotes = []
    for p in passages:
        if p and p not in quotes:
            quotes.append(p)
    return dict(
        topic=topic,
        title=title,
        state=state,
        summary=summary,
        detail=detail,
        registry=[p for p in registry if p],
        publication=quotes,
    )


def _masking(info, passages, *, design_only=False):
    plan = info.get("masking", "")
    roles = info.get("whoMasked") or []
    registry = [_field(_MASK + "masking", plan)]
    registry.extend(_field(f"{_MASK}whoMasked[{i}]", role) for i, role in enumerate(roles))
    registry.append(_field(_MASK + "maskingDescription", info.get("maskingDescription")))
    open_label = _find(passages, r"\bopen[-‐‑ ]label\b", _NON_EVENT)
    blinded = _find(
        passages,
        r"\b(?:single|double|triple|quadruple)[-‐‑ ](?:blind|mask)(?:ed)?\b|"
        r"\b(?:blind|mask)ed[, -]+(?:(?:placebo[- ]controlled|controlled|randomi[sz]ed)[, ]+){0,3}(?:trial|study)\b",
        _NON_EVENT,
    )
    aware = _find(
        passages,
        r"\b(?:unaware|aware) of (?:the |their )?(?:assigned |treatment |group |trial-group )?"
        r"(?:trial groups?|assignments?|allocation|interventions?)\b|"
        r"\b(?:were|was|remained) (?:blinded|masked) (?:to|during)\b",
    )
    # Avoid equating a pharmacy's access, interim data review, a guess, or
    # concealment of the randomization sequence with disclosure to a masked role.
    disclosure = None
    for role, noun in _ROLES.items():
        if design_only or role not in roles:
            continue
        disclosure = _find(
            passages,
            rf"\b(?:{noun})\b (?:was|were|became) (?:accidentally |inadvertently )?"
            r"(?:unblinded|unmasked|aware of (?:the |their )?(?:assigned )?"
            r"(?:treatment|group|allocation|assignment))\b",
            _NON_EVENT
            + r"|\b(?:after|following) (?:the )?(?:database lock|study completion|final assessment)\b",
        )
        if disclosure:
            break

    if disclosure:
        state, summary = "review", "A role listed as masked has a reported disclosure or awareness."
        detail = "Check the arm, timing, reason and outcome assessed. A planned or emergency disclosure may be permitted."
    elif plan == "NONE" and open_label and not blinded:
        state, summary = "aligned", "Both sources describe an open-label design."
        detail = "Outcome adjudication and interim data access may follow different rules. Inspect those roles separately."
    elif (plan == "NONE" and blinded) or (
        plan in {"SINGLE", "DOUBLE", "TRIPLE", "QUADRUPLE"} and open_label
    ):
        state, summary = "review", "The design labels warrant a comparison of masked roles."
        detail = "Check whether the labels cover the same arm and phase. A blinded assessor can participate in an open-label trial."
    elif plan and (blinded or aware):
        state, summary = "documented", "Masking is described. Verify the roles and timing."
        detail = "Labels such as double-blind can count roles differently. Compare access to assignments by role and outcome. A label alone cannot verify masking during follow-up."
    else:
        state, summary = (
            "unclear",
            "The available descriptions do not establish masking for both sources.",
        )
        detail = "Check the protocol, dispensing procedures and who assessed each outcome. Missing details cannot show that masking failed."
    probes = [
        p
        for p in passages
        if re.search(
            r"\b(?:correctly (?:guessed|identified)|guessed their assignment)\b", p["text"], re.I
        )
    ][:2]
    if design_only:
        probes = []
    if probes:
        detail += " Correct guesses alone cannot establish unblinding."
    return _check(
        "masking",
        "Masking and access to allocation",
        state,
        summary,
        detail,
        registry,
        [open_label, blinded, disclosure, aware, *probes],
    )


def _exclusions(protocol, passages):
    eligibility = protocol.get("eligibilityModule") or {}
    path = "protocolSection.eligibilityModule."
    criteria = eligibility.get("eligibilityCriteria") or ""
    registry = [
        _field(path + "minimumAge", eligibility.get("minimumAge")),
        _field(path + "eligibilityCriteria", criteria),
    ]
    start = re.search(r"exclusion criteria", criteria, re.I)
    if start and start.start() + 180 > 650:
        registry.append(_field(path + "eligibilityCriteria", criteria[start.start() :]))
    change = _find(
        passages,
        r"\b(?:eligibility|inclusion|exclusion)(?: criteria| window)? (?:was |were )?(?:extended|changed|amended|revised|broadened)\b",
        r"\bno (?:changes? to )?(?:eligibility|inclusion|exclusion)\b",
    )
    screening = _find(
        passages,
        r"\b(?:were eligible|were ineligible|were excluded if|excluded from entry|excluded before randomi[sz]ation|inclusion criteria|eligibility criteria)\b",
    )
    entry = _find(
        passages, r"\b(?:were enrolled|we enrolled|were excluded from (?:entry|this .*? trial))\b"
    )
    removal = r"\b(?:excluded|removed|omitted|dropped)\b"
    after = rf"\b(?:(?:after|following) {_RANDOM}|post[- ]randomi[sz]ation|{_RANDOM} (?:patients|participants|subjects))\b"
    # Sensitivity analyses may deliberately omit people included in the main estimate.
    post = _find(
        passages,
        rf"{after}.{{0,150}}{removal}|{removal}.{{0,150}}{after}|"
        rf"{removal}.{{0,80}}from (?:the )?(?:primary|main|efficacy) analysis\b",
        r"\b(?:sensitivity|subgroup|exploratory|prior to|before randomi[sz]ation|"
        r"would|could|will|may|might|planned|if|no|never|not (?:excluded|removed|dropped|omitted)|zero|0 (?:patients|participants))\b",
    )
    followup = _find(
        passages, r"\b(?:did not complete|never completed|withdrew|were lost to follow[- ]up)\b"
    )
    if post:
        state, summary = "review", "The report describes exclusions relevant to the analysis."
        detail = "Verify their timing, numbers by arm and prespecification in the analysis plan. Entry criteria alone cannot explain removals after assignment."
    elif change:
        state, summary = "review", "The report describes a change in eligibility."
        detail = "Check dated amendments, the enrollment window and the affected cohort. A described change may have been authorized."
    elif screening:
        state, summary = "documented", "The publication describes entry criteria."
        detail = "Check the applicable protocol version and arm. Screening before assignment is separate from dropping randomized participants."
    elif followup:
        state, summary = "documented", "The report mentions incomplete follow-up or withdrawal."
        detail = "Verify the participant flow by arm. A missing visit does not establish exclusion from the analysis."
    else:
        state, summary = "unclear", "Exclusions cannot be resolved from these passages."
        detail = "Look for participant flow, reasons by arm and the timing of exclusions relative to randomization. A missing passage cannot rule out exclusions."
    return _check(
        "exclusions",
        "Eligibility and exclusions",
        state,
        summary,
        detail,
        registry,
        [post, change, screening, followup, entry if not screening else None],
    )


def _population(design, passages):
    enrollment = design.get("enrollmentInfo") or {}
    registry = [
        _field(_DESIGN + "enrollmentInfo." + key, enrollment.get(key)) for key in ("count", "type")
    ]
    info = design.get("designInfo") or {}
    registry.append(
        _field(
            _DESIGN + "designInfo.interventionModelDescription",
            info.get("interventionModelDescription"),
        )
    )

    method = _find(
        passages,
        _SET_PATTERN,
        r"\b(?:sensitivity|would|will|not|no|planned|secondary analys[ie]s)\b",
    )
    assigned = _find(
        passages,
        rf"\b{_N} (?:[a-z-]+ ){{0,3}}(?:patients|participants|subjects) (?:who )?(?:underwent randomi[sz]ation|were randomi[sz]ed|were randomly assigned)\b|"
        rf"\b(?:assigned|randomi[sz]ed) {_N} (?:patients|participants|subjects)\b",
    )
    arms = _find(
        passages,
        rf"\b(?:assigned|randomi[sz]ed) (?:to receive )?.{{0,90}}\b{_N} (?:patients|participants|subjects|were assigned)\b.{{0,100}}\band {_N}\b",
    )
    receipt = _find(
        passages,
        rf"\b(?:among|of) {_N} randomi[sz]ed (?:participants|patients) who (?:received|took)\b",
    )
    missing = _find(passages, r"\b(?:imputed|imputation|missing outcome data|complete[- ]case)\b")
    complete = re.compile(
        rf"\b(?:among|of) ({_N}) (?:patients|participants|subjects) (?:who )?(?:were )?randomi[sz]ed"
        rf"(?: \(.{{0,420}}?\))?, ({_N})(?: \([\d.]+%\))? completed (?:the )?primary outcome assessment\b",
        re.I,
    )
    match = next(((p, m) for p in passages if (m := complete.search(p["text"]))), None)
    if match:
        assigned, m = match
        total, observed = (int(s.replace(",", "")) for s in m.groups())
        difference = total - observed
        state = "review" if difference else "documented"
        summary = f"{observed:,} of {total:,} randomized participants completed primary assessment."
        if (
            difference > 0
            and re.search(r"\b(?:remainder|rest)\b.{0,70}\bimputed\b", assigned["text"], re.I)
            and not re.search(r"\b(?:no|never|not)\b", assigned["text"], re.I)
        ):
            detail = f"{total:,} − {observed:,} = {difference:,}. The report describes imputation for the remainder. Check its assumptions and sensitivity analyses. Imputed outcomes can remain in the analysis."
        elif difference < 0:
            detail = "The observed count exceeds the randomized count. Check transcription and whether the same populations are described."
        else:
            detail = "Check how outcomes were handled by arm. Assessment completion and inclusion in an analysis are separate counts."
    elif receipt:
        state, summary = (
            "review",
            "The reported group is qualified by receipt of treatment or placebo.",
        )
        detail = "Verify who was randomized but did not receive the intervention and which population contributed to each estimate. Check corrections before using the counts."
    elif method:
        names = {
            _SET_NAMES[m.lastgroup][0] for m in re.finditer(_SET_PATTERN, method["text"], re.I)
        }
        label = names.pop() if len(names) == 1 else "multiple analysis sets"
        state, summary = "documented", f"The authors describe {label}."
        detail = "Verify who contributed to the primary estimate, how missing data were handled and whether sensitivity analyses used a different set."
    elif missing:
        state, summary = "documented", "The report discusses missing data or imputation."
        detail = "Check observed and imputed counts and whether each outcome used a different analysis population."
    else:
        state, summary = "unclear", "The analysis population could not be established."
        detail = "Check enrollment, randomization and denominators for each endpoint in the flow diagram and analysis plan."
    if registry[0]:
        detail += " Registry enrollment can cover other cohorts or arms."
    return _check(
        "population",
        "Analysis population",
        state,
        summary,
        detail,
        registry,
        [method, receipt, assigned, arms, missing],
    )


def compare(doc: dict, protocol: dict) -> list[dict]:
    """Screen a single linked pair. The caller verifies identity and version."""
    passages = list(_passages(doc))
    design = protocol.get("designModule") or {}
    masking = (design.get("designInfo") or {}).get("maskingInfo") or {}
    return [
        _masking(masking, passages),
        _exclusions(protocol, passages),
        _population(design, passages),
    ]
