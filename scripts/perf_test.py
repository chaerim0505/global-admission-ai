"""Performance and load test (결과 보고서 6절): response time per function and error rate under concurrent requests.

    python scripts/perf_test.py --api https://<Render 주소>             # API + screen recommendation + trace latencies
    python scripts/perf_test.py --api https://<Render 주소> --gemini    # also 3 chat requests that call Gemini

What it measures
  1. cold start   first GET /health after the server has been idle (Render sleeps when unused)
  2. /health      20 sequential requests
  3. /recommend   20 sequential requests, then 5 and 10 at the same time (rule code, no Gemini)
  4. screen       recommend_v2 on the real catalogue, 20 times (what the Results tab computes)
  5. Gemini       /agent/run x3 with a full request (only with --gemini; costs Gemini quota)
  6. real usage   latency of requirements / professors / recommend / chat requests in logs/trace.jsonl

Requests sent by this script carry X-Request-Id "perf-..." so they can be told apart from real use in the traces.
Results: evals/results/perf_<YYYY-MM-DDTHHMM>.json and a summary table printed for the report.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

CONTEXT = {  # golden case GC-01: Myanmar applicant, Ireland, computing master
    "applicantType": "master", "currentEducationLevel": "bachelor", "transcriptCountry": "MM",
    "academicScore": 3.4, "gradingSystem": "gpa", "maximumScore": 4.0,
    "engineeringFields": ["computing"], "interests": ["AI"], "preferredCountries": ["IE"],
}
SCREEN_CONTEXT = {"applicantType": "master", "gradingSystem": "gpa", "academicScore": 3.5, "maximumScore": 4.5,
                  "engineeringFields": ["computing"], "preferredCountries": ["KR"]}
CHAT = "미얀마에서 학사 졸업했고 GPA 3.5/4.5예요. 한국 컴퓨터 석사 찾아요."


def stats(ms: list[float], errors: int = 0, total: int | None = None) -> dict:
    total = total if total is not None else len(ms) + errors
    if not ms:
        return {"n": total, "errors": errors, "error_rate": 1.0 if total else None}
    ordered = sorted(ms)
    p95 = ordered[max(0, round(0.95 * len(ordered)) - 1)]
    return {"n": total, "errors": errors, "error_rate": round(errors / total, 3) if total else 0,
            "p50_ms": round(statistics.median(ordered)), "p95_ms": round(p95), "max_ms": round(ordered[-1]),
            "min_ms": round(ordered[0])}


def call(method: str, url: str, **kw) -> tuple[float | None, int | None]:
    headers = {"X-Request-Id": "perf-" + uuid.uuid4().hex[:8]}
    started = time.perf_counter()
    try:
        r = requests.request(method, url, headers=headers, timeout=120, **kw)
        ms = (time.perf_counter() - started) * 1000
        return (ms, r.status_code) if r.status_code < 500 else (None, r.status_code)
    except requests.RequestException:
        return None, None


def run(method, url, n, **kw) -> dict:
    ms, errors = [], 0
    for _ in range(n):
        took, status = call(method, url, **kw)
        if took is None or status not in (200,):
            errors += 1
        else:
            ms.append(took)
    return stats(ms, errors, n)


def concurrent(api: str, method: str, path: str, workers: int, **kw) -> dict:
    with ThreadPoolExecutor(max_workers=workers) as pool:
        started = time.perf_counter()
        results = list(pool.map(lambda _: call(method, api + path, **kw), range(workers)))
        wall = (time.perf_counter() - started) * 1000
    ms = [t for t, s in results if t is not None and s == 200]
    out = stats(ms, workers - len(ms), workers)
    out["wall_ms"] = round(wall)
    return out


def screen(n: int = 20) -> dict:
    from admission import recommend_v2 as rv

    catalogue = rv.load_catalogue()
    context = rv.screen_context(SCREEN_CONTEXT)
    ms = []
    for _ in range(n):
        started = time.perf_counter()
        rv.recommend(context, catalogue)
        ms.append((time.perf_counter() - started) * 1000)
    return stats(ms)


def trace_latency() -> dict:
    path = ROOT / "logs" / "trace.jsonl"
    if not path.exists():
        return {}
    by_kind: dict[str, list[float]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if (str(record.get("request_id", "")).startswith("perf-") or record.get("outcome") == "cancelled"
                or record.get("kind") == "report"):
            continue
        if isinstance(record.get("latency_ms"), (int, float)):
            by_kind.setdefault(record["kind"], []).append(record["latency_ms"])
    return {kind: stats(values) for kind, values in sorted(by_kind.items())}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", required=True, help="API base URL, e.g. https://xxx.onrender.com")
    parser.add_argument("--gemini", action="store_true", help="also time 3 chat requests (uses Gemini)")
    parser.add_argument("-n", type=int, default=20)
    args = parser.parse_args(argv)
    api = args.api.rstrip("/")

    report = {"timestamp": datetime.now().strftime("%Y-%m-%dT%H%M"), "api": api}
    print("1/6 cold start ...", flush=True)
    took, status = call("GET", api + "/health")
    report["cold_start_ms"] = round(took) if took else None
    report["cold_start_status"] = status
    print("2/6 /health ...", flush=True)
    report["health"] = run("GET", api + "/health", args.n)
    print("3/6 /recommend ...", flush=True)
    report["recommend_sequential"] = run("POST", api + "/recommend", args.n, json=CONTEXT)
    report["recommend_concurrent_5"] = concurrent(api, "POST", "/recommend", 5, json=CONTEXT)
    report["recommend_concurrent_10"] = concurrent(api, "POST", "/recommend", 10, json=CONTEXT)
    print("4/6 screen recommendation ...", flush=True)
    report["screen_recommend_v2"] = screen(args.n)
    if args.gemini:
        print("5/6 Gemini chat x3 ...", flush=True)
        report["agent_run_gemini"] = run("POST", api + "/agent/run", 3, json={"text": CHAT})
    print("6/6 latencies in logs/trace.jsonl ...", flush=True)
    report["trace_latency"] = trace_latency()

    out = ROOT / "evals" / "results" / f"perf_{report['timestamp']}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n첫 요청(서버 깨우기): {report['cold_start_ms']} ms (HTTP {report['cold_start_status']})\n")
    print("| 측정 | 요청 수 | 오류율 | p50 | p95 | 최대 |")
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    rows = [("GET /health", report["health"]), ("POST /recommend (순차)", report["recommend_sequential"]),
            ("POST /recommend (동시 5)", report["recommend_concurrent_5"]),
            ("POST /recommend (동시 10)", report["recommend_concurrent_10"]),
            ("화면 추천 계산 (recommend_v2)", report["screen_recommend_v2"])]
    if "agent_run_gemini" in report:
        rows.append(("POST /agent/run (Gemini)", report["agent_run_gemini"]))
    rows += [(f"실사용 기록: {kind}", s) for kind, s in report["trace_latency"].items()]
    for name, s in rows:
        if "p50_ms" in s:
            print(f"| {name} | {s['n']} | {s['error_rate']:.0%} | {s['p50_ms']} ms | {s['p95_ms']} ms | {s['max_ms']} ms |")
        else:
            print(f"| {name} | {s.get('n', 0)} | {s.get('error_rate')} | - | - | - |")
    print(f"\n저장: {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
