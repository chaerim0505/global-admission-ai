"""README 3절 「테스트용 핵심 시나리오」와 4.1절 「실제 결과 예시」가 현재 데이터와 맞는지 검사한다.

README에 적은 결과가 데이터 변경으로 틀려지면 이 테스트가 실패한다(중간평가 2 피드백 1-3).
웹 보충은 넣지 않는다(카탈로그만으로 나오는 결과).
"""

import pytest

from admission import recommend_v2 as rv

CATALOGUE = rv.load_catalogue()
KR_COMPUTING = {"preferredCountries": ["KR"], "applicantType": "master", "engineeringFields": ["computing"],
                "gradingSystem": "gpa", "maximumScore": 4.5}


def _pairs(context):
    out = rv.recommend(context, CATALOGUE)
    return [(r["universityName"], r["admissionTier"]) for r in out["results"]], out


@pytest.mark.parametrize("score, expected", [
    (3.5, [("인하대학교", "match"), ("중앙대학교", "match"), ("경북대학교", "match"),
           ("울산과학기술원", "reach"), ("국립부경대학교", "safety")]),
    (4.4, [("한국과학기술원", "match"), ("성균관대학교", "match"), ("서울대학교", "match"),
           ("연세대학교", "match"), ("영남대학교", "safety")]),
])
def test_example_1_korea_master_computing_changes_with_grade(score, expected):
    pairs, out = _pairs({**KR_COMPUTING, "academicScore": score})
    assert pairs == expected
    assert out["shortfallReason"] is None


def test_example_2_netherlands_mechanical_has_only_four():
    pairs, out = _pairs({"preferredCountries": ["NL"], "applicantType": "master", "engineeringFields": ["mechanical"],
                         "academicScore": 3.5, "maximumScore": 4.0, "gradingSystem": "gpa"})
    assert pairs == [("Rijksuniversiteit Groningen", "match"), ("Technische Universiteit Eindhoven", "match"),
                     ("Technische Universiteit Delft", "reach"), ("Universiteit Twente", "safety")]
    assert "Conditions were not relaxed" in out["shortfallReason"]


def test_scenario_2_us_undergraduate_budget_has_nothing_over_budget():
    out = rv.recommend({"preferredCountries": ["US"], "applicantType": "undergraduate",
                        "engineeringFields": ["electrical_electronic"], "maximumTuition": 35000,
                        "tuitionCurrency": "USD", "tuitionPeriod": "year"}, CATALOGUE)
    assert len(out["results"]) == 5
    assert all(r["budgetFit"] == "within" for r in out["results"])
    assert all(r["tuition"]["amount"] <= 35000 for r in out["results"])
