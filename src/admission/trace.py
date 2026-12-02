"""Trace records (LLMOps): one JSON line per request in logs/trace.jsonl.

Each record ties a request to what each step produced and to the version that produced it, so a
failed request can be found again, its failing step identified and turned into an eval case.

    from admission.trace import traced
    with traced("recommend", user=email, input=context) as record:
        ...                     # do the work
        record["results"] = [...]
        record["outcome"] = "recommended"

Rules (ARCHITECTURE.md 8절):
- users are pseudonyms (u_ + hash), never the e-mail address;
- e-mail addresses, phone numbers and key-like strings in the input are masked before saving;
- no API keys, tokens or request headers are written; an error is saved as its type only;
- writing a trace never breaks the request (failures are ignored).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from threading import Lock, Thread

ROOT = Path(__file__).resolve().parents[2]
TRACE_FILE = Path(os.getenv("TRACE_FILE") or ROOT / "logs" / "trace.jsonl")
MAX_TEXT = 2000
_lock = Lock()

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<!\d)(?:\+?\d[\d\s-]{8,}\d)(?!\d)")
SECRET = re.compile(r"\b(?:AIza[\w-]{20,}|sk-[\w-]{20,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,})")


def mask(text: str) -> str:
    """Mask e-mail addresses, phone numbers and key-like strings (stored inputs only)."""
    text = SECRET.sub("<secret>", text)
    text = EMAIL.sub("<email>", text)
    return PHONE.sub("<phone>", text)


def _clean(value):
    if isinstance(value, str):
        value = mask(value)
        return value if len(value) <= MAX_TEXT else value[:MAX_TEXT] + "…"
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_clean(v) for v in value]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _clean(str(value))


def pseudonym(user: str | None) -> str:
    """u_ + 6 hex characters of a salted hash; 'guest' when nobody is logged in."""
    if not user:
        return "guest"
    salt = os.getenv("TRACE_SALT", "global-admission-ai")
    return "u_" + hashlib.sha256((salt + str(user).strip().lower()).encode()).hexdigest()[:6]


@lru_cache(maxsize=1)
def commit() -> str:
    for name in ("RENDER_GIT_COMMIT", "GIT_COMMIT"):
        if os.getenv(name):
            return os.environ[name][:7]
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True,
                                       stderr=subprocess.DEVNULL, timeout=5).strip()
    except Exception:
        return "unknown"


def model_id() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-3.8-flash")


@lru_cache(maxsize=1)
def parse_prompt_version() -> str:
    """The version written at the top of src/admission/prompts/parse_query.md."""
    path = Path(__file__).resolve().parent / "prompts" / "parse_query.md"
    match = re.search(r"prompt_version:\s*(\S+)", path.read_text(encoding="utf-8"))
    return f"parse_query v{match.group(1)}" if match else "parse_query"


def new_request_id() -> str:
    return "q-" + uuid.uuid4().hex[:8]


# Deployed servers (Render, Streamlit Cloud) lose their disk on restart, so when a Postgres
# DATABASE_URL is set every record is also kept in the request_traces table. Other people's
# use of the deployed app is collected there; scripts/export_traces.py copies it into
# logs/trace.jsonl for the repository.
TABLE_SQL = """
CREATE TABLE IF NOT EXISTS request_traces (
    request_id TEXT NOT NULL,
    ts TIMESTAMPTZ NOT NULL,
    kind TEXT,
    outcome TEXT,
    error TEXT,
    record JSONB NOT NULL
)"""


def _database_url() -> str:
    url = (os.getenv("TRACE_DATABASE_URL") or os.getenv("DATABASE_URL") or "").strip()
    return url if url.startswith(("postgres://", "postgresql://")) else ""


def _db_insert(record: dict, url: str) -> None:
    import psycopg

    with psycopg.connect(url, connect_timeout=5) as connection:
        connection.execute(TABLE_SQL)
        connection.execute(
            "INSERT INTO request_traces (request_id, ts, kind, outcome, error, record) "
            "VALUES (%s, %s, %s, %s, %s, %s::jsonb)",
            (record.get("request_id"), record.get("ts"), record.get("kind"), str(record.get("outcome") or ""),
             record.get("error"), json.dumps(record, ensure_ascii=False, default=str)),
        )


def _db_write(record: dict, url: str) -> None:
    try:
        _db_insert(record, url)
    except Exception as error:  # the request must not fail because the trace store is down
        print(f"[trace] database write failed: {type(error).__name__}", flush=True)


def write(record: dict, path: Path | None = None) -> None:
    """Append one record to the file, and to Postgres when configured. Never raises."""
    try:
        target = Path(path or TRACE_FILE)
        target.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record, ensure_ascii=False, default=str)
        with _lock, target.open("a", encoding="utf-8") as file:
            file.write(line + "\n")
    except Exception:
        pass
    url = _database_url() if path is None else ""
    if url:
        # in the background so a slow database never slows the answer
        Thread(target=_db_write, args=(record, url), daemon=True).start()


@contextmanager
def traced(kind: str, *, user: str | None = None, input=None, prompt_version: str | None = None,
           request_id: str | None = None, path: Path | None = None, started: float | None = None):
    """Time a request and write its trace record when it ends, also when it fails."""
    record = {
        "request_id": request_id or new_request_id(),
        "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "kind": kind,
        "user": pseudonym(user),
        "input": input,
        "parsed": None,
        "results": None,
        "outcome": None,
        "commit": commit(),
        "model": model_id(),
        "prompt_version": prompt_version,
        "latency_ms": None,
        "error": None,
    }
    started = time.perf_counter() if started is None else started
    try:
        yield record
    except Exception as error:
        record["error"] = type(error).__name__  # type only: messages may carry request text or keys
        record["outcome"] = record["outcome"] or "error"
        raise
    finally:
        record["latency_ms"] = round((time.perf_counter() - started) * 1000)
        for key in ("input", "parsed", "results", "outcome"):  # content fields only; ids and times stay as they are
            record[key] = _clean(record[key])
        write(record, path)


def log_request(kind: str, *, started: float, user: str | None = None, input=None, parsed=None, results=None,
                outcome: str | None = None, error: str | None = None, prompt_version: str | None = None,
                request_id: str | None = None, path: Path | None = None) -> str:
    """Write one finished request (for code that already handles its own errors). Returns the request id.

    `started` is time.perf_counter() taken when the request began.
    """
    with traced(kind, user=user, input=input, prompt_version=prompt_version, request_id=request_id,
                path=path, started=started) as record:
        record.update(parsed=parsed, results=results, outcome=outcome, error=error)
    return record["request_id"]


def read(path: Path | None = None) -> list[dict]:
    target = Path(path or TRACE_FILE)
    if not target.exists():
        return []
    return [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines() if line.strip()]
