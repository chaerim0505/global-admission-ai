"""Copy trace records from Postgres (deployed app, other users) into logs/trace.jsonl.

The deployed servers write every request to the request_traces table (src/admission/trace.py),
because their own disk is wiped on restart. Run this on your computer, then commit the file.

    python scripts/export_traces.py              # add new records to logs/trace.jsonl
    python scripts/export_traces.py --failures   # also list requests that look like failures

Needs DATABASE_URL (Neon) in .env. Records already in the file are not added twice.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from admission.trace import TABLE_SQL, TRACE_FILE  # noqa: E402

FAILURE_OUTCOMES = {"error", "invalid_request", "no_result", "no_fact_confirmed", "not_found", "user_report"}


def key(record: dict) -> tuple:
    return record.get("request_id"), record.get("kind"), record.get("ts")


def looks_failed(record: dict) -> bool:
    return bool(record.get("error")) or str(record.get("outcome")) in FAILURE_OUTCOMES


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--failures", action="store_true", help="list requests that look like failures")
    args = parser.parse_args(argv)

    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    url = (os.getenv("TRACE_DATABASE_URL") or os.getenv("DATABASE_URL") or "").strip()
    if not url.startswith(("postgres://", "postgresql://")):
        print("DATABASE_URL(Postgres)이 .env에 없습니다.")
        return 1

    import psycopg

    with psycopg.connect(url, connect_timeout=10) as connection:
        connection.execute(TABLE_SQL)
        rows = connection.execute("SELECT record FROM request_traces ORDER BY ts").fetchall()
    records = [row[0] if isinstance(row[0], dict) else json.loads(row[0]) for row in rows]

    existing = set()
    if TRACE_FILE.exists():
        for line in TRACE_FILE.read_text(encoding="utf-8").splitlines():
            if line.strip():
                existing.add(key(json.loads(line)))
    new = [r for r in records if key(r) not in existing]
    TRACE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with TRACE_FILE.open("a", encoding="utf-8") as file:
        for record in new:
            file.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    print(f"데이터베이스 {len(records)}건 중 새 기록 {len(new)}건을 {TRACE_FILE.relative_to(ROOT)}에 추가했습니다.")

    if args.failures:
        failed = [r for r in records if looks_failed(r)]
        print(f"\n실패로 보이는 요청 {len(failed)}건 (오류, 결과 없음, 확인 못 함, 사용자 신고):")
        for r in failed:
            text = json.dumps(r.get("input"), ensure_ascii=False)[:80]
            print(f"  {r.get('request_id')}  {str(r.get('ts'))[:16]}  {r.get('kind'):12} "
                  f"{r.get('outcome')}  {r.get('error') or ''}  {text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
