"""Summarise the user test (docs/research/user_test.md) by method: A = web search, B = Global Admission AI.

    python scripts/summarize_user_test.py [docs/research/user_test_results.csv]
"""

import csv
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = {"A": "A 일반 웹 검색", "B": "B Global Admission AI"}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    path = Path(argv[0]) if argv else ROOT / "docs" / "research" / "user_test_results.csv"
    rows = [r for r in csv.DictReader(path.open(encoding="utf-8")) if r.get("participant")]
    if not rows:
        print(f"{path}에 기록이 없습니다.")
        return 1
    print(f"참가자 {len({r['participant'] for r in rows})}명, 과제 {len(rows)}건\n")
    print("| 방법 | 과제 수 | 평균 시간 | 평균 대학 수 | 정보 정확도 | 공식 링크 비율 | 도움(1–5) | 신뢰(1–5) |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for method in ("A", "B"):
        group = [r for r in rows if r["method"].strip().upper() == method]
        if not group:
            continue
        num = lambda key: [float(r[key]) for r in group if r[key].strip()]  # noqa: E731
        reported, correct = sum(num("facts_reported")), sum(num("facts_correct"))
        links = sum(num("links_official"))
        unis = sum(num("universities"))
        seconds = statistics.mean(num("seconds"))
        print(f"| {NAMES[method]} | {len(group)} | {seconds / 60:.1f}분 | {statistics.mean(num('universities')):.1f} | "
              f"{correct / reported:.0%} ({correct:.0f}/{reported:.0f}) | "
              f"{(links / unis if unis else 0):.0%} | {statistics.mean(num('useful_1to5')):.1f} | "
              f"{statistics.mean(num('trust_1to5')):.1f} |")
    print("\n참가자 의견")
    for r in rows:
        if r.get("comment", "").strip():
            print(f"- {r['participant']} ({NAMES.get(r['method'].strip().upper(), r['method'])}): {r['comment'].strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
