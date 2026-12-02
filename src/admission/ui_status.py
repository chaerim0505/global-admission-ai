"""Plain rules behind three screen messages (midterm-2 feedback 1-3), kept here so they can be tested
without Streamlit. frontend/app.py translates the returned English keys with t().

- condition_rows: which of the applicant's conditions each card meets, does not meet, or cannot check yet
- error_kind: why a Gemini call (official requirement search) failed
- account_error: what to tell the user when sign-up or sign-in cannot reach the server
"""

from __future__ import annotations

ORDER = {"unmet": 0, "met": 1, "needs_check": 2}

TIMEOUT_MESSAGE = "The official site search took too long and was stopped. Please press the button again."
QUOTA_MESSAGE = "Gemini API quota exceeded. Please try again later."
CONNECTION_MESSAGE = "Could not reach Gemini. Check the internet connection and press the button again."


def condition_rows(requirements: list[dict] | None) -> list[dict]:
    """Rows to show on a card, not-met first. Missing data stays needs_check (AC5), never unmet.

    A recorded deadline only means the date is published, not that the applicant meets it,
    so a deadline is shown only when it still has to be checked.
    """
    rows = []
    for check in requirements or []:
        if check.get("item") == "deadline" and check.get("status") == "met":
            continue
        if check.get("status") not in ORDER:
            continue
        rows.append({"item": check["item"], "status": check["status"], "reason": str(check.get("reason") or "")})
    return sorted(rows, key=lambda row: ORDER[row["status"]])


def error_kind(error: BaseException) -> str:
    """quota | timeout | connection | other, from the exception type and message."""
    name = type(error).__name__.lower()
    message = str(error)
    if any(code in message for code in ("429", "402", "RESOURCE_EXHAUSTED")):
        return "quota"
    if "timeout" in name or "timed out" in message.lower() or "504" in message or "DEADLINE_EXCEEDED" in message:
        return "timeout"
    if "connect" in name or "remoteprotocol" in name or "network" in name:
        return "connection"
    return "other"


def error_message(error: BaseException) -> str | None:
    """English key for a known failure; None means show the error text itself."""
    return {"quota": QUOTA_MESSAGE, "timeout": TIMEOUT_MESSAGE, "connection": CONNECTION_MESSAGE}.get(error_kind(error))


def account_error(status: int | None = None, error: BaseException | None = None, action: str = "sign-up") -> str:
    """English key for a failed sign-up or sign-in.

    The API on Render can be asleep after a quiet period and the first request may then take close
    to a minute, so a timeout is reported as "starting up", not as a wrong password.
    """
    if error is not None:
        if "timeout" in type(error).__name__.lower():
            return "The server is starting up (this can take up to a minute after a quiet period). Please try again."
        return "Could not reach the server. Check the internet connection and try again."
    if status == 409:
        return "This email is already registered."
    if status == 422:
        return "Enter a valid email and a password of at least 8 characters."
    if status == 401 and action == "sign-in":
        return "The email or password is incorrect."
    if status is not None and status >= 500:
        return "The server had a problem saving or reading accounts. Please try again in a moment."
    return "Sign-up failed" if action == "sign-up" else "Sign-in failed"
