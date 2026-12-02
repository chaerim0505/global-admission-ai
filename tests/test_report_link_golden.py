"""요건 요약 링크 골든 테스트 — SPEC.md AC28.

케이스는 tests/harness/report_link_cases.yaml 에서 읽는다. 링크 검사와 페이지 본문은 케이스 데이터로
고정하고, 화면이 쓰는 실제 keep_supported_facts 규칙(공식 링크, 본문에 값이 있는지, 부정문, 빈 제목)을 검사한다.
"""

from pathlib import Path

import pytest
import yaml

from admission.requirement_finder import keep_supported_facts

CASES = yaml.safe_load(
    (Path(__file__).resolve().parent / "harness" / "report_link_cases.yaml").read_text(encoding="utf-8")
)["cases"]
KNOWN_EXPECTED_KEYS = {"kept", "removed", "links"}


def test_case_file_is_valid():
    ids = [case["id"] for case in CASES]
    assert len(ids) == len(set(ids))
    for case in CASES:
        assert {"id", "ac", "category", "report", "pages", "expected"} <= set(case)
        assert case["category"] in {"normal", "boundary", "forbidden"}
        assert "AC28" in case["ac"]
        assert not set(case["expected"]) - KNOWN_EXPECTED_KEYS


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_report_link_case(case):
    pages = {page["url"]: page for page in case["pages"]}
    out = keep_supported_facts(
        case["report"],
        check=lambda url: url if url in pages and pages[url]["official"] else None,
        page_text=lambda url: pages[url]["text"].lower(),
        render=lambda url: f"[link]({url})",
    )
    expected = case["expected"]
    for text in expected.get("kept", []):
        assert text in out, f"{case['id']}: '{text}' should be kept\n{out}"
    for text in expected.get("removed", []):
        assert text not in out, f"{case['id']}: '{text}' should be removed\n{out}"
    for url in expected.get("links", []):
        assert url in out, f"{case['id']}: link {url} should be kept\n{out}"
