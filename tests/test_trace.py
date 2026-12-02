"""Trace records (logs/trace.jsonl): one line per request, no personal data or secrets."""

import time

import pytest

from admission import trace


def test_one_line_per_request_with_versions(tmp_path):
    path = tmp_path / "trace.jsonl"
    with trace.traced("chat", user="someone@ajou.ac.kr", input={"text": "한국 컴퓨팅 석사"},
                      prompt_version="parse_query v1", path=path) as record:
        record["parsed"] = {"preferredCountries": ["KR"]}
        record["outcome"] = "recommendation"

    [line] = trace.read(path)
    assert line["request_id"].startswith("q-")
    assert line["kind"] == "chat"
    assert line["outcome"] == "recommendation"
    assert line["prompt_version"] == "parse_query v1"
    for key in ("ts", "commit", "model", "latency_ms", "error", "results"):
        assert key in line


def test_user_is_a_pseudonym_and_personal_data_is_masked(tmp_path):
    path = tmp_path / "trace.jsonl"
    with trace.traced("chat", user="someone@ajou.ac.kr", path=path,
                      input={"text": "메일 someone@ajou.ac.kr, 전화 010-1234-5678, 키 AIzaSyA1234567890abcdefghijklmnop"}):
        pass

    [line] = trace.read(path)
    raw = path.read_text(encoding="utf-8")
    assert line["user"].startswith("u_") and "ajou" not in line["user"]
    assert "someone@ajou.ac.kr" not in raw
    assert "010-1234-5678" not in raw
    assert "AIzaSy" not in raw
    assert "<email>" in line["input"]["text"] and "<phone>" in line["input"]["text"]
    assert "<secret>" in line["input"]["text"]


def test_guest_has_no_pseudonym():
    assert trace.pseudonym(None) == "guest"
    assert trace.pseudonym("A@b.com") == trace.pseudonym("a@b.com ")


def test_error_is_recorded_as_type_only_and_raised(tmp_path):
    path = tmp_path / "trace.jsonl"
    with pytest.raises(TimeoutError):
        with trace.traced("requirements", input={}, path=path):
            raise TimeoutError("request text and key=SECRET")

    [line] = trace.read(path)
    assert line["error"] == "TimeoutError"
    assert line["outcome"] == "error"
    assert "SECRET" not in path.read_text(encoding="utf-8")


def test_log_request_keeps_the_real_latency(tmp_path):
    path = tmp_path / "trace.jsonl"
    started = time.perf_counter() - 1.5
    request_id = trace.log_request("professors", started=started, input={"programId": "p1"},
                                   outcome="not_found", path=path)
    [line] = trace.read(path)
    assert line["request_id"] == request_id
    assert line["latency_ms"] >= 1500


def test_writing_never_breaks_the_request(tmp_path):
    blocked = tmp_path / "file"
    blocked.write_text("not a folder")
    with trace.traced("chat", input={}, path=blocked / "trace.jsonl") as record:  # cannot be written
        record["outcome"] = "ok"


def test_parse_prompt_has_a_version():
    assert trace.parse_prompt_version().startswith("parse_query v")


def test_records_also_go_to_postgres_when_configured(monkeypatch, tmp_path):
    """Deployed servers lose their disk, so with a Postgres DATABASE_URL each record is also stored there."""
    stored = []
    monkeypatch.setenv("DATABASE_URL", "postgresql://user@host/db")
    monkeypatch.setattr(trace, "_db_insert", lambda record, url: stored.append((record["request_id"], url)))
    monkeypatch.setattr(trace, "TRACE_FILE", tmp_path / "trace.jsonl")

    with trace.traced("chat", input={"text": "hi"}) as record:
        record["outcome"] = "needs_input"
    for _ in range(50):
        if stored:
            break
        time.sleep(0.02)

    assert stored and stored[0][1].startswith("postgresql://")
    assert (tmp_path / "trace.jsonl").exists()


def test_sqlite_or_missing_database_url_writes_only_the_file(monkeypatch):
    monkeypatch.delenv("TRACE_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "")
    assert trace._database_url() == ""
