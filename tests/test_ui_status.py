"""Screen messages from midterm-2 feedback 1-3: search timeout, sign-up failures."""

import requests

from admission.ui_status import account_error, error_kind, error_message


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
