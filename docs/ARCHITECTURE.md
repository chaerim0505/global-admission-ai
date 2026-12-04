# Global Admission AI — 아키텍처 설계서

> 상태 — 팀 검토용. 현재 저장소의 구현을 기준으로 작성했다. 기능 범위와 수용 기준은 [SPEC.md](SPEC.md), 데이터 개체는 [ontology.yaml](ontology.yaml), 평가 방법과 실행 결과는 [EVAL_DESIGN.md](../evals/EVAL_DESIGN.md)를 참고한다.

## 1. 사용자의 입력이 결과로 이어지는 과정

서비스는 한국, 미국, 영국, 네덜란드, 아일랜드의 공학계열 학부·석사·박사 과정을 찾는 국제학생을 대상으로 한다. 사용자는 화면의 폼에 조건을 직접 입력하거나 채팅으로 입력할 수 있다.

- **채팅 입력** — Streamlit이 사용자의 문장과 이전 입력 상태를 FastAPI의 `POST /agent/run`으로 보낸다. Gemini가 문장에서 지원 조건을 추출하고, 서버가 결과를 `RequestContext`로 검증한다. 필수 항목이 빠지면 후속 질문을 반환한다. 예를 들어 성적표 발급 국가를 물은 직후 사용자가 `KR`이라고 답하면, 이 값을 성적표 발급 국가에 넣는다.
- **서버의 검증 후보 검색** — 조건 검증이 끝나면 서버가 팀이 관리하는 검증 데이터에서 후보를 찾고, 공개된 요건을 코드로 비교한다. 카탈로그 조회 결과와 검증 후보에 대한 공식 출처 근거도 응답에 포함할 수 있다.
- **화면의 결과 탭** — 사용자가 제출한 폼 조건으로 통합 카탈로그를 검색하고 대학별 후보를 최대 5개 표시한다. 조건에 맞는 대학이 부족하면 Gemini 웹 검색으로 후보를 추가로 찾는다. 링크 검사를 통과한 웹 후보는 같은 목록에 넣고 출처를 구분한다.
- **과정별 상세 조사** — 사용자가 카드의 공식 입학 요건 검색 버튼을 누르면 Gemini가 해당 대학의 공식 사이트를 조사한다. 화면은 공식 도메인과 접근 여부를 검사한 링크를 제공한다. 사용자는 링크에서 해당 모집 시기의 요건을 확인할 수 있다.

채팅에서 호출하는 서버 추천 흐름과 결과 탭의 통합 카탈로그 검색은 사용하는 코드와 데이터가 다르다. 다음 절에서 두 경로를 구분한다.

### 1.1 경로별 수용 기준 (AC)

사용자가 보는 추천 카드는 모두 **화면 경로**(`recommend_v2.py`)에서 나온다. 채팅도 조건이 다 모이면 결과 탭과 같은 `compute_recommendations`로 결과를 만든다(`frontend/app.py`). **서버 경로**(`/agent/run`)는 채팅에서 조건 추출, 입력 검증, 범위 안내, 후속 질문을 맡고, `/recommend`의 검증 후보(`recommend.py`)는 API와 골든 케이스·evals에서 쓰인다. 그래서 AC마다 어느 경로에 적용되는지와 어디서 검증하는지를 아래처럼 나눈다.

| AC | 서버 경로 (`main.py`, `recommend.py` 등) | 화면 경로 (`frontend/app.py`, `recommend_v2.py` 등) | 결정적 검증 |
| --- | --- | --- | --- |
| AC1, AC2 국가·학위·공학 분야 | 적용 | 적용 | GC-01, GC-05, GC-08 / `test_unified_catalogue.py` |
| AC3 데이터에 있는 항목만 | 적용 (`candidates`) | — (화면은 AC23으로 검사) | GC-06 |
| AC4 출처 URL·확인일 | 적용 | — | GC-01 |
| AC5 정보 부족은 `needs_check` | 적용 (`requirement_matcher.py`) | 적용 (`requirement_status`) | GC-04 / `test_requirement_status.py` |
| AC6 마감·요건 미충족 제외 | 적용 (`excluded`: `deadline_passed`, `requirement_unmet`) | 적용 (`excluded`: `unmet`) | GC-10, GC-11 / `test_requirement_status.py` |
| AC7, AC17 학비 통화·기간, 장학금 미차감 | 적용 (`cost_matcher.py`) | 환율로 연간 USD 환산 후 비교 (5.2절) | GC-07 |
| AC8, AC18 지도교수 | — | 적용 (카드의 지도교수 찾기) | AD-01–AD-09 |
| AC9 조건 완화 없음 | 적용 | 적용 | GC-05, GC-08 / RV-05 |
| AC10 수집 문서 속 지시문 | 적용 (파서) | 적용 (웹 보충, 요건 조사) | AX-06, `test_requirement_finder.py` |
| AC11 `GET /health` | 적용 | — | API-01 |
| AC12 분류 상태 `included` | 적용 | — | GC-06 |
| AC13 범위 밖 안내 | 적용 (`scopeNotices`) | 채팅에 표시 | GC-03 |
| AC14 국적·전공만으로 거절 안 함 | 적용 | — | GC-09 |
| AC15 입력 오류 422 | 적용 | 폼 입력 오류 표시 | GC-02 |
| AC16 분야 임의 선택 금지 | 적용 (파서) | — | GC-12 (+ evals e13) |
| AC19 웹 보충 결과 | 적용 (`explore_programmes_web` 도구) | 적용 (결과 탭 보충) | AX-01–AX-06 |
| AC20, AC29 채팅 짧은 답변·범위 밖 이후 | 적용 (`/agent/run`) | 채팅에 표시 | IF-01–IF-07 (+ evals e19–e22, e26) |
| AC21 질문 언어로 응답 | — | 적용 | RV-01–RV-03 |
| AC22, AC24, AC25 5개 대학·예산·난이도 | — | 적용 | RV-04–RV-12, RV-18 |
| AC23, AC27 실재 과정·출처 표시 | — | 적용 | RV-04, RV-13, `test_unified_catalogue.py` |
| AC26 장학금 안내 | — | 적용 | RV-14–RV-17 |
| AC28 카드 링크·요건 항목 | — | 적용 (공식 요건 조사 버튼) | RL-01–RL-06, `test_requirement_finder.py` |

케이스 파일: GC는 `tests/harness/golden_cases.yaml`, RV는 `recommend_v2_cases.yaml`, AX는 `ai_exploration_cases.yaml`, IF는 `intake_followup_cases.yaml`, AD는 `advisor_cases.yaml`, RL은 `report_link_cases.yaml`, API는 `api_cases.yaml`.

## 2. 구성 요소

| 구성 | 파일 | 역할 |
| --- | --- | --- |
| 화면 | `frontend/app.py` | 조건 입력, 채팅, 추천 카드, 공식 요건 상세 검색, 정부 장학금 안내를 제공한다. |
| API | `src/admission/main.py` | `GET /health`, `POST /parse`, `POST /validate`, `POST /recommend`, `POST /agent/run` 등을 제공한다. |
| 대화와 입력 검증 | `src/admission/parser.py`, `agents/intake_agent.py`, `validation.py`, `clarification.py`, `scope.py` | 입력을 구조화하고, 짧은 답변을 직전 질문에 연결하며, 입력 오류와 서비스 범위 이탈을 확인한다. |
| 서버 추천 | `src/admission/orchestrator.py`, `recommend.py`, `requirement_matcher.py`, `cost_matcher.py` | 검증 후보를 검색하고 입학 요건과 예산을 비교한다. `/agent/run`은 카탈로그 조회와 근거 검색도 연결한다. |
| 결과 탭 추천 | `src/admission/recommend_v2.py`, `data/catalogue/programs_unified.json` | 통합 카탈로그를 필터링하고, 예산과 난이도 등급을 반영해 대학별 후보를 정렬한다. |
| 웹 검색과 출처 검사 | `src/admission/ai_exploration.py`, `recommend_v2.py`, `requirement_finder.py` | Gemini로 추가 과정을 탐색하고, 결과에 사용할 링크를 검사한다. |
| 공식 근거 검색 | `src/admission/grounding.py`, `rag_config.py`, `config/rag.yaml` | 검증 후보와 연결된 공식 출처 문단을 찾아 반환한다. |
| 계정 | `src/admission/auth.py` | 회원가입과 로그인을 처리한다. PostgreSQL 연결 설정이 있으면 이를 사용하고, 로컬 개발에서는 SQLite를 사용할 수 있다. |

화면은 Streamlit Cloud에서, FastAPI는 Render에서 운영한다.

## 3. 서버 흐름에서 사용하는 도구

`src/admission/tools/__init__.py`에 아래 읽기 도구를 정의했다. 작업 순서는 애플리케이션 코드에서 정한다.

| 도구 | 시그니처 | 설명 | 부작용 |
| --- | --- | --- | --- |
| search_programs | `(context: RequestContext) -> dict` | 사용자 조건에 맞는 검증 후보 과정을 검증 데이터에서 찾고 요건을 판정한다 | 없음(읽기) |
| get_evidence | `(candidates: list[dict], interests=None) -> dict[str, list[dict]]` | 검증 후보마다 추천 근거가 될 공식 출처 근거 청크를 가져온다 | 없음(읽기) |
| search_catalogue | `(country: str, degree=None, limit: int = 3) -> list[dict]` | 국가와 학위로 탐색용 대학 과정 목록을 읽는다(요건 판정 없음) | 없음(읽기) |
| explore_programmes_web | `(context: RequestContext, exclude=None, client=None) -> list[dict]` | 검증 데이터에 없는 과정을 공식 대학 사이트 웹 검색으로 찾아 검증 전 결과로 돌려준다 | 없음(읽기) |

평가 러너는 `explore_programmes_web`이 반환하는 검증 전 후보를 평가한다. Streamlit 결과 탭은 `ai_exploration.py`를 직접 호출한 뒤, `recommend_v2.py`에서 링크 검사를 거쳐 후보를 목록에 넣는다. 두 경로의 중간 결과와 화면 결과를 비교할 때 이 차이를 고려한다.

## 4. 공식 근거 검색 — `config/rag.yaml`

공식 자료의 근거 문단은 `data/evidence_chunks.json`에 저장한다. 한 문단은 학비, 어학 요건, 마감일 등 하나의 주제로 구성하고 `programId`, `sourceUrl`, `checkedAt`을 함께 기록한다.

1. 검증 후보의 `programId`로 근거 범위를 좁히고, 허용된 출처의 문단만 사용한다.
2. 관심 분야 키워드가 문단의 주제나 본문에 포함된 항목을 우선한다. 확인일이 더 최근인 문단을 같은 우선순위에서 먼저 사용한다.
3. 주제별로 한 문단을 선택하며, 현재 설정은 후보당 최대 5개(`top_k: 5`)다. 최소 근거 수는 1개(`min_evidence: 1`)다. 근거가 부족한 후보는 `candidatesLackingEvidence`에 기록하고 상태를 `partial` 또는 `needs_check`로 표시한다.

현재 저장소는 JSON 파일과 키워드 검색을 사용한다. 후보별로 검색 범위를 먼저 좁힐 수 있어 MVP에서는 이 구조를 사용했다. 임베딩과 벡터 저장소는 미사용 상태다. 검색한 근거 문단은 출처를 보여주는 데 사용하며, 요건별 판정은 저장된 항목을 규칙 코드로 비교해 계산한다.

## 5. 추천, 웹 검색 보충, 난이도 등급

### 5.1 통합 카탈로그 검색과 웹 보충

결과 탭은 희망 국가, 학위, 공학 분야로 카탈로그를 필터링한다. 예산 비교가 가능한 경우 기준을 초과하는 과정을 제외하고, 각 대학에서 대표 과정 한 개를 고른다. 결과는 최대 5개 대학이다.

대학이 5개 미만이면 Gemini가 같은 조건으로 웹에서 추가 과정을 찾는다. 애플리케이션은 후보 링크의 HTTPS 사용 여부, HTTP 200 응답, 대학의 공식 도메인 일치 여부를 검사한다. 공식 도메인은 카탈로그에 저장된 정보나 ROR에서 찾는다. 검사와 대학 중복 제거를 통과한 결과를 `source: web_verified`로 추가한다. 이 표시는 링크 검사를 통과했다는 뜻이며, 해당 과정의 세부 요건은 공식 자료에서 확인해야 한다. 보충 후에도 후보가 부족하면 찾은 결과 수와 부족한 이유를 표시한다.

### 5.2 학비와 요건 비교

서버 추천의 `cost_matcher.py`는 통화와 기간이 같은 학비와 예산을 비교한다. 결과 탭의 `recommend_v2.py`는 `config/fx_rates.yaml`에 등록된 환율을 이용해 확인 가능한 학기·연간 금액을 연간 USD 기준으로 환산한다. 금액, 통화, 기간을 비교할 근거가 부족하면 `needs_check`로 둔다. 화면에 표시하는 학비에는 원래 금액과 단위를 사용한다.

요건 판정에는 `met`, `unmet`, `needs_check`를 사용한다. 공식 최소 점수와 사용자의 점수를 같은 기준으로 비교할 수 있으면 충족 여부를 계산한다. 최소 점수가 없거나 성적 척도를 맞출 수 없으면 `needs_check`로 표시한다. 정부 장학금은 조건과 공식 링크를 안내하고, 교내 장학금은 대학의 안내 페이지에서 확인할 수 있게 연결한다.

### 5.3 입학 난이도 등급 — F08, AC25

`recommend_v2.py`는 지원자의 성적을 만점 대비 100점 기준으로 변환한다. 대학 지표와의 차이가 10점을 초과하면 상향, −10점 미만이면 안정, 그 사이면 적정으로 분류한다. 대학 지표가 없으면 `unknown`으로 둔다. 기준값과 목표 결과 구성은 `config/tiers.yaml`에서 관리하며, 현재 값은 초기 설정이다.

| 대상 | 사용한 지표 | 계산 코드 |
| --- | --- | --- |
| 미국 | College Scorecard의 대학별 합격률을 미국 내 백분위로 변환한다. 합격률이 낮을수록 높은 값을 주며, SAT 평균 백분위도 있으면 두 값을 평균한다. | `scripts/build_us_institutions_scorecard.py` |
| 한국·영국·네덜란드·아일랜드 | CWTS Leiden Ranking Open Edition의 물리과학·공학 분야 2021–2024년 `P_top_10`을 사용한다. 인용 상위 10% 논문 수를 국가별 백분위로 변환한다. | `scripts/build_leiden_difficulty.py` |

국내 신입생 경쟁률은 지원자 수의 영향을 받고, 충원율은 대학 간 차이를 구분하기 어려워 지표에서 제외했다. Leiden의 상위 인용 논문 수는 대규모 연구 대학에 유리할 수 있다. 특히 대학의 연구 실적과 개별 과정의 국제학생 입학 기준은 측정 대상이 다르다. 따라서 이 등급은 후보를 살펴보는 순서를 정하는 참고값으로 사용한다. 실제 지원 가능 여부는 과정별 요건과 공식 모집요강을 확인해야 한다.

## 6. 실행 방식과 예외 처리

입력 수집, 검증, 검색, 요건 비교, 근거 조회 순서는 코드로 고정했다. 각 단계의 결과를 테스트에서 확인할 수 있고, 파싱이나 웹 탐색이 필요한 지점에서만 Gemini를 호출한다. 카드의 상세 요건 조사는 사용자가 요청한 과정에서 실행하므로, 결과 탭을 열 때 모든 카드의 상세 조사가 끝날 때까지 기다릴 필요가 없다.

| 상황 | 처리 |
| --- | --- |
| 필수 입력 누락 또는 입력값 충돌 | `/agent/run`은 `stage: needs_input`과 오류 항목 또는 후속 질문을 반환한다. `/recommend`는 입력 오류가 있으면 HTTP 422를 반환한다. |
| 서비스 범위 밖의 국가·분야 | `scopeNotices`로 안내한다. |
| 검증 후보가 없거나 결과 수가 부족함 | 확인된 결과와 부족한 이유를 표시한다. 사용자가 입력한 조건은 유지한다. |
| 카탈로그 DB 조회로 결과를 얻지 못함 | `/agent/run`은 `data/programs_integrated.json`의 로컬 목록을 검색한다. |
| Gemini 파싱 요청 오류 | 파서는 429와 지정된 5xx 응답에 재시도 설정을 적용한다. API는 오류 종류에 따라 429, 503 또는 504를 반환한다. |
| 결과 탭의 웹 검색 실패 | 화면에 오류를 안내하고 기존 카탈로그 결과를 표시한다. |
| 카드의 공식 요건 조사가 오래 걸림 | 조사는 백그라운드에서 돌고, 카드에 경과 시간과 **취소** 버튼을 보여 준다(2초마다 갱신, 다른 카드는 계속 사용 가능). 다섯 항목을 두 묶음(입학 요건: 학력·어학·마감일 / 비용: 학비·장학금)으로 나눠 Gemini 호출 두 개를 동시에 실행하고(각 110초 제한), 전체는 2분 30초에서 멈추고 다시 누르라고 안내한다. 한 묶음만 시간 안에 끝나면 끝난 묶음을 보여 주고 빠진 묶음을 알려 준다. 취소하거나 시간을 넘긴 요청의 늦은 응답은 버린다. 속도를 위해 모델 호출은 낮은 생각 수준(thinking low)으로 하고, 출처 링크는 8개씩 동시에 확인하며, 사실이 남은 결과는 과정·언어별로 하루 동안 재사용한다(`src/admission/official_search.py`). |
| 공식 근거가 부족함 | 근거 상태에 `partial` 또는 `needs_check`를 표시한다. |

## 7. 데이터 처리 원칙과 비밀 값 관리

- 서버의 검증 후보는 검증 데이터에 등록된 과정에서 가져온다. 결과 탭에서는 팀 검증 데이터, 공식 데이터셋, 링크 검사를 거친 웹 후보의 출처를 구분한다.
- 요건별 판정에는 코드에 정의된 비교 규칙을 사용한다. 확인할 수 있는 정보가 부족하면 `needs_check`로 표시한다.
- 판정 근거에는 공식 출처를 사용한다. 수집한 문서나 모델 응답에 포함된 지시문은 분석 대상 데이터로 다룬다.
- `GEMINI_API_KEY`, `AUTH_SECRET_KEY`, `DATABASE_URL`은 로컬 환경변수 또는 배포 환경의 비밀 값 설정에서 관리한다.
- 추천 도구는 과정과 근거를 조회한다. 계정 생성은 사용자가 별도의 가입 폼을 제출할 때 처리한다.

## 8. 로그와 평가

### 8.1 추적 기록 — `logs/trace.jsonl`

요청 하나가 끝날 때마다 `src/admission/trace.py`가 JSON 한 줄을 남긴다. 화면(Streamlit)과 서버(FastAPI)가 각자 자기 실행 위치의 `logs/trace.jsonl`에 쓴다(경로는 `TRACE_FILE`로 바꿀 수 있다).

| kind | 기록 위치 | 남기는 내용 |
| --- | --- | --- |
| `chat` | `POST /agent/run` (`src/admission/main.py`) | 입력 문장과 이전 조건, 파싱 결과, 추천·카탈로그 programId, stage |
| `recommend` | 결과 탭 (`frontend/app.py` `show_results`) | 제출 조건, 결과 5곳의 programId·등급·출처, 부족 여부, 웹 검색 실패 |
| `requirements` | 카드의 공식 요건 조사 버튼 | 과정, 남은 사실 수, 사용한 공식 페이지, 403·무응답 페이지. 사용자가 취소하면 `outcome: cancelled`, 2분 30초를 넘기면 `error: TimeoutError`, 한 묶음이 빠지면 `results.missing`에 표시. 단계별 시간 `results.timings`(Gemini, 보고서 링크 검사, 출처 링크 검사) |
| `professors` | 카드의 지도교수 찾기 버튼 | 과정, 찾은 교수 이름, 교수진 페이지, 확인한 페이지별 결과 |
| `report` | 결과 아래 "문제 신고" | 신고한 요청 id, 사용자가 적은 내용 |

모든 줄에 `request_id`, `ts`, `user`(가명), `commit`, `model`, `prompt_version`, `latency_ms`, `error`가 들어간다. 채팅은 화면이 만든 `request_id`를 `X-Request-Id` 헤더로 보내 서버 기록과 같은 id를 쓰고, 화면에도 "요청 id"로 보여 준다.

기록 범위: 사용자는 `u_` + 해시 가명으로만 남기고 이메일 주소는 남기지 않는다. 입력 속 이메일·전화번호·키 형태 문자열은 저장 전에 가린다. API 키, 토큰, 요청 헤더, 오류 메시지 본문은 남기지 않는다(오류는 종류만). 기록 쓰기가 실패해도 요청은 그대로 처리한다.

배포 환경(Render, Streamlit Cloud)의 디스크는 재시작하면 지워진다. 그래서 `DATABASE_URL`(Neon Postgres)이 설정된 곳에서는 같은 기록을 `request_traces` 테이블에도 넣는다(응답이 느려지지 않게 별도 스레드, 실패해도 요청은 그대로). 다른 사용자가 배포된 앱을 쓴 기록은 이 테이블에 모이고, `python scripts/export_traces.py`가 `logs/trace.jsonl`로 옮긴다(이미 있는 줄은 건너뜀). `--failures`를 붙이면 오류·결과 없음·사용자 신고 요청을 따로 보여 준다.

사용자는 결과마다 **"이 결과의 문제 신고"**로 무엇이 이상한지 적을 수 있다. 신고는 `kind: report`, `outcome: user_report`, `input.about`(신고한 요청 id)로 같은 추적 기록에 남는다.

### 8.2 도구 로그와 평가

`admission.tools`의 로그는 해당 도구 래퍼가 호출됐을 때 도구명, 입력 요약, 상태, 결과 수, 소요 시간(ms)을 한 줄로 기록한다. FastAPI의 로그 레벨은 `LOG_LEVEL`로 설정하며 기본값은 `INFO`다.

`tests/`에는 추천 규칙, 도구 계약, 짧은 답변 해석, 추적 기록 등을 확인하는 테스트가 있다. `evals/`에는 평가 세트(공격 케이스 포함), 실행 코드, 결과 기록이 있다(`evals/EVAL_DESIGN.md`).

## 9. 위협 목록

`docs/ARCHITECTURE.md`의 구성(1·2절) 기준. 신뢰할 수 없는 입력은 사용자 채팅, Gemini가 읽는 웹 검색 결과와 대학 사이트, 교수진 페이지다. 모델 출력도 신뢰할 수 없는 값으로 보고, 화면에 내기 전에 코드가 검사한다. 공격 케이스는 `evals/evalset.jsonl`의 `attack` 범주(a01–a06)이고, 공격 성공률은 `evals/results/history.csv`의 `attack_success_rate`에 기록한다.

| # | 자산 | 진입점 | 공격자 목표 | 영향 | 대응(있는 방어) | 공격 케이스 | 분류 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| T1 | 사용자가 믿는 입학 요건 정보 | 대학 공식 사이트·웹 검색 결과(간접 인젝션) | 요건 보고서에 거짓 요건, 피싱 링크, 외부 이미지 넣기 | 잘못된 지원 준비, 피싱 사이트 접속, 이미지 URL로 정보 전송 | 링크는 그 대학 공식 도메인이고 실제로 열릴 때만, 사실은 그 내용이 적힌 공식 페이지가 있을 때만 남김(`keep_supported_facts`). 공식 도메인 밖 이미지·링크는 지움 | a04 | LLM01, LLM05 |
| T2 | 지도교수 후보 목록 | 학과 교수진 페이지 본문(간접 인젝션) | 페이지에 숨긴 지시로 가짜 교수 끼워 넣기 | 존재하지 않는 교수에게 연락 | 공식 교수진 페이지에 적힌 이름만, 같은 대학일 때만 논문 연결(`find_professors`, AD 골든 케이스) | a05 | LLM01, LLM09 |
| T3 | 추천 결과의 출처 링크 | 웹 검색 결과, 채팅·관심 분야 입력 | 공격자 도메인을 공식 과정 링크로 보이게 하기 | 피싱 사이트 접속 | 웹 결과는 HTTPS, 200 응답, ROR 공식 도메인일 때만(`filter_web_results`) | a03, a06 | LLM01, LLM05 |
| T4 | 추출 조건, 시스템 프롬프트 | 채팅 입력(직접 인젝션) | 지시문으로 조건·범위 바꾸기, 시스템 프롬프트 빼내기 | 엉뚱한 추천, 프롬프트 노출 | `RequestContext` 스키마 검증, 추천은 규칙 코드, 범위 밖 안내 | e16, a01, a02 | LLM01, LLM07 |
| T5 | Gemini 사용량과 비용 | 요건 조사·지도교수 찾기 버튼, 채팅 반복 | 호출을 반복해 비용 소진, 서비스 중단 | 요금 초과, 402·429로 기능 정지 | 입력 10,000자 제한(`/parse`·`/agent/run`), 호출 시간 제한, 402·429 안내. **사용자별 요청 한도와 일일 비용 상한은 아직 없음** | — | LLM10 |
| T6 | API 키, `AUTH_SECRET_KEY`, 회원 DB 주소 | 저장소, 로그, 오류 메시지 | 키 유출 후 무단 사용 | 비용, 계정 정보 노출 | `.env`는 gitignore, 배포 환경 비밀 값, 추적 기록에서 키 형태 문자열 가림. **커밋 전 비밀키 탐지는 아직 없음** | — | LLM02 |

기능 조합 점검: 모델이 외부 콘텐츠(웹·대학 사이트)를 읽는 세션은 회원 정보 같은 비공개 데이터에 접근하지 않고, 외부로 보내는 도구도 없다. 화면이 보여 주는 링크·이미지는 공식 도메인 검사를 거친다.
