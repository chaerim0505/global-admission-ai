"""Compare the applicant with requirements found on official pages (card, after the 🔎 search).

The catalogue has no minimum GPA, language score or deadline for any programme, so these are read
from the report of the official requirement search. Only lines that survived keep_supported_facts
are used: each has an official link whose page states the value (AC28). Nothing is guessed:

- a value that cannot be compared (different grade scale, another test, no score entered) is shown
  as the value and its link only, never as met or not met (AC5);
- an item not found is listed as "not found on the official pages", never as not met.
"""

from __future__ import annotations

import re

LINK = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)\)")
BARE = re.compile(r"https?://[^\s)\]>]+")
NUMBER = r"\d{1,3}(?:\.\d{1,2})?"

# test name in the report -> (form value in RequestContext.languageTestType, lowest, highest plausible score)
TESTS = {
    "IELTS": ("IELTS", 4.0, 9.0),
    "TOEFL": ("TOEFL_iBT", 30.0, 120.0),
    "Duolingo": ("Duolingo", 60.0, 160.0),
    "TOPIK": ("TOPIK", 1.0, 6.0),
}
GPA_WORDS = re.compile(r"\bgpa\b|grade point|cgpa|평점|학점", re.I)
DEADLINE_WORDS = re.compile(r"deadline|closing date|apply by|마감", re.I)
SCALES = (4.0, 4.3, 4.5, 5.0, 10.0, 100.0)


def _link(line: str) -> str | None:
    match = LINK.search(line)
    if match:
        return match.group(2)
    match = BARE.search(line)
    return match.group(0) if match else None


def _text(line: str) -> str:
    text = LINK.sub(lambda m: "", line)
    text = BARE.sub("", text)
    text = re.sub(r"[🔗·()\s]+$", "", text.strip().lstrip("-*• ").strip())
    return re.sub(r"\s{2,}", " ", text)


def _gpa(line: str) -> tuple[float, float] | None:
    # "3.0 GPA (on a 4 point scale)", "minimum GPA of 3.0 on a 4.0 scale"
    for low, high in re.findall(rf"({NUMBER})[^0-9/]{{0,40}}?on an? ({NUMBER})[- ]?(?:point|pt)?\s*scale", line, re.I):
        minimum, scale = float(low), float(high)
        if scale in SCALES and 0 < minimum < scale:
            return minimum, scale
    for low, high in re.findall(rf"({NUMBER})\s*(?:/|out of|만점에?\s*|of)\s*({NUMBER})", line):
        minimum, scale = float(low), float(high)
        if scale in SCALES and 0 < minimum < scale:
            return minimum, scale
    for high, low in re.findall(rf"({NUMBER})\s*만점에?\s*({NUMBER})", line):  # "4.5 만점에 3.0"
        minimum, scale = float(low), float(high)
        if scale in SCALES and 0 < minimum < scale:
            return minimum, scale
    return None


def _language(line: str) -> list[tuple[str, float]]:
    found = []
    for name, (_, low, high) in TESTS.items():
        start = line.lower().find(name.lower())
        if start < 0:
            continue
        nearby = line[start:start + 120]
        nearby = re.split(r"\b(?:IELTS|TOEFL|Duolingo|TOPIK)\b", nearby[len(name):], flags=re.I)[0]
        scores = [float(n) for n in re.findall(rf"(?<![\d.]){NUMBER}(?![\d])", nearby) if low <= float(n) <= high]
        if scores:  # sub-scores ("no band below 6.0") are lower than the overall minimum
            found.append((name, max(scores)))
    return found


def read_minimums(report: str) -> dict:
    """Minimum GPA, language scores and deadline written in the checked report, each with its link."""
    found: dict = {"academic": None, "language": [], "deadline": None}
    deadline_section = False
    for line in (report or "").splitlines():
        if line.lstrip().startswith("#"):
            deadline_section = bool(DEADLINE_WORDS.search(line))  # "## Application deadlines"
            continue
        if not line.strip():
            continue
        url = _link(line)
        if not url:
            continue
        if found["academic"] is None and GPA_WORDS.search(line):
            gpa = _gpa(line)
            if gpa:
                found["academic"] = {"minimum": gpa[0], "scale": gpa[1], "url": url}
        for name, score in _language(line):
            if not any(item["test"] == name for item in found["language"]):
                found["language"].append({"test": name, "minimum": score, "url": url})
        if (found["deadline"] is None and (deadline_section or DEADLINE_WORDS.search(_text(line)))
                and re.search(r"\d", _text(line))):
            found["deadline"] = {"text": _text(line)[:120], "url": url}
    return found


def compare(found: dict, context: dict) -> tuple[list[dict], list[str]]:
    """Rows to show and the items that were not found on the official pages.

    status: met | unmet | value (shown without a verdict).
    """
    rows: list[dict] = []
    missing: list[str] = []

    academic = found.get("academic")
    if academic:
        score, maximum = context.get("academicScore"), context.get("maximumScore")
        comparable = (context.get("gradingSystem") == "gpa" and score is not None and maximum
                      and abs(float(maximum) - academic["scale"]) < 0.001)
        status = ("met" if float(score) >= academic["minimum"] else "unmet") if comparable else "value"
        rows.append({"item": "academic", "status": status, "minimum": academic["minimum"],
                     "scale": academic["scale"], "yours": score if comparable else None, "url": academic["url"]})
    else:
        missing.append("academic")

    tests = found.get("language") or []
    if tests:
        mine, my_score = context.get("languageTestType"), context.get("languageTestScore")
        for item in tests:
            same = mine and TESTS[item["test"]][0] == mine and my_score is not None
            status = ("met" if float(my_score) >= item["minimum"] else "unmet") if same else "value"
            rows.append({"item": "language", "status": status, "test": item["test"], "minimum": item["minimum"],
                         "yours": my_score if same else None, "url": item["url"]})
    else:
        missing.append("language")

    # compared rows first, then values shown without a verdict, the deadline last
    rows.sort(key=lambda row: (row["item"] == "deadline", row["status"] == "value"))
    if found.get("deadline"):
        rows.append({"item": "deadline", "status": "value", "text": found["deadline"]["text"],
                     "url": found["deadline"]["url"]})
    else:
        missing.append("deadline")
    return rows, missing


def matched_conditions(program: dict, context: dict) -> dict:
    """Conditions the recommendation actually filtered on, for the card's green badges."""
    wanted = set(context.get("engineeringFields") or [])
    fields = [f for f in program.get("engineeringFields") or [] if f in wanted]
    return {
        "country": program.get("country") if context.get("preferredCountries") else None,
        "degree": program.get("degreeLevel") if context.get("applicantType") else None,
        "fields": fields,
        "budget": program.get("budgetFit") == "within",
        "grade_used": context.get("academicScore") is not None and program.get("admissionTier") not in (None, "unknown"),
    }
