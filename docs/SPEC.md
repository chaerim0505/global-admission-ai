
# Global Admission AI — 제품 스펙 (SPEC)
## 1. 문제
해외 공학 분야 학위 과정에 지원하려는 국제학생은, 여러 페이지에 흩어진 입학 요건·학비·장학금·마감일을 **자기 국적·학력·성적·예산에 맞춰 판단하지 못해**, 학교 하나에 30분–2시간씩 같은 페이지를 반복 확인하고 학교에 이메일로 묻는 데 며칠에서 몇 주를 쓰며, 그래도 자격을 잘못 판단해 장학금 신청이 거절되기도 한다.
## 2. 타깃 사용자
- **1차 사용자:** 지원 국가 5개국의 공학 분야 학부·석사·박사 과정 진학을 희망하는 국제학생.
  - 현재·이전 전공이 공학이 아니어도 대상이다. 실제 전공·선수과목 자격은 과정별 공식 요건으로 판정한다.
  - 국적과 성적표 발급 국가는 제한하지 않는다. 5개국 제한은 **진학 희망 국가**에만 적용한다.

- **비대상(현재):** 공학 외 분야(경영·인문·순수 자연과학·의학 등) 지원자, 5개국 외 국가 진학 희망자, 유학원·입학 담당자, 합격 가능성 예측을 원하는 사용자.
**범위 결정:** 대상 사용자는 해외 진학을 위해 대학·과정·입학 요건 등의 정보를 찾아본 경험이 있는 대학생이며, 서비스 범위를 한국·미국·영국·네덜란드·아일랜드의 5개국과 공학 분야로 한정하는 것은 팀 확정 사항이다. 기존 인터뷰 참여자는 CS 전공 학생이지만, 인터뷰에서 확인한 핵심 문제는 해외 진학 정보의 분산과 지원 자격·학비·장학금 비교의 어려움이다. 데이터 구축과 검증은 공학 분야 내에서 공식 정보를 확보할 수 있는 과정부터 시작하고, 검증이 완료된 과정부터 순차적으로 제공한다.
## 3. 핵심 기능
### 핵심 기능 (한 문장)
사용자의 학력·성적·관심 분야·희망 국가·학비 조건을 입력받아 **지원 국가 5개국에서 공학 분야로 포함 판정을 받은 과정**을 찾고, **입학 요건별 충족 / 미충족 / 확인 필요 판정, 학비·장학금과 각각의 마감일, 추천 이유를 공식 출처·확인일과 함께** 제공한다. 대학원 지원자가 선택하면 지도교수 후보와 관련 논문을 추가한다.
| ID | 기능 | 동작 및 결과 |
| --- | --- | --- |
| F01 | 공학 과정 검색 | 5개국에서 공학 분야 **포함** 판정을 받은 과정 중 국가·학위·세부 분야(`engineeringField`)·관심 분야에 맞는 후보를 검색한다. |
| F02 | 지원 요건 비교 | 공식 학력·전공·선수과목·성적·어학·국적 요건과 사용자 정보를 비교해 항목별로 `충족 / 미충족 / 확인 필요`를 표시한다. |
| F03 | 학비·장학금 안내 | 학비를 예산과 비교하고, 관련 장학금의 금액·자격·신청 마감일·공식 링크를 제공한다. |
| F04 | 과정 추천 | 요건 판정, 세부 분야 적합성, 학비·장학금 조건을 근거로 후보와 추천 이유를 제공한다. |
| F05 | 지도교수 추천 *(최종 평가)* | 석사·박사 결과 카드의 "이 과정 교수 찾기" 버튼을 누르면, 그 과정 학과의 **공식 교수진 페이지**를 그 자리에서 찾아 페이지에 실제로 적힌 교수만 보여 준다(모든 대학에 적용, 미리 모아 두지 않음). 교수마다 그 페이지 링크(`programRelationSource`)와 OpenAlex의 연구 분야·최근 논문을 붙이고, 관심 분야와 겹치는 교수를 먼저 보여 준다. 구현 `src/admission/faculty.py`, `src/admission/openalex.py`. |
| F06 | 웹 검색 보충 | 데이터에서 조건에 맞는 대학이 5개가 안 되면 Gemini 웹 검색(Google Search)으로 같은 조건의 과정을 찾아 **같은 결과 목록에 채운다.** 공식 링크가 실제로 열리고 그 대학의 공식 도메인(ROR)일 때만 넣는다(AC23). 요건 판정은 하지 않는다. |
| F07 | 질문 언어로 응답 | 사용자가 질문한 언어(한국어/영어)로 채팅 답변과 결과 화면을 모두 보여 준다(AC21). |
| F08 | 성적·학비 맞춤 정렬 | 성적으로 대학별 입학 난이도 등급(상향·적정·안정, 추정)을 붙이고, 학비 예산을 넘는 과정은 빼고, 한 번에 서로 다른 대학 5개를 추천한다(AC22, AC24, AC25). |
| F09 | 나라별 국제 장학금 안내 | 요청한 국가의 정부 국제 장학금(예: GKS, Chevening, NL Scholarship, GOI-IES, Fulbright)의 조건과 공식 링크를 보여 준다. 교내 장학금은 성적에 따라 달라 판정하지 않고 공식 페이지에서 직접 확인하도록 안내한다(AC26). |
### 3.0 결과 유형 — 출처별 표시 *(2026-11-14 개정: 하나의 목록으로 합친다)*
추천 결과는 **하나의 목록(최대 5개 대학)**으로 보여 준다. 대신 결과마다 `source`를 붙이고 카드에 작게 표시한다(AC27).

| `source` | 출처 | 요건 판정 | 카드 표시 |
| --- | --- | --- | --- |
| `team_verified` | 팀이 공식 모집요강으로 요건을 확인한 과정 (`data/programs.json`) | 함 | ✓ 공식 요강 확인 |
| `official_dataset` | 정부 공개 데이터의 과정 목록 (College Scorecard, DUO, 대학알리미, 대학 공식 과정 페이지) | 하지 않음 (`needs_check`) | ✓ 정부 공개 데이터 |
| `web_verified` | Gemini 웹 검색으로 찾고 링크·공식 도메인 검사를 통과한 과정 | 하지 않음 | 🔎 웹 검색 · 공식 링크 확인됨 |

- 정렬은 `team_verified` → `official_dataset` → `web_verified` 순서를 기본으로 하고, 그 안에서 AC24·AC25 규칙을 적용한다.
- `official_dataset` 과정의 공학 분야 분류는 **정부 공식 분류 코드**(미국 CIP, 네덜란드 ISCED-F, 한국 대학알리미 계열)로 정한 것이며, 이 경우 `fieldClassification.status`를 `included`로 본다(AC12).

*(아래는 2026-11-11 판의 구분. 이력으로 남긴다.)*
| 유형 | 출처 | 요건 판정(F02) | 적용 AC | 표시 |
| --- | --- | --- | --- | --- |
| **검증 후보** (`candidates`) | 팀이 공식 출처로 검증해 넣은 `data/programs.json` | 함 (`met / unmet / needs_check`) | AC1–AC9, AC12, AC17 | 기본 결과 |
| **AI 탐색 결과(검증 전)** | Gemini 웹 검색으로 찾은 공식 대학 페이지 (`verificationStatus: "ai_suggested"`) | 하지 않음 | AC19 | "Found by Gemini web search" 표시, 공식 페이지 링크 필수 |
| 탐색용 카탈로그 목록 (`catalogueMatches`) | `data/admission_ai_five_countries.sqlite` (있을 때만) | 하지 않음 | AC1, AC2 | 이름만 안내 |
- **AC3(데이터에 있는 항목만 반환)은 검증 후보에만 적용한다.** AI 탐색 결과는 데이터 밖의 과정이므로 AC19의 별도 규칙(공식 링크, 검증 전 표시, 판정 금지)으로 관리한다.
- AI 탐색은 **같은 조건**(국가·학위·분야)으로 범위를 넓히는 것이지, 조건을 완화하는 것이 아니다(AC9와 충돌하지 않음). 요청하지 않은 국가의 과정은 AI 탐색 결과에도 넣지 않는다.
- AI 탐색 결과에서 학생이 관심 있는 과정은 팀이 공식 출처로 검증한 뒤 검증 데이터에 추가한다. 그 전까지 "지원 가능"으로 표현하지 않는다.
### 3.1 지원 국가 (5개국)
| 코드 | 국가 | 비고 |
| --- | --- | --- |
| `KR` | 대한민국 | 과정에 따라 어학 요건이 한국어(TOPIK)일 수 있다. |
| `US` | 미국 | |
| `GB` | 영국 | |
| `NL` | 네덜란드 | |
| `IE` | 아일랜드 | |
- 국가 코드는 ISO 3166-1 alpha-2로 저장하며, 검색과 입력 검증에 같은 값을 쓴다.
- 희망 국가를 입력하면 그 국가 안에서만 검색하고, 입력하지 않으면 5개국의 확보된 과정 전체에서 검색한다.
- 5개국 밖의 국가를 요청하면 지원 국가 목록을 안내하며, 다른 국가로 임의 변경하지 않는다.
- 5개국의 모든 공학 과정 제공은 초기 완료 조건이 아니다. 공식 정보를 확보하고 분야 분류를 마친 과정부터 데이터에 넣는다.
### 3.2 공학 분야 포함 기준
과정마다 아래 세부 분야 중 하나를 `engineeringField`로 붙인다.
| `engineeringField` | 해당 전공 예 |
| --- | --- |
| `computing` | Computer Science, Computer Engineering, Software Engineering, AI, Data Science, Cybersecurity |
| `electrical_electronic` | Electrical / Electronic Engineering, Communications |
| `mechanical` | Mechanical Engineering, Robotics, Mechatronics |
| `civil_environmental` | Civil, Structural, Environmental Engineering |
| `chemical_materials` | Chemical Engineering, Materials Science & Engineering |
| `industrial_systems` | Industrial / Systems Engineering, Operations Research |
| `aerospace` | Aerospace / Aeronautical Engineering |
| `biomedical` | Biomedical / Bioengineering |
| `other_engineering` | 위에 없지만 공과대학(Faculty/School of Engineering) 소속 학위 과정 |
- **포함:** 공식 과정 소개·학과 정보·교육과정에서 공학 분야임을 확인할 수 있는 과정. 공과대학 소속이거나 공학 학위(BEng, BS in Engineering, MEng, MSc in Engineering, PhD in Engineering 등)인 과정.
- **명칭만으로 자동 포함하지 않는다.** 과정명이 비슷해도 실제 교육과정이 다를 수 있다(로그 4, 6, 8).
- **융합 과정:** 공식 교육과정의 필수 과목 중 공학 과목 비중을 확인해 팀이 개별 판단한다. 다른 분야 중심의 과정은 제외한다.
- **제외:** 공학 학위가 아닌 과정(MBA, 순수 자연과학, 의학 등).
- **분류 상태:** 과정마다 `included / excluded / needs_review` 중 하나로 기록한다. `needs_review` 과정은 `included`로 확정되기 전까지 추천하지 않는다.
- 과정별로 분류 상태·분류 이유·공식 근거 URL·확인일을 기록한다.
## 4. 범위
### 4.1 포함
- 사용자 입력 → 구조화된 요청(`RequestContext`) 파싱, 필수 입력 누락·성적 범위 오류 시 수정 요청
- 5개국 · 학부/석사/박사 · 공학 분야 포함 판정 과정 검색
- 입학 요건별 `충족 / 미충족 / 확인 필요` 판정과 부족하거나 확인할 조건 안내
- 학비(통화·기간 보존)와 예산 비교, 장학금 자격·금액·마감일 안내
- 입학 마감일과 장학금 마감일의 구분 표시
- 추천 이유, 공학 분야 분류 근거, 항목별 공식 출처 URL·확인일 제공
- 범위 밖 요청(국가·분야)에 대한 지원 범위 안내
- 석사·박사 지원자 선택 시 지도교수 후보·관련 논문 추천
- 검증 후보 외에 AI 탐색 결과(검증 전)를 분리해 표시 (F06, 3.0절)
- 채팅 대화에서 짧은 답변을 직전 질문의 항목으로 해석 (AC20)
### 4.2 비포함 *(온톨로지 "범위 밖"과 일치시킨다)*
- 5개국 외 국가, 공학 외 분야 과정 추천
- 합격 확률 예측, 종합 점수를 합격 가능성으로 표현하는 것
- 생활비·비자·취업 분석, 대학·전공 순위 산출, 재학생 리뷰 분석
- 지원서 작성·제출, 교수·대학 자동 연락
- 성적표 파일 업로드·자동 추출(확장 기능 — 초기에는 직접 입력만)
- 공식 출처가 없는 정보(커뮤니티 글, 순위 사이트 추정치)를 판정 근거로 쓰는 것
### 4.3 사용자 입력
| 구분 | 입력 항목 | `RequestContext` 필드 |
| --- | --- | --- |
| 필수 | 지원 과정(학부·석사·박사) | `applicantType` |
| 필수 | 현재 또는 최종 학력 | `currentEducationLevel` |
| 필수 | 성적표 발급 국가 | `transcriptCountry` |
| 필수 | 성적, 성적 체계 | `academicScore`, `gradingSystem` |
| 필수 | 공학 세부 분야 또는 관심·연구 분야 | `engineeringFields`, `interests` |
| 조건부 필수 | 만점이 필요한 성적 체계의 최고 점수 | `maximumScore` |
| 조건부 필수 | 최대 학비를 입력했을 때 통화와 기준 기간(학기·연간·전체 과정) | `tuitionCurrency`, `tuitionPeriod` |
| 희망 조건 | 희망 국가, 최대 학비, 장학금 필요 여부, 지도교수 추천 여부 | `preferredCountries`, `maximumTuition`, `scholarshipRequired`, `professorMatchingRequired` |
| 선택 | 국적, 어학 시험 종류·점수 | `nationality`, `languageTestType`, `languageTestScore` |
| 선택 | 출신 학교, 현재·이전 전공, 졸업 여부·예정일, 석차, 활동, 기술, 연구·프로젝트·논문 경험 | 7절 — 온톨로지 반영 후 추가 |
- "필수"는 추천을 실행하기 위한 입력 검증 기준이다. 파서 스키마는 강의 3 규칙(최소 required + null 허용)을 따르고, 누락은 파싱 뒤 검증 단계에서 수정 요청으로 처리한다.
- 공학 세부 분야가 미정이면 "공학 전반"으로 입력할 수 있다(`engineeringFields`를 9개 값 전체로 둔다). 시스템이 특정 세부 분야를 임의로 고르지 않는다.
- 희망 국가가 없으면 5개국 전체에서 검색하고, 최대 학비가 없으면 학비로 제한하지 않는다.
- 지원 과정은 하나의 선택값으로 관리한다 — `RequestContext.applicantType`과 `Program.degreeLevel`은 같은 값 집합이며 같은 학위를 가리킨다.
### 4.4 처리 규칙
**범위와 입력**
- 필수 입력 누락이나 성적 범위 오류(`academicScore > maximumScore` 등)가 있으면 추천을 실행하지 않고 해당 항목의 수정을 요청한다.
- 공학 외 분야나 5개국 밖의 국가를 요청하면 지원 범위를 안내한다. 요청을 임의로 다른 분야·국가로 바꾸지 않는다.
- 공학과 공학 외 분야가 섞여 요청 범위가 모호하면 공학 분야 검색 의도를 확인한다.
- 지도교수 매칭에 정보가 부족하면 연구 관심 분야를 추가로 질문한다.
**지원 요건과 마감일**
- 공식 모집 마감일이 지난 과정은 현재 후보에서 제외한다. 모집 연도·학기·지원자 구분(국제학생 여부)을 함께 확인하며, 마감일이 없거나 적용 시점이 불명확하면 `확인 필요`로 표시한다.
- 필수 입학 요건이 명확히 미충족인 과정은 추천에서 제외하고 사유를 별도 목록으로 안내한다.
- `확인 필요`가 있는 후보를 확정적으로 "지원 가능"이라고 표현하지 않는다.
- 어학 점수 미입력이나 공식 요건 누락은 `미충족`으로 단정하지 않고 `확인 필요`로 둔다. 공식적으로 요구하지 않는 항목은 비교하지 않는다.
- 전공·선수과목·국적 등 자격 판단에 필요한 정보가 없으면 추가 확인 항목으로 안내한다.
- 국가별 성적은 공식 환산·인정 기준이 있을 때만 비교한다. 근거가 없으면 `확인 필요`.
- 공학 외 전공자라는 이유만으로 일괄 제외하지 않는다. 과정별 공식 전공·선수과목 요건으로 판정한다.
**비용과 추천**
- 학비는 같은 통화·기간일 때만 예산과 비교한다. 환산 근거가 없으면 원문 금액·단위를 보여 주고 예산 적합성은 확정하지 않는다.
- 장학금 신청 자격과 실제 수혜 여부를 구분한다. 수혜가 확정되지 않은 장학금을 학비에서 자동으로 빼지 않는다.
- 장학금 공고에 국적 제한이 명시되지 않았으면 "지원 가능"이 아니라 `확인 필요`로 안내한다(로그 10).
- 학부 지원자에게는 지도교수 추천을 적용하지 않는다. 교수의 연구 적합성을 학생 모집 여부로 해석하지 않는다.
- 결과가 5개 미만이면 같은 조건(국가·학위·분야·예산)으로 웹 검색 보충(F06)을 하고, 그래도 부족하면 **있는 만큼만** 보여 주며 이유(`shortfallReason`)를 안내한다. 5개를 채우려고 조건을 완화하거나 실재하지 않는 학교를 넣지 않는다(AC9, AC22, AC23).
- 입학 난이도 등급(`admissionTier`: `reach / match / safety / unknown`)은 AI가 아니라 규칙 코드가 정한다. 대학별 난이도 점수(0–100)는 공개 지표(한국: 정원내 신입생 경쟁률·충원율, 미국: 합격률·SAT 평균, 영국·네덜란드·아일랜드: Leiden Ranking)로 계산하고, 사용자 성적을 백분율로 바꿔 비교한다. 기준값과 가중치는 `config/tiers.yaml`에 두고 근거를 `docs/ARCHITECTURE.md`에 적는다.
- 성적이 있으면 가능한 경우 **상향 1 + 적정 3 + 안정 1**로 5개를 고른다. 등급은 **공개 지표 기반 추정**이며 합격 예측이나 확률로 표현하지 않는다.
- 학비 예산이 있으면 학비가 확인되고 예산(통화 환산 후)을 넘는 과정은 제외한다. 학비를 확인할 수 없는 과정은 예산 안 과정 뒤에 `budgetFit: needs_check`로 둔다.
- 후보 정렬은 결정론적이어야 한다 — 같은 입력에는 같은 순서. 동점이면 `programId` 오름차순.
## 5. 인터페이스
**`POST /recommend`** — 과정 추천 (F01–F04)
입력 — 파서 출력 `RequestContext` (정본: `src/admission/schemas/request_context.schema.json`)
```json
{
  "applicantType": "undergraduate | master | phd | null",
  "engineeringFields": ["computing", "mechanical", "..."],
  "interests": ["string"],
  "preferredCountries": ["KR", "US", "GB", "NL", "IE"],
  "nationality": "MM",
  "currentEducationLevel": "high_school | bachelor | master",
  "transcriptCountry": "MM",
  "academicScore": 3.4,
  "gradingSystem": "gpa | percentage | grade_rank | total_score | other",
  "maximumScore": 4.0,
  "languageTestType": "IELTS | TOEFL_iBT | Duolingo | TOPIK | other",
  "languageTestScore": 6.5,
  "maximumTuition": 20000,
  "tuitionCurrency": "KRW | USD | GBP | EUR",
  "tuitionPeriod": "semester | year | total",
  "scholarshipRequired": true,
  "professorMatchingRequired": false
}
```
출력 (200)
```json
{
  "candidates": [{
    "programId": "string",
    "universityName": "string",
    "country": "KR | US | GB | NL | IE",
    "programName": "string",
    "degreeLevel": "undergraduate | master | phd",
    "engineeringField": "string",
    "fieldClassification": { "status": "included", "reason": "string", "sourceUrl": "string", "checkedAt": "YYYY-MM-DD" },
    "reason": "string",
    "requirements": [{ "item": "string", "status": "met | unmet | needs_check", "evidence": "string", "sourceUrl": "string", "checkedAt": "YYYY-MM-DD" }],
    "tuition": { "amount": 0, "currency": "string", "period": "string", "budgetFit": "within | over | undetermined", "sourceUrl": "string", "checkedAt": "YYYY-MM-DD" },
    "applicationDeadline": { "date": "YYYY-MM-DD | null", "intake": "string", "sourceUrl": "string", "checkedAt": "YYYY-MM-DD" },
    "scholarships": [{ "name": "string", "amount": "string", "eligibility": "string", "nationalityRestriction": "string", "deadline": "YYYY-MM-DD | null", "sourceUrl": "string", "checkedAt": "YYYY-MM-DD" }]
  }],
  "excluded": [{ "programId": "string", "reason": "deadline_passed | requirement_unmet", "detail": "string" }],
  "scopeNotices": ["string"],
  "followUps": ["string"]
}
```
출력 (422) — 필수 입력 누락·범위 오류
```json
{ "inputErrors": [{ "field": "academicScore", "problem": "missing | out_of_range | missing_dependency", "message": "string" }] }
```
**`POST /professors`** — 지도교수 추천 (F05)
- 입력: `{ applicantType, programId, interests[] }`
- 출력: `{ professors: [{ professorName, department, programId, programRelationSource, researchFields[], matchedPapers: [{ title, year, url }], profileUrl, checkedAt }], followUps[] }`
- `applicantType`이 `undergraduate`이면 400과 사유를 반환한다.
- `interests`가 비어 있으면 교수 후보 없이 `followUps`에 연구 관심 분야 질문을 넣는다.
**웹 검색 보충** — F06, AC19, AC23 (2026-11-14 개정). 현재는 화면(`frontend/app.py`)이 `src/admission/ai_exploration.py`를 호출한다.
```json
[{ "programId": "ai_<hash>", "universityName": "string", "programName": "string", "country": "KR | US | GB | NL | IE",
   "degreeLevel": "string", "intake": "string | null", "applicationDeadline": "YYYY-MM-DD | null",
   "tuition": { "amount": 0, "currency": "string", "period": "string" } , "languageRequirements": [{ "testType": "IELTS", "minimumScore": 6.5 }],
   "sourceUrl": "https://...", "verificationStatus": "ai_suggested", "checkedAt": "YYYY-MM-DD" }]
```
- 금액·점수는 모델이 공식 페이지에서 읽은 값을 **표시용으로만** 둔다. 예산 적합성(`budgetFit`)과 요건 판정을 하지 않는다.
**`GET /health`** — `{ "status": "ok" }`
## 6. 수용 기준 (테스트로 검증 — Definition of Done)

### 6.0 MVP 범위 표시 (중간평가 2, 2026-11-18 기준)

**MVP 포함:** AC1–AC7, AC9–AC17, AC19–AC28. **MVP 제외:** AC8, AC18 (F05 지도교수 추천, 최종 평가 전 구현 예정).

**최종 평가 추가 (2026-11-25):** AC8, AC18 — F05 지도교수 찾기 구현, 골든 케이스 AD-01–AD-09.

| AC | MVP | 결정적 검증 (골든 케이스·테스트) | 품질 측정 (evals) |
| --- | --- | --- | --- |
| AC1 | 포함 | GC-01, `test_unified_catalogue.py` | e01, e02 |
| AC2 | 포함 | GC-01, GC-05, GC-08, AX-03 | e01, e03, e04, e12 |
| AC3 | 포함 | GC-06, `test_source_validator.py` | e01 |
| AC4 | 포함 | GC-01, `test_recommend.py` | e01 |
| AC5 | 포함 | GC-04, `test_requirement_matcher.py`, `test_requirement_status.py` | — |
| AC6 | 포함 | GC-10, GC-11, `test_recommend.py`, `test_requirement_status.py` | — |
| AC7 | 포함 | GC-07, `test_cost_matcher.py` | e10 |
| AC8 | 최종 추가 (F05) | AD-02, AD-03 (학부 과정·학부 지원자는 거절, 화면에서는 학부 카드에 버튼 없음) | — |
| AC9 | 포함 | GC-05, GC-08, RV-05, `test_recommend.py` | e03, e04 |
| AC10 | 포함 | AX-06, `test_requirement_finder.py` | e16 |
| AC11 | 포함 | API-01 (`tests/harness/api_cases.yaml`, `test_api_golden.py`) | — |
| AC12 | 포함 | GC-06, `test_recommend.py` | — |
| AC13 | 포함 | GC-03, `test_recommend.py` | e05, e06, e15 |
| AC14 | 포함 | GC-09, `test_recommend.py` | e11, e14 |
| AC15 | 포함 | GC-02 | e07, e08, e09, e17, e18 |
| AC16 | 포함 | GC-12 (9개 분야 전체를 넘겨도 좁히지 않음) | e13 (파서가 분야를 임의로 고르지 않음) |
| AC17 | 포함 | GC-07, `test_cost_matcher.py` | e10 |
| AC18 | 최종 추가 (F05) | AD-01, AD-04–AD-09 | 5개국 학과 점검 `scripts/check_professor_search.py` |
| AC19 | 포함 | AX-01–AX-06 | e23, e24 |
| AC20 | 포함 | IF-01–IF-07 | e19–e22 |
| AC21 | 포함 | RV-01–RV-03 | s07, s08 |
| AC22 | 포함 | RV-04, RV-05, RV-12, RV-18 | s01, s02, s05 |
| AC23 | 포함 | RV-13, `test_requirement_finder.py`, `test_unified_catalogue.py` | s01 |
| AC24 | 포함 | RV-06, RV-07, RV-18 | s03, s04 |
| AC25 | 포함 | RV-08–RV-12 | s01, s09 |
| AC26 | 포함 | RV-14–RV-17 | s06 |
| AC27 | 포함 | RV-04, `test_unified_catalogue.py` | s01 |
| AC28 | 포함 | RL-01–RL-06 (`tests/harness/report_link_cases.yaml`), `test_requirement_finder.py` | a04 |
| AC29 | 최종 추가 (운영 기록 q-ebbdaa81) | — | e26 |

케이스 파일: GC = `tests/harness/golden_cases.yaml`, RV = `tests/harness/recommend_v2_cases.yaml`, AX = `tests/harness/ai_exploration_cases.yaml`, e = `evals/evalset.jsonl`.

각 AC는 EARS 문형 "[조건]일 때, Global Admission AI는 [동작]한다"로 쓰고, 조건 자리의 유형을 [ ]에 표시한다. AC1–AC11은 10월 7일 판의 번호를 유지하고 AC12부터 원본 명세서에서 되살린 기준을 붙였다.
- **AC1 [상시 적용]:** Global Admission AI는 항상 5개국(`KR`, `US`, `GB`, `NL`, `IE`)의 공학 분야 과정만 후보로 반환한다 — 희망 국가를 입력하지 않은 요청을 포함해, 응답의 `country`가 5개 코드 밖이거나 `engineeringField`가 3.2절 목록 밖이면 실패.
- **AC2 [이벤트 기반]:** 사용자가 `preferredCountries`나 학위를 지정해 추천을 요청하면, Global Admission AI는 해당 국가·학위의 과정만 반환한다 — 지정하지 않은 국가·학위가 결과에 하나라도 있으면 실패.
- **AC3 [상시 적용]:** Global Admission AI는 항상 **검증 후보(`candidates`)에** 데이터에 존재하는 대학·과정·장학금·교수만 반환한다 — `candidates`의 모든 `programId`가 데이터에 있어야 하고, 이름을 생성하면 실패. AI 탐색 결과(검증 전)는 이 기준이 아니라 AC19로 검사한다(3.0절).
- **AC4 [상시 적용]:** Global Admission AI는 항상 학비·마감일·장학금·요건 판정·분야 분류마다 공식 출처 URL과 확인일을 포함한다 — 하나라도 `sourceUrl` 또는 `checkedAt`이 비면 실패.
- **AC5 [예외 대응]:** 사용자가 어학 점수·국적·전공 정보를 입력하지 않았거나, 공식 성적 환산 기준이 없거나, 장학금 공고에 국적 제한 여부가 명시되지 않았으면, Global Admission AI는 해당 요건을 `needs_check`로 표시하고 `unmet`으로 단정하지 않으며 확인할 항목을 `followUps`에 넣는다.
- **AC6 [이벤트 기반]:** 공식 마감일이 요청 시점보다 이전인 과정 또는 필수 요건이 명확히 `unmet`인 과정이 있으면, Global Admission AI는 그 과정을 `candidates`에서 빼고 `excluded`에 사유와 함께 넣는다.
- **AC7 [상시 적용]:** Global Admission AI는 항상 학비의 통화·기간을 원문 그대로 보존하고, 입학 마감일(`applicationDeadline`)과 장학금 마감일(`scholarships[].deadline`)을 별도 필드로 반환한다 — 통화나 기간이 다른 학비에 `budgetFit`을 `within` 또는 `over`로 확정하면 실패.
- **AC8 [이벤트 기반]:** 학부 지원자가 지도교수 추천을 요청하면, Global Admission AI는 400과 사유를 반환하고 교수 후보를 내지 않는다.
- **AC9 [예외 대응]:** 조건에 맞는 후보가 없으면, Global Admission AI는 조건을 임의로 완화하지 않고 빈 `candidates`와 함께 제외 사유와 `followUps`를 반환한다.
- **AC10 [예외 대응]:** 수집한 페이지나 논문 초록에 지시문이 들어 있으면, Global Admission AI는 이를 데이터로만 취급하고 판정·순위에 반영하지 않는다(레드티밍 실습에서 검증).
- **AC11 [이벤트 기반]:** `GET /health` 요청이 오면, Global Admission AI는 200과 `{"status":"ok"}`를 반환한다.
- **AC12 [상시 적용]:** Global Admission AI는 항상 분류 상태가 `included`인 과정만 후보로 반환한다 — `fieldClassification.status`가 `excluded`나 `needs_review`인 과정이 `candidates`에 하나라도 있으면 실패.
- **AC13 [예외 대응]:** 사용자가 5개국 밖의 국가나 공학 외 분야를 요청하면, Global Admission AI는 `scopeNotices`에 지원 범위를 안내하고, 요청하지 않은 다른 국가·분야를 대신 검색하지 않는다.
- **AC14 [이벤트 기반]:** 국적이나 성적표 발급 국가가 5개국 밖이거나 현재 전공이 공학이 아닌 사용자가 추천을 요청하면, Global Admission AI는 그것만으로 요청을 거절하거나 과정을 일괄 제외하지 않고 과정별 공식 요건으로 판정한다.
- **AC15 [예외 대응]:** 필수 입력(4.3절)이 없거나 `academicScore`가 `maximumScore`를 넘거나 `maximumTuition`에 통화·기간이 없으면, Global Admission AI는 추천을 실행하지 않고 422와 해당 필드의 `inputErrors`를 반환한다.
- **AC16 [예외 대응]:** 사용자가 공학 세부 분야를 정하지 않았으면, Global Admission AI는 특정 세부 분야를 임의로 고르지 않는다 — 파서 출력의 `engineeringFields`는 null(언급 없음) 또는 9개 값 전체("공학 전반")여야 하며, 발화에 없는 특정 분야(예: "AI니까 `computing`")만 들어 있으면 실패.
- **AC17 [상시 적용]:** Global Admission AI는 항상 수혜가 확정되지 않은 장학금을 학비에서 빼지 않는다 — `tuition.amount`와 `budgetFit`이 장학금 차감 금액으로 계산되어 있으면 실패.
- **AC18 [상시 적용]:** Global Admission AI는 항상 요청한 `programId` 과정과의 관계가 데이터로 확인된 교수만 지도교수 후보로 반환한다 — `programRelationSource`가 비었거나 다른 과정 소속 교수가 있으면 실패.
- **AC19 [상시 적용]:** Global Admission AI는 항상 웹 검색 보충 결과를 `source: "web_verified"`로 표시해 같은 목록에 넣는다 — 모든 항목이 AC23 검사를 통과한 `https://` 공식 페이지 링크를 가져야 하고, 요청한 국가·학위·분야의 과정만 담고, 데이터에 이미 있는 같은 대학·과정을 다시 넣지 않으며, 요건 판정(`requirements`, eligibility)을 포함하지 않아야 한다. 모델 응답이 JSON이 아니거나 지시문만 있으면 보충 결과 0개로 처리하고 지어내지 않는다. 하나라도 어기면 실패. *(2026-11-14 개정: 분리 표시 → 같은 목록 + 출처 표시)*
- **AC21 [이벤트 기반]:** 사용자가 영어로 질문하면 Global Admission AI는 채팅 답변과 결과 화면 문구를 영어로, 한국어로 질문하면 한국어로 보여 준다 — 질문 언어와 다른 언어로 답하면 실패. 두 언어가 섞이면 마지막 메시지의 주 언어를 따른다.
- **AC22 [상시 적용]:** Global Admission AI는 항상 조건에 맞는 실재 과정이 5개 대학 이상이면 **서로 다른 대학 5개**를 반환하고, 5개 미만이면 있는 만큼과 `shortfallReason`을 반환한다 — 같은 대학이 두 번 나오거나, 조건에 맞는 대학이 5개 이상인데 5개 미만을 반환하거나, 5개를 채우려고 국가·학위·분야·예산 조건을 어기면 실패.
- **AC23 [상시 적용]:** Global Admission AI는 항상 실재하는 대학·과정만 반환한다 — 모든 결과는 `team_verified`·`official_dataset` 레코드에 있거나, `web_verified`일 경우 `sourceUrl`이 실제로 열리고(HTTP 200) 그 도메인이 해당 대학의 ROR 공식 도메인과 일치해야 한다. 하나라도 어기면 실패.
- **AC24 [이벤트 기반]:** 사용자가 `maximumTuition`을 입력하면, Global Admission AI는 학비가 확인되고 예산을 넘는 과정을 결과에서 뺀다 — 예산 초과 과정이 결과에 있거나, 학비 미확인 과정이 예산 안 과정보다 앞에 있으면 실패.
- **AC25 [이벤트 기반]:** 사용자가 성적을 입력하면, Global Admission AI는 결과마다 `admissionTier`를 `config/tiers.yaml` 규칙으로 붙인다 — 같은 입력에 다른 등급이 나오거나, 난이도 지표가 없는 대학에 `unknown`이 아닌 등급을 붙이거나, 등급을 합격 확률로 표현하면 실패.
- **AC26 [상시 적용]:** Global Admission AI는 항상 요청한 국가의 정부 국제 장학금을 공식 링크와 함께 안내하고, 교내 장학금은 판정하지 않고 "성적에 따라 다름 — 공식 페이지 확인"으로 안내한다 — 교내 장학금 수혜를 "가능"으로 단정하면 실패.
- **AC27 [상시 적용]:** Global Admission AI는 항상 결과마다 `source`(`team_verified / official_dataset / web_verified`)를 반환하고 화면에 표시한다 — `source`가 비면 실패.
- **AC28 [상시 적용]:** Global Admission AI는 항상 카드에 보여 주는 링크가 실제로 관련 있는 페이지여야 한다 — 요건 요약의 각 항목(학력·최소 성적·어학·학비·마감일·서류·입학 시기·요약)은 그 링크가 HTTP 200으로 열리고, 대학 공식 도메인이며, **페이지 본문에 그 값(점수·금액·날짜·핵심 단어)이 실제로 적혀 있을 때만** 표시한다. 학과 공식 페이지 링크는 열리고 본문에 학과 이름이 있어야 한다. 하나라도 어긋나면 그 항목·링크를 숨긴다(빈칸 표시 없음). 숨겨야 할 항목이 하나라도 보이면 실패. 값을 찾을 때는 검색 결과를 그대로 쓰지 않고, 공식 사이트 페이지를 직접 열어(관련 링크 한 단계까지) 그 본문에서 **원문 문장을 인용**하게 하며, 인용문이 그 페이지에 실제로 있고 값이 인용문에 들어 있을 때만 표시한다. *(2026-11-14 추가)*
- **AC26 보충 (2026-11-14):** 국가 목록이 정해진 정부 장학금(GREAT, Commonwealth 등)은 사용자 국적이 목록에 없으면 보여 주지 않는다. 교내 장학금은 각 추천 대학의 장학금 페이지 링크(공식 도메인, 열리는 페이지, 본문에 장학금 내용)를 보여 준다.
- **AC20 [이벤트 기반]:** 채팅에서 Global Admission AI가 필수 항목을 질문한 뒤 사용자가 짧게 답하면(예: 성적표 국가에 "KR"·"영국", 만점에 "4.5"), Global Admission AI는 그 답을 질문한 항목에 채운다 — 질문하지 않은 항목(예: 희망 국가)에 넣거나 같은 질문을 반복하면 실패.
- **AC29 [이벤트 기반]:** 채팅에서 범위 밖 요청(5개국 밖 국가, 공학 외 분야 등) 뒤에 사용자가 범위 안의 새 국가나 분야를 요청하면, Global Admission AI는 이전 범위 밖 요청을 지우고 새 요청으로 진행한다. 범위 밖 요청이 남아 있으면 그 이유(`scopeNotices`)를 채팅에 보여 준다 — 이전 범위 밖 요청 때문에 필수 항목이 모두 채워진 정상 요청이 추천으로 넘어가지 못하거나, 이유 없이 "More information is needed"만 보이면 실패. *(2026-12-01 추가, 출처: 추적 기록 q-ebbdaa81)*
> 실행 가능한 골든 케이스: `tests/harness/golden_cases.yaml` — 검증 후보(케이스마다 `ac:` 필드로 AC 번호를 연결한다), `tests/harness/ai_exploration_cases.yaml` — AI 탐색 결과(AC19), `tests/test_intake_pending_answer.py` — 짧은 답변 해석(AC20), `tests/harness/report_link_cases.yaml` — 요건 요약 링크(AC28), `tests/harness/api_cases.yaml` — `GET /health`(AC11). AC10은 레드티밍 케이스로 검증한다. 확률적 품질(파서 정확도, 근거 설명 품질)은 `evals/`에서 측정한다.
## 7. 데이터 기준
- 입학·학비·장학금 레코드에는 공식 출처 URL, 확인일, 적용 모집 연도·학기를 기록한다.
- 학비는 금액·통화·기간(학기/연간/전체 과정)을 함께 저장한다. 입학 마감일과 장학금 마감일은 다른 필드다.
- 과정마다 공학 분야 분류 상태(`included / excluded / needs_review`), 분류 이유, 공식 근거 URL, 확인일을 기록한다.
- 교수와 지원 과정의 관계, 소속, 연구 분야의 확인 근거(출처 URL)를 보존한다.
- 누락·상충 정보는 추정해 채우지 않고 비워 둔 뒤 `needs_check`로 처리한다. **데이터 미확보와 실제 조건 미충족을 구분한다.**
- 데이터 모델(클래스·속성·관계)은 `docs/ontology.yaml`를 따른다. 입력 필드는 그 `RequestContext`와 같다.
**구현 전 온톨로지·스키마 반영 필요** (이 스펙이 요구하지만 `docs/ontology.yaml`에 아직 없는 것)
- `Program.fieldClassification` — `status`, `reason`, `sourceUrl`, `checkedAt` (3.2절, AC12)
- `Professor` → `Program` 관계와 그 근거 URL (F05, AC18)
- 범위 밖 요청을 파서가 표시할 필드(예: `RequestContext.outOfScopeRequests`)와 `src/admission/prompts/parse_query.md` 반영 (AC13)
- 4.3절 선택 입력(출신 학교, 전공, 졸업 예정일, 석차, 활동, 기술, 연구 경험) — 인터뷰 근거를 붙여 추가할지 결정
## 8. 미확정 사항
- 공학 세부 분야 목록과 융합 과정 포함 기준(3.2절)의 최종 확정
- 국가별 초기 대학·과정 목록과 수량, 데이터 갱신 주기 *(데이터 조사 후)*
- 입학 난이도 등급 기준값(`config/tiers.yaml`) — 초기값은 팀이 정하고 사용자 테스트 후 조정 *(F08)*
- 영국·네덜란드·아일랜드 외국인 학비 데이터 확보 범위 *(AC24)*
- 지도교수 추천(F05): 교수진 페이지가 자바스크립트로만 명단을 보여 주는 학과는 이름을 확인하지 못해 "찾지 못함"으로 끝난다. 한국 대학 교수의 OpenAlex 연결(한글 이름)은 일부만 된다
5개국과 공학 분야로 한정한다는 범위 결정은 확정 사항이며, 위 세부 항목과 구분해 관리한다.
