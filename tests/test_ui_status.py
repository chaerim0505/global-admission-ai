"""Screen messages from midterm-2 feedback 1-3: card conditions, search timeout, sign-up failures."""

import requests

from admission.recommend_v2 import requirement_status
from admission.ui_status import account_error, condition_rows, error_kind, error_message


def test_card_rows_put_not_met_first_and_keep_missing_data_as_needs_check():
    program = {"minimumGpa": 3.0, "minimumGpaScale": 4.0, "budgetFit": "within", "languageRequirements": None,
               "applicationDeadline": "2027-01-15"}
    context = {"academicScore": 2.8, "maximumScore": 4.0, "gradingSystem": "gpa"}
    rows = condition_rows(requirement_status(program, context))
    assert [(r["item"], r["status"]) for r in rows] == [
        ("academic", "unmet"), ("tuition", "met"), ("language", "needs_check")]


def test_a_published_deadline_is_not_shown_as_met_but_a_missing_one_is_checked():
    assert condition_rows([{"item": "deadline", "status": "met", "reason": "2027-01-15"}]) == []
    assert condition_rows([{"item": "deadline", "status": "needs_check", "reason": "not_recorded"}])[0]["status"] == "needs_check"
    assert condition_rows(None) == []


def test_search_errors_are_told_apart():
    assert error_kind(TimeoutError("read timed out")) == "timeout"
    assert error_kind(RuntimeError("504 DEADLINE_EXCEEDED")) == "timeout"
    assert error_kind(RuntimeError("429 RESOURCE_EXHAUSTED")) == "quota"
    assert error_kind(requests.ConnectionError("down")) == "connection"
    assert error_message(ValueError("GEMINI_API_KEY is missing.")) is None


def test_sign_up_failures_name_the_cause():
    assert "starting up" in account_error(error=requests.Timeout())
    assert "internet" in account_error(error=requests.ConnectionError())
    assert account_error(409) == "This email is already registered."
    assert "8 characters" in account_error(422)
    assert "server had a problem" in account_error(503)
    assert account_error(401, action="sign-in") == "The email or password is incorrect."
