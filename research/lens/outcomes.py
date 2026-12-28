"""Conservative screening of explicitly labelled endpoints against one registry version.

The evidence consists of exact publication substrings and raw registration fields.
A shared endpoint family is only a candidate. Role, scope and day must be checked
separately. Never impute an elapsed day by subtracting one from a study day.
"""

from dataclasses import dataclass
import re


_DECLARATION = re.compile(
    r"\b(primary|secondary) (?:efficacy )?(?:outcomes?|end[ -]?points?)(?: measures?)?"
    r"(?:\s*[:–—]\s*|\s+(?:was|is|were|are|included?|including|consisted of)\s+|,\s+including\s+)",
    re.I,
)
_DAY = re.compile(r"\b(?:(study )?day (\d{1,4})|(\d{1,4}) days?)\b")
_ORIGIN = re.compile(
    r"\b(?:after|post|from|following|since) (randomization|enrollment|admission|discharge|symptom onset|treatment initiation)\b"
)


def _norm(text):
    return " ".join(
        re.sub("[-‐‑–—]", " ", text.lower())
        .replace("randomisation", "randomization")
        .replace("enrolment", "enrollment")
        .split()
    )


def _family(text):
    # The death category of an ordinal scale is not a standalone mortality outcome.
    text = text.partition("(with subsidiary analys")[0]
    if re.search(
        r"\b(?:composite|combined|either death|death or|or death|mortality or|or mortality|mortality and|death and)\b",
        text,
    ):
        return None
    if re.search(
        r"\b(?:clinical status|ordinal (?:outcomes? )?scale|covid outcomes? scale)\b", text
    ):
        return "clinical status"
    if re.search(r"\b(?:mortality|death|deaths)\b", text):
        if re.search(
            r"\b(?:hospitali[sz]ation|ventilation|ecmo|cardiovascular|in hospital|cause specific|related (?:death|mortality)|death due to|covid ?19 mortality|free of death|time to death)\b",
            text,
        ):
            return None
        return "mortality"
    if "time to sustained recovery" in text:
        return "time to sustained recovery"
    if re.search(r"\b(?:hospitali[sz]ations?|hospital admission)\b", text):
        if re.search(r"\b(?:duration|length|time to|recurrent|readmission|and|or)\b", text):
            return None
        return "hospitalization"
    if (
        re.search(r"\b(?:covid ?19|sars cov 2)\b", text)
        and re.search(
            r"\b(?:active|incidence|compatible|confirmed|symptomatic|development)\b", text
        )
        and not re.search(r"\b(?:severity|severe)\b", text)
    ):
        return "COVID-19 illness"
    return None


@dataclass(frozen=True)
class Endpoint:
    role: str
    family: str | None
    day: int | None
    origin: str
    evidence: list[dict]
    wording: str


def _endpoint(role, measure, frame, evidence):
    wording = _norm(measure)
    text = wording + " " + _norm(frame)
    days = set()
    study = set()
    for match in _DAY.finditer(text):
        (study if match[1] else days).add(int(match[2] or match[3]))
    origins = set(_ORIGIN.findall(text))
    origin = next(iter(origins), "") if len(origins) == 1 else ""
    if study and not days:
        days, origin = study, "study day"
    elif study and (
        not origin or len(study) != 1 or len(days) != 1 or not 0 <= min(study) - min(days) <= 1
    ):
        # A conflicting day and follow-up window cannot be reconciled automatically.
        days.clear()
    if len(origins) > 1 or re.search(
        r"\b(?:hours?|weeks?|months?|years?|approximately)\b|\d+[.,]\d+ days?|\d+ (?:(?:to|and|or) )?\d+ days?",
        text,
    ):
        days.clear()
    family = _family(wording)
    if (
        family == "time to sustained recovery"
        and not frame
        and not re.search(r"\b(?:within|through|by|up to)\b", wording)
    ):
        # A required symptom-free period describes recovery itself, not follow-up.
        days.clear()
    day = next(iter(days)) if len(days) == 1 else None
    return Endpoint(role, family, day, origin, evidence, wording)


def _registered(protocol):
    module = protocol.get("outcomesModule") or {}
    for role in ("primary", "secondary", "other"):
        key = role + "Outcomes"
        for index, row in enumerate(module.get(key) or []):
            measure = row.get("measure") or ""
            frame = row.get("timeFrame") or ""
            if not isinstance(measure, str) or not isinstance(frame, str):
                raise ValueError("Invalid registry outcome wording.")
            if not measure:
                continue
            locator = f"protocolSection.outcomesModule.{key}[{index}]"
            evidence = [
                {"locator": locator + "." + name, "text": v}
                for name, v in (("measure", measure), ("timeFrame", frame))
                if v
            ]
            yield _endpoint(role, measure, frame, evidence)


def _published(doc):
    # Prefer the article's outcome definition over summaries or result statements.
    passages = [
        (s["locator"], s["text"])
        for s in doc.get("sections", [])
        if re.search(r"\b(?:outcomes?|end[ -]?points?|methods)\b", s["heading"], re.I)
    ]
    passages.extend((name, doc.get(name, "")) for name in ("article_abstract", "abstract"))
    for locator, text in passages:
        for sentence in re.split(
            r"(?<=[.!?;])\s+|\n+|,? (?:and|whereas|while) (?=(?:the )?(?:primary|secondary) )",
            text,
            flags=re.I,
        ):
            if len(sentence) > 1000:
                continue
            match = _DECLARATION.search(sentence)
            if not match:
                continue
            if re.search(
                r"\b(?:previous|earlier|another|other) (?:trials?|studies|study)\b|\b(?:original|initial|planned|former) $",
                sentence[: match.start()],
                re.I,
            ):
                continue
            role = match[1].lower()
            measure = sentence[match.end() :].split(";")[0]
            if re.match(
                r"(?:analy[sz]ed|reported|changed|originally|not |assessed using|measured using)",
                measure,
                re.I,
            ):
                continue
            evidence = [{"locator": locator, "text": sentence.strip()}]
            yield _endpoint(role, measure, "", evidence)


def _comparable(outcome, publication):
    # Disease-specific branches of a platform can use identical time points.
    for scope in ("influenza", "community acquired pneumonia"):
        if scope in outcome.wording and scope not in publication.wording:
            return False
    return outcome.family and outcome.family == publication.family


def _check(pub, registered, role):
    title = f"{role.title()} outcome"
    if pub and pub.family:
        title += " · " + pub.family
    primary = [r for r in registered if r.role == "primary"]

    def result(state, summary, detail, refs):
        return {
            "topic": "outcome",
            "title": title,
            "state": state,
            "summary": summary,
            "detail": detail,
            "publication": pub.evidence if pub else [],
            "registry": [ref for item in refs[:3] for ref in item.evidence],
        }

    if not pub or not pub.family:
        return result(
            "unclear",
            "No single supported primary endpoint could be identified.",
            "Read the outcome definitions in the paper. A missing or composite endpoint needs manual comparison.",
            primary,
        )
    if not primary:
        return result(
            "unclear",
            "No registered primary measure was available.",
            "Verify the registration and its outcome fields before comparing roles.",
            registered,
        )
    candidates = [r for r in registered if _comparable(r, pub)]
    if not candidates:
        if any("appendix" in r.wording for r in primary):
            message = "The registration points to separate appendices."
            detail = "Find the intervention-specific registration and verify its population and endpoint."
        elif any(pub.family == r.family for r in primary):
            message = "The registry names a disease-specific branch that needs verification."
            detail = "Match the trial branch and registration date before comparing outcomes."
        elif len(primary) == 1 and primary[0].family and role == "primary":
            return result(
                "review",
                "The primary measures describe different outcomes.",
                "Verify the population, treatment comparison and dated amendments before interpreting this difference.",
                primary,
            )
        else:
            message = "No unambiguous registered counterpart was identified."
            detail = "Inspect the trial branch, wording and registered outcomes. Missing matches do not establish an omitted endpoint."
        return result("unclear", message, detail, primary)

    same_day = [r for r in candidates if pub.day and r.day == pub.day]
    selected = same_day or candidates
    if same_day:
        # Missing timing in the declared role cannot establish a change of role.
        selected.extend(r for r in candidates if r.day is None and r.role == role)
    if pub.family == "COVID-19 illness":
        # A broad disease label can connect multiple definitions to one publication.
        # Compare the declared role only. Never infer promotion from disease words.
        same_role = [r for r in selected if r.role == role]
        if len(same_role) == 1:
            selected = same_role
        else:
            return result(
                "unclear",
                "Several illness definitions may be relevant.",
                "Match the case definition and population before comparing the role.",
                selected,
            )
    if len(selected) != 1:
        return result(
            "unclear",
            "Several registered measures could correspond to this endpoint.",
            "Check the population, definition and assessment window of each candidate.",
            selected,
        )
    reg = selected[0]
    if (
        not reg.day
        or not pub.day
        or ("study day" in (reg.origin, pub.origin) and reg.origin != pub.origin)
    ):
        return result(
            "unclear",
            "The time windows cannot be directly compared.",
            "Verify follow-up and the day-counting convention. A study day need not equal elapsed days after randomization.",
            selected,
        )
    if reg.origin and pub.origin and reg.origin != pub.origin:
        return result(
            "review",
            "The stated time origins differ.",
            f"Registered from {reg.origin}, reported from {pub.origin}. Verify whether these events coincided.",
            selected,
        )
    if reg.day != pub.day:
        return result(
            "review",
            f"Registered at {reg.day} days, reported at {pub.day} days.",
            "Verify the time origin, population and any dated amendments before interpreting the difference.",
            selected,
        )
    if reg.role != role:
        return result(
            "review",
            f"Registered as {reg.role}, reported as {role}.",
            "Confirm the same analysis and trial arm, then inspect prior versions and amendments. This comparison alone cannot establish when or why a role changed.",
            selected,
        )
    if pub.family == "COVID-19 illness":
        if (
            "active" in reg.wording
            and re.search(r"\b(?:at|on) day\b", reg.wording)
            and "incidence" in pub.wording
            and re.search(r"\b(?:within|during|through|over)\b", pub.wording)
        ):
            return result(
                "review",
                f"Active illness at day {pub.day} versus incidence over {pub.day} days.",
                "Verify the population, testing requirements and symptom criteria. Illness at a visit and any illness during follow-up may count different participants.",
                selected,
            )
        return result(
            "unclear",
            f"Compare the case definitions at {pub.day} days.",
            "Timing alone cannot establish that the criteria for infection or illness coincide.",
            selected,
        )
    day = f"study day {pub.day}" if reg.origin == "study day" else f"{pub.day} days"
    detail = "Only the endpoint family, role and day were compared. Check the exact definition, population and time origin."
    if "study day" in reg.wording and reg.origin == "randomization":
        detail = f"The registry explicitly gives {day} after randomization for this study day. Verify the precise outcome definition and population."
    return result(
        "aligned", f"Both records describe {pub.family} as {role} at {day}.", detail, selected
    )


def compare(doc: dict, protocol: dict) -> list[dict]:
    """Screen the primary measure and any single, explicitly named secondary measures."""
    registered = list(_registered(protocol))
    published = list(_published(doc))
    primary = [p for p in published if p.role == "primary"]
    specific = [p for p in primary if p.family and p.day]
    chosen = next(iter(specific or primary), None)
    distinct = {(p.family, p.day) for p in specific}
    if len(distinct) > 1:
        check = _check(None, registered, "primary")
        check.update(
            summary="Multiple primary definitions or time points were found.",
            detail="Inspect co-primary outcomes, amendments and the exact population before assigning a single comparison.",
            publication=[p.evidence[0] for p in specific[:4]],
        )
    else:
        check = _check(chosen, registered, "primary")
    checks = [check]
    seen = set()
    for pub in published:
        if pub.role != "secondary" or not pub.family or not pub.day:
            continue
        key = (pub.family, pub.day)
        if key not in seen and any(_comparable(r, pub) for r in registered):
            seen.add(key)
            checks.append(_check(pub, registered, "secondary"))
            if len(checks) >= 5:
                break
    return checks
