"""Card comparison after the official requirement search (midterm-2 feedback 1-3, AC5, AC28).

Reports are written like the checked report shown on screen: one fact per line with its official link.
The universities and values are examples for the test, not real requirements.
"""

from admission.requirement_compare import compare, matched_conditions, read_minimums

REPORT = """## Academic requirements
- Bachelor's degree with a minimum GPA of 3.0/4.0 (🔗 [grad.example.edu/admissions](https://grad.example.edu/admissions))
## English / language requirements
- IELTS 6.5 overall with no band below 6.0 (🔗 [grad.example.edu/english](https://grad.example.edu/english))
- TOEFL iBT 90 with at least 22 in writing (🔗 [grad.example.edu/english](https://grad.example.edu/english))
## Application deadlines
- Fall 2027 application deadline: January 15, 2027 (🔗 [cs.example.edu/apply](https://cs.example.edu/apply))
"""

CONTEXT = {"gradingSystem": "gpa", "academicScore": 3.5, "maximumScore": 4.0,
           "languageTestType": "IELTS", "languageTestScore": 7.0}


def test_reads_minimums_with_their_links():
    found = read_minimums(REPORT)
    assert found["academic"] == {"minimum": 3.0, "scale": 4.0, "url": "https://grad.example.edu/admissions"}
    assert [(x["test"], x["minimum"]) for x in found["language"]] == [("IELTS", 6.5), ("TOEFL", 90.0)]
    assert "January 15, 2027" in found["deadline"]["text"]


def test_met_and_not_met_only_when_comparable():
    rows, missing = compare(read_minimums(REPORT), CONTEXT)
    by = {(r["item"], r.get("test")): r for r in rows}
    assert by[("academic", None)]["status"] == "met"
    assert by[("language", "IELTS")]["status"] == "met"
    assert by[("language", "TOEFL")]["status"] == "value"      # applicant took IELTS, not TOEFL
    assert by[("deadline", None)]["status"] == "value"
    assert missing == []

    rows, _ = compare(read_minimums(REPORT), {**CONTEXT, "languageTestScore": 6.0})
    assert next(r for r in rows if r.get("test") == "IELTS")["status"] == "unmet"


def test_different_grade_scale_is_never_judged():
    rows, _ = compare(read_minimums(REPORT), {**CONTEXT, "maximumScore": 4.5, "academicScore": 3.9})
    academic = next(r for r in rows if r["item"] == "academic")
    assert academic["status"] == "value" and academic["yours"] is None


def test_items_not_found_are_listed_not_failed():
    report = "## English\n- IELTS 7.0 overall (🔗 [x.example.edu/en](https://x.example.edu/en))\n"
    rows, missing = compare(read_minimums(report), CONTEXT)
    assert missing == ["academic", "deadline"]
    assert all(r["status"] != "unmet" for r in rows if r["item"] != "language")


def test_lines_without_a_link_and_korean_reports():
    assert read_minimums("- IELTS 6.5 overall\n")["language"] == []       # removed facts have no link
    korean = "- 평점 4.5 만점에 3.0 이상 (🔗 [grad.example.ac.kr/a](https://grad.example.ac.kr/a))\n" \
             "- TOPIK 3급 이상 (🔗 [grad.example.ac.kr/b](https://grad.example.ac.kr/b))\n"
    found = read_minimums(korean)
    assert (found["academic"]["minimum"], found["academic"]["scale"]) == (3.0, 4.5)
    assert found["language"][0]["test"] == "TOPIK" and found["language"][0]["minimum"] == 3.0


def test_matched_conditions_are_what_was_filtered():
    program = {"country": "US", "degreeLevel": "master", "engineeringFields": ["computing", "electrical_electronic"],
               "budgetFit": "within", "admissionTier": "match"}
    out = matched_conditions(program, {"preferredCountries": ["US"], "applicantType": "master",
                                       "engineeringFields": ["computing"], "academicScore": 3.5})
    assert out == {"country": "US", "degree": "master", "fields": ["computing"], "budget": True, "grade_used": True}
    assert matched_conditions(program, {})["grade_used"] is False


# Shape of a real report (University of Washington PMP, deployed app 2026-12-02): GPA written as
# "3.0 GPA (on a 4 point scale)", the deadline line has no word "deadline", TOEFL listed before IELTS.
UW_LIKE = """## Academic requirements
- Applicants must have earned at least a 3.0 GPA (on a 4 point scale) for credits earned (🔗 [cs.example.edu/eligibility](https://cs.example.edu/eligibility)).
## English / language requirements
- TOEFL iBT 92 or higher (🔗 [cs.example.edu/how-to-apply](https://cs.example.edu/how-to-apply)).
- IELTS 7.0 or higher (🔗 [cs.example.edu/how-to-apply](https://cs.example.edu/how-to-apply)).
## Application deadlines
- Autumn quarter intake: July 1 (🔗 [cs.example.edu/how-to-apply](https://cs.example.edu/how-to-apply))
"""


def test_point_scale_wording_deadline_section_and_compared_rows_first():
    context = {**CONTEXT, "languageTestScore": 7.5}
    found = read_minimums(UW_LIKE)
    assert (found["academic"]["minimum"], found["academic"]["scale"]) == (3.0, 4.0)
    assert "July 1" in found["deadline"]["text"]
    rows, missing = compare(found, context)
    assert missing == []
    assert [(r["item"], r.get("test"), r["status"]) for r in rows] == [
        ("academic", None, "met"), ("language", "IELTS", "met"), ("language", "TOEFL", "value"),
        ("deadline", None, "value")]
