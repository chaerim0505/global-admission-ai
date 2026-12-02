"""API 골든 테스트 — SPEC.md AC11 (GET /health).

케이스는 tests/harness/api_cases.yaml 에서 읽고, FastAPI TestClient로 실제 앱에 요청한다.
"""

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from admission.main import app

CASES = yaml.safe_load(
    (Path(__file__).resolve().parent / "harness" / "api_cases.yaml").read_text(encoding="utf-8")
)["cases"]
KNOWN_EXPECTED_KEYS = {"status", "json"}
client = TestClient(app)


def test_case_file_is_valid():
    ids = [case["id"] for case in CASES]
    assert len(ids) == len(set(ids))
    for case in CASES:
        assert {"id", "ac", "category", "request", "expected"} <= set(case)
        assert not set(case["expected"]) - KNOWN_EXPECTED_KEYS


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_api_case(case):
    request = case["request"]
    response = client.request(request["method"], request["path"], json=request.get("body"))
    expected = case["expected"]
    assert response.status_code == expected["status"]
    if "json" in expected:
        assert response.json() == expected["json"]
