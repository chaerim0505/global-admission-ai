
"""Bilingual Admission AI sample frontend."""
import os
import html
import json
import sqlite3
from pathlib import Path

import streamlit as st

from translations import KO
from admission_2027_panel import show_2027_panel
import requests

def _secret(name: str, default: str) -> str:
    """Read a Streamlit secret, falling back to the environment when no secrets.toml exists (local runs)."""
    try:
        return st.secrets.get(name, os.getenv(name, default))
    except Exception:  # StreamlitSecretNotFoundError when running locally without secrets.toml
        return os.getenv(name, default)


API_BASE_URL = _secret("API_BASE_URL", "http://127.0.0.1:8001").rstrip("/")
# show_official_search()의 프롬프트를 바꾸면 올린다(추적 기록에 남는 버전).
OFFICIAL_SEARCH_PROMPT_VERSION = "official_search v2"  # v2 (2026-12-02): GPA as minimum/scale, one test per line


ROOT = Path(__file__).resolve().parents[1]

# AI 탐색(검증 전) 규칙은 백엔드 패키지 한 곳에서 관리한다 (SPEC AC19).
import sys  # noqa: E402

if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from admission.ai_exploration import ExplorationTimeout, explore_programmes  # noqa: E402
from admission.chat_summary import (  # noqa: E402
    build_summary,
    merge_previous_context,
    unsupported_countries,
    unsupported_message,
)
from admission import trace  # noqa: E402
from admission.requirement_compare import compare, matched_conditions, read_minimums  # noqa: E402
from admission.ui_status import account_error, error_message  # noqa: E402
from admission.recommend_v2 import (  # noqa: E402
    detect_language,
    load_catalogue as _load_catalogue,
    official_domains,
    recommend as recommend_v2,
    scholarships_for,
    web_results_from_gemini,
)


@st.cache_resource(show_spinner=False)
def load_unified_catalogue() -> list[dict]:
    return _load_catalogue()
DATABASE_PATH = ROOT / "database" / "admission_catalogue.sqlite"

COUNTRIES = {
    "KR": "South Korea",
    "US": "United States",
    "GB": "United Kingdom",
    "NL": "Netherlands",
    "IE": "Ireland",
}

DEGREES = {
    "undergraduate": "Undergraduate",
    "master": "Master",
    "phd": "PhD",
}

EDUCATION = {
    "high_school": "High school",
    "bachelor": "Bachelor",
    "master": "Master",
}

FIELDS = {
    "computing": "Computing",
    "electrical_electronic": "Electrical & Electronic",
    "mechanical": "Mechanical",
    "civil_environmental": "Civil & Environmental",
    "chemical_materials": "Chemical & Materials",
    "industrial_systems": "Industrial & Systems",
    "aerospace": "Aerospace",
    "biomedical": "Biomedical",
    "other_engineering": "Other engineering",
}

GRADING = {
    "gpa": "GPA",
    "percentage": "Percentage",
    "grade_rank": "Grade rank",
    "total_score": "Total score",
    "other": "Other",
}

PERIODS = {
    "year": "Year",
    "semester": "Semester",
    "total": "Total",
}

CSS = "<style>" + (Path(__file__).parent / "style.css").read_text(encoding="utf-8") + "</style>"

_CARD_KEYS: set[str] = set()


def trace_user() -> str | None:
    """Who is asking, for the trace pseudonym (the address itself is never stored)."""
    return (st.session_state.get("auth_user") or {}).get("email")


def show_request_id(request_id: str | None) -> None:
    """Small line under a result so a request can be found in logs/trace.jsonl,
    with a way for the user to report that this result looks wrong (kept as a trace record)."""
    if not request_id:
        return
    st.caption(f"{t('Request id')}: `{request_id}`")
    with st.expander("🚩 " + t("Report a problem with this result")):
        note = st.text_area(t("What looks wrong?"), key=f"report_text_{request_id}", max_chars=500)
        if st.button(t("Send report"), key=f"report_btn_{request_id}"):
            import time as _time

            trace.log_request("report", started=_time.perf_counter(), user=trace_user(),
                              input={"about": request_id, "text": note.strip()}, outcome="user_report")
            st.success(t("Thank you. The report was saved with this request id."))


def card_key(prefix: str, value) -> str:
    """Unique container key; Streamlit turns it into the CSS class st-key-card-... (see style.css)."""
    import re
    base = "card-" + prefix + "-" + re.sub(r"[^A-Za-z0-9_-]", "-", str(value or "x"))[:60]
    key, n = base, 1
    while key in _CARD_KEYS:
        n += 1
        key = f"{base}-{n}"
    _CARD_KEYS.add(key)
    return key



# Follow-up questions keyed by field, in English; t() gives the Korean version (AC21).
FOLLOW_UP_QUESTIONS = {
    "applicantType": "Which degree are you applying for: undergraduate, master's or PhD?",
    "currentEducationLevel": "What is your current or highest level of education?",
    "transcriptCountry": "Which country issued your transcript?",
    "academicScore": "What is your current or final school grade?",
    "gradingSystem": "Which grading system is it: GPA, percentage, grade or total score?",
    "maximumScore": "What is the maximum possible score for that grade?",
    "interests": "Which engineering field or research area are you interested in?",
    "engineeringFields": "Which engineering field are you interested in?",
    "tuitionCurrency": "What currency is your maximum tuition in? e.g. EUR, USD, KRW",
    "tuitionPeriod": "Is your maximum tuition per semester, per year or for the whole programme?",
    "maximumTuition": "What is the most tuition you can afford?",
}


WORLD_COUNTRIES = json.loads(
    (ROOT / "data" / "reference" / "countries.json").read_text(encoding="utf-8")
)["countries"]
WORLD_NAMES = {c["code"]: c for c in WORLD_COUNTRIES}


def country_name(code: str | None) -> str:
    """Country name in the current language, with its code (for pickers)."""
    if not code:
        return ""
    item = WORLD_NAMES.get(code)
    if not item:
        return code
    name = item["ko"] if st.session_state.get("ui_language") == "ko" else item["en"]
    return f"{name} ({code})"


def t(text: str) -> str:
    """Translate an interface label into the selected language."""
    if st.session_state.get("ui_language") == "ko":
        return KO.get(text, text)
    return text


def safe(value: object) -> str:
    """Escape text before inserting it into HTML."""
    if value is None:
        value = t("Not recorded")
    return html.escape(str(value))


def label(text: str) -> str:
    """Translate and escape an HTML label."""
    return safe(t(text))


def choice(
    title: str,
    options: dict,
    key: str,
    default: str,
) -> str:
    """Show translated choices while preserving internal values."""
    if key not in st.session_state:
        st.session_state[key] = default

    return st.selectbox(
        t(title),
        list(options),
        format_func=lambda value: t(options[value]),
        key=key,
    )



def load_programs() -> list[dict]:
    """Load integrated programme data."""
    integrated = ROOT / "data" / "programs_integrated.json"

    if integrated.is_file():
        data = json.loads(integrated.read_text(encoding="utf-8"))

        if isinstance(data, list):
            return data

        if isinstance(data, dict) and isinstance(data.get("programs"), list):
            return data["programs"]

        raise ValueError("Invalid integrated programme data")

    if not DATABASE_PATH.is_file():
        raise FileNotFoundError(DATABASE_PATH)

    uri = DATABASE_PATH.resolve().as_uri() + "?mode=ro"

    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            "SELECT * FROM programs ORDER BY programName, degreeLevel, programId"
        ).fetchall()

    programs = [dict(row) for row in rows]

    for program in programs:
        program["engineeringFields"] = json.loads(
            program["engineeringFields"]
        )

    return programs


def show_ajou_cost_references(reference: dict, degree: str) -> list[dict]:
    """Show guide figures without treating them as programme prices or awards."""
    st.markdown(f'**{t("Tuition reference")}**')
    st.caption(t(
        "The guide lists 2026 fees. Confirm the programme rate and billing period for 2027."
    ))
    engineering_rates = [
        rate
        for rate in reference["tuitionCategories"]
        if rate["field_of_study"] == "Engineering"
    ]
    for rate in engineering_rates:
        currency = rate["currency"]
        st.write(
            f'{t("Engineering tuition")}: {currency} {rate["tuition_amount"]:,} · '
            f'{t("Entrance fee")}: {currency} {rate["entrance_fee_amount"]:,}'
        )

    st.markdown(f'**{t("Scholarship references")}**')
    st.caption(t("Check the official conditions and deadlines for each award."))
    awards = reference["scholarships"]
    guide_degree = {"master": "master", "phd": "doctoral"}[degree]
    for award in awards:
        st.write(award["name"])
        for benefit in award.get("benefits", []):
            if benefit["degree"] == guide_degree:
                coverage = benefit["tuition_coverage_percent"]
                st.write(f'{t("Tuition coverage")}: {coverage}%')
        if award.get("applicant_stage") == "continuing_students":
            st.caption(t("For continuing students after the first semester."))
        if award.get("selection", {}).get("department_recommendation_required"):
            st.caption(t("Department recommendation and committee selection apply."))
        for tier in award.get("benefit_tiers", []):
            minimum = tier.get("TOPIK_minimum_level")
            level = f"≥ {minimum}" if minimum else f'= {tier["TOPIK_exact_level"]}'
            waiver = tier["entrance_fee_waiver_percent"]
            st.write(f'TOPIK {level} · {t("Entrance fee waiver")}: {waiver}%')
        if award.get("required_language_institute"):
            st.caption(t("Requires qualifying study at Ajou’s Korean Language Institute."))

    return engineering_rates + awards


def show_admission_evidence(program_id: str) -> None:
    """Display linked draft evidence without judging eligibility."""
    if show_2027_panel(ROOT, program_id):
        return
    catalogue_path = ROOT / "data" / "catalogue" / "evidence.json"
    catalogue = json.loads(catalogue_path.read_text(encoding="utf-8"))
    if program_id in catalogue:
        item = catalogue[program_id]
        ko = st.session_state.get("ui_language") == "ko"
        st.info("과정 운영 근거를 확인했습니다. 상세 지원 자격과 현재 모집 여부는 확인이 필요합니다." if ko else "Programme existence is documented. Detailed eligibility and current availability still need checking.")
        st.markdown(f'[{"대학 공식 출처" if ko else "Official university source"}]({item["sourceUrl"]})')
        st.caption(("출처 확인일: " if ko else "Source checked: ") + item["checkedAt"])
        if item["admissionRoute"] == "research":
            st.warning("연구과정입니다. 지도교수, 연구계획, 재원 및 모집 공고에 따라 지원 경로가 달라집니다. 현재 모집 중이라는 뜻은 아닙니다." if ko else "Research route: check supervisors, proposals, funding and vacancies. This listing does not imply an open position.")
        for label in (["학력·성적 요건", "어학 요건", "필수 제출 서류", "모집 일정", "학비·장학금"] if ko else ["Academic requirements", "Language requirements", "Required documents", "Application dates", "Tuition and scholarships"]):
            st.write("• " + label + (": 확인 필요 — 공식 출처 참고" if ko else ": needs checking — consult the official source"))
        return
    path = ROOT / "data" / "sample" / "ajou_program_details.json"

    if not path.is_file():
        st.info(
            "Linked admission details are not available."
            if st.session_state.get("ui_language") != "ko"
            else "연결된 입학 정보가 없습니다."
        )
        return

    korean = st.session_state.get("ui_language") == "ko"

    try:
        package = json.loads(path.read_text(encoding="utf-8"))
        matches = [
            item
            for item in package["programDetails"]
            if item["programId"] == program_id
        ]

        if len(matches) != 1:
            st.warning(
                "No unique admission record was found."
                if not korean
                else "일치하는 입학 정보 하나를 찾을 수 없습니다."
            )
            return

        detail = matches[0]
        education = detail["educationRequirement"]
        language = detail["languageRequirement"]
        department = detail["department"]

        st.caption(
            "Draft evidence from the admissions guide. "
            "Check Ajou for updates. Applicant eligibility has not been assessed."
            if not korean
            else "모집요강의 초안 정보입니다. "
            "최신 공지는 아주대학교에서 확인해 주세요. 지원 자격 충족 여부는 판단하지 않았습니다."
        )

        eligibility = detail.get("basicEligibility", [])
        if eligibility:
            st.markdown(f'**{t("Basic eligibility routes")}**')
            st.caption(t("Meet all conditions under one of the listed routes."))
            for rule in eligibility:
                for number, route in enumerate(rule["alternatives"], start=1):
                    st.write(f'{t("Route")} {number}')
                    for condition in route["conditions"]:
                        st.write(f"• {condition}")

        st.markdown("**학력 요건**" if korean else "**Education requirement**")
        degree_labels = {
            "bachelor": "학사" if korean else "Bachelor",
            "master": "석사" if korean else "Master",
        }
        required = degree_labels.get(
            education["required_degree"],
            education["required_degree"],
        )
        st.write(
            f"필요 학위: {required}"
            if korean
            else f"Required degree: {required}"
        )
        st.write(
            f"학위 취득 기한: {education['degree_completion_deadline']}"
            if korean
            else f"Degree completion deadline: {education['degree_completion_deadline']}"
        )

        st.markdown("**어학 요건**" if korean else "**Language requirement**")
        st.write(
            f"어학 그룹: {language['language_group']}"
            if korean
            else f"Language group: {language['language_group']}"
        )

        for test in language["accepted_tests"]:
            minimum = test.get("minimum_score", test.get("minimum_level"))
            st.write(f"• {test['test']}: ≥ {minimum}")

        if language["language_group"] == "A":
            st.caption(
                "These are alternatives; all tests are not required. "
                "An English-medium education exception may apply under "
                "the guide's stated conditions."
                if not korean
                else "시험들은 대체 가능한 선택지이며 모두 제출할 필요는 없습니다. "
                "모집요강의 조건에 따라 영어 수업 이수 증빙 예외가 적용될 수 있습니다."
            )
        else:
            st.caption(
                "TOPIK is required for this group. Some departments or "
                "majors may require a higher level."
                if not korean
                else "이 그룹은 TOPIK이 필요합니다. 일부 학과·전공은 "
                "더 높은 급수를 요구할 수 있습니다."
            )

        st.markdown(
            "**교수 사전 연락**" if korean else "**Professor pre-contact**"
        )
        required_contact = department["professor_precontact_required"]
        st.write(
            ("필수" if required_contact else "이 기록에서는 필수로 표시되지 않음")
            if korean
            else (
                "Required"
                if required_contact
                else "Not marked as required in this record"
            )
        )

        deadlines = detail.get("deadlines", [])
        if deadlines:
            st.markdown(f'**{t("Application schedule")}**')
            events = {
                "online_application": "Online application",
                "document_submission": "Document receipt",
            }
            for deadline in deadlines:
                event = deadline["event"]
                opens = deadline["opens_at_local"].replace("T", " ")
                closes = deadline["deadline_at_local"].replace("T", " ")
                st.write(
                    f'{t(events.get(event, event))}: {opens} – {closes} '
                    f'({deadline["timezone"]})'
                )
            st.caption(t("The university must receive the documents by the deadline."))
            st.link_button(
                t("Official Ajou schedule"),
                "https://ajou.ac.kr/gs_eng/admission/schedule.do",
            )

        st.markdown(
            "**제출 서류 목록**" if korean else "**Document checklist**"
        )
        st.caption(
            "Document names below retain the source-data language. "
            "Check the official guide for originals, translations, and exceptions."
            if not korean
            else "아래 서류명은 원문 데이터의 언어로 표시합니다. "
            "원본, 번역 및 예외 요건은 공식 모집요강에서 확인해 주세요."
        )

        documents = detail["requiredDocuments"]
        for document in documents:
            st.write(f"• {document['document_name']}")
            st.caption(
                f'{document["requirement_condition"]} {document["preparation_notes"]}'
            )

        cost_sources = show_ajou_cost_references(
            package["universityReferenceData"], detail["degreeLevel"]
        )

        st.markdown("**출처 기록**" if korean else "**Source references**")
        records = [education, language, department, *eligibility, *deadlines]
        records.extend(documents + cost_sources)
        source_pages = {
            (record["source_file"], record["source_pdf_page"])
            for record in records
        }
        for filename, page in sorted(source_pages):
            st.caption(f"{filename} · PDF {page}")

    except (OSError, ValueError, KeyError, TypeError) as error:
        st.error(
            "Unable to read linked admission details."
            if not korean
            else "연결된 입학 정보를 읽을 수 없습니다."
        )
        st.code(str(error))




def show_card(program: dict) -> None:
    """Display programme information. Empty fields are hidden."""
    def filled(value):
        return value is not None and value != ""

    def display(value):
        return str(value) if filled(value) else "-"

    # (label, lines) for fields that have data
    fields = []
    missing = []

    gpa = program.get("minimumGpa")
    scale = program.get("minimumGpaScale")
    if filled(gpa):
        fields.append(("Minimum GPA", [f"{gpa} / {scale}" if scale else str(gpa)]))
    else:
        missing.append("GPA")

    languages = [
        f"{item.get('testType', 'Test')}: {item.get('minimumScore')}"
        for item in (program.get("languageRequirements") or [])
        if filled(item.get("minimumScore"))
    ]
    if languages:
        fields.append(("Language requirements", languages))
    else:
        missing.append("language scores")

    tuition = program.get("tuition")
    amount = tuition.get("amount") if isinstance(tuition, dict) else None
    if isinstance(amount, (int, float)):
        fields.append((
            "Tuition fee",
            [f"{amount:,.0f} {tuition.get('currency', '')} / {tuition.get('period', '')}"],
        ))
    else:
        missing.append("tuition")

    deadline = program.get("applicationDeadline")
    if filled(deadline):
        fields.append(("Application deadline", [str(deadline)]))
    else:
        missing.append("deadline")

    scholarships = [
        item.get("name", "Scholarship")
        for item in (program.get("scholarships") or [])
    ]
    if scholarships:
        fields.append(("Scholarships", scholarships))

    requirement = program.get("academicRequirementText")
    if filled(requirement):
        fields.append(("Academic requirement", [str(requirement)]))

    with st.container(border=True, key=card_key("detail", program.get("programId"))):
        st.subheader(program.get("universityName", "University"))
        st.markdown(f"**{program.get('programName', 'Programme')}**")

        country = COUNTRIES.get(
            program.get("country"), program.get("country", "")
        )
        degree = DEGREES.get(
            program.get("degreeLevel"), program.get("degreeLevel", "")
        )
        meta = [country, degree]
        if filled(program.get("intake")):
            meta.append(f"Intake: {program.get('intake')}")
        st.caption(" · ".join(str(m) for m in meta if m))

        if fields:
            left, right = st.columns(2)
            for index, (label, lines) in enumerate(fields):
                with (left if index % 2 == 0 else right):
                    st.markdown(f"**{label}**")
                    for line in lines:
                        st.write(line)

        if program.get("verificationStatus") == "ai_suggested":
            st.info(
                "Found by Gemini web search. Admission eligibility "
                "has not yet been assessed."
            )
        else:
            st.info(
                "Catalogue match only. Admission eligibility "
                "has not yet been assessed."
            )

        url = str(program.get("sourceUrl") or "")
        if missing:
            note = ", ".join(missing)
            note = note[0].upper() + note[1:]
            if url.startswith("https://"):
                st.caption(f"{note}: please check the [official source]({url}).")
            else:
                st.caption(f"{note}: please check the university's official website.")
        elif url.startswith("https://"):
            st.markdown(f"[Official source]({url})")

        st.caption(
            f"Record status: "
            f"{display(program.get('verificationStatus'))} · "
            f"Checked: {display(program.get('checkedAt'))}"
        )


def submit_search() -> None:
    """Validate stored inputs and save the last successful search."""
    state = st.session_state
    errors = []

    transcript = (state.get("transcript") or "").strip().upper()
    nationality = (state.get("nationality") or "").strip().upper()
    score = state["score"]
    maximum = state["maximum"]

    if transcript not in WORLD_NAMES:
        errors.append("Choose the country that issued your transcript.")

    if score is None:
        errors.append("Enter your academic score.")

    if state["grading"] in ("gpa", "total_score"):
        if maximum is None or maximum <= 0:
            errors.append("Enter a maximum score greater than zero.")
        elif score is not None and score > maximum:
            errors.append("Your score cannot exceed the maximum score.")

    if (
        state["grading"] == "percentage"
        and score is not None
        and score > 100
    ):
        errors.append("A percentage score cannot exceed 100.")

    if state["test"] != "none" and state["test_score"] is None:
        errors.append("Enter a score for your selected language test.")

    if state["test"] == "none" and state["test_score"] is not None:
        errors.append("Select the language test for your score.")

    state["input_errors"] = errors
    state["saved_notice"] = not errors

    if errors:
        return

    state["search"] = {
        "applicantType": state["degree"],
        "currentEducationLevel": state["education"],
        "transcriptCountry": transcript,
        "nationality": nationality or None,
        "academicScore": score,
        "gradingSystem": state["grading"],
        "maximumScore": maximum,
        # Nothing selected = all engineering fields / all five countries (SPEC 3.1, AC16).
        "engineeringFields": list(state["fields"]) or list(FIELDS),
        "interests": (
            (state.get("agent_context") or {}).get("interests")
        ),
        "preferredCountries": list(state["countries"]) or list(COUNTRIES),
        "maximumTuition": state["budget"],
        "tuitionCurrency": state["currency"],
        "tuitionPeriod": state["period"],
        "languageTestType": (
            None if state["test"] == "none" else state["test"]
        ),
        "languageTestScore": state["test_score"],
        "scholarshipRequired": state["scholarship"],
    }


def form_values() -> dict:
    """Values already entered in the right-hand form, in chat-context field names.

    Typed values (country, scores, fields, countries, budget, test score) count as soon as they
    are filled. Drop-down values have defaults, so they count only after the user has saved the
    form with "Find sample programmes".
    """
    state = st.session_state
    values = {
        "transcriptCountry": state.get("transcript") or None,
        "nationality": state.get("nationality") or None,
        "academicScore": state.get("score"),
        "maximumScore": state.get("maximum"),
        "engineeringFields": list(state.get("fields") or []),
        "preferredCountries": list(state.get("countries") or []),
        "maximumTuition": state.get("budget"),
        "languageTestScore": state.get("test_score"),
    }
    if state.get("search"):
        values.update({
            "applicantType": state.get("degree"),
            "currentEducationLevel": state.get("education"),
            "gradingSystem": state.get("grading"),
            "tuitionCurrency": state.get("currency"),
            "tuitionPeriod": state.get("period"),
            "languageTestType": None if state.get("test") in (None, "none") else state.get("test"),
        })
    return values


def send_message() -> None:
    """Send a chat message to Intake Agent and update form values."""
    import requests

    state = st.session_state
    message = state.get("chat_draft", "").strip()

    if not message:
        return

    history = state.setdefault("chat_history", [])
    history.append({
        "role": "user",
        "text": message,
    })

    # AC21: answer in the language the user writes in (runs in the Send callback,
    # before the language selector widget is drawn).
    state["ui_language"] = detect_language(
        [item["text"] for item in history if item["role"] == "user"],
        default=state.get("ui_language", "en"),
    )

    request_id = trace.new_request_id()
    state["last_chat_request_id"] = request_id
    try:
        response = requests.post(
            f"{API_BASE_URL}/agent/run",
            headers={"X-Request-Id": request_id},
            json={
                "text": message,
                # Chat answers plus what is already in the form, so the chat does not ask again (D2).
                "previousContext": merge_previous_context(state.get("agent_context"), form_values()),
            },
            timeout=(10, 120),
        )
        response.raise_for_status()
        result = response.json()

        state["intake_result"] = result
        context = result.get("context") or {}
        state["agent_context"] = context

        # Match API fields to Streamlit widget keys.
        field_mapping = {
            "applicantType": "degree",
            "currentEducationLevel": "education",
            "transcriptCountry": "transcript",
            "nationality": "nationality",
            "academicScore": "score",
            "gradingSystem": "grading",
            "maximumScore": "maximum",
            "engineeringFields": "fields",
            "preferredCountries": "countries",
            "maximumTuition": "budget",
            "tuitionCurrency": "currency",
            "tuitionPeriod": "period",
            "languageTestType": "test",
            "languageTestScore": "test_score",
            "scholarshipRequired": "scholarship",
        }

        allowed_choices = {
            "degree": set(DEGREES),
            "education": set(EDUCATION),
            "grading": set(GRADING),
            "fields": set(FIELDS),
            "countries": set(COUNTRIES),
            "currency": {"KRW", "USD", "GBP", "EUR"},
            "period": set(PERIODS),
            "test": {
                "none",
                "IELTS",
                "TOEFL_iBT",
                "Duolingo",
                "TOPIK",
                "other",
            },
        }

        numeric_keys = {
            "score",
            "maximum",
            "budget",
            "test_score",
        }

        for api_field, ui_field in field_mapping.items():
            value = context.get(api_field)

            if value is None:
                continue

            if ui_field in ("fields", "countries"):
                if not isinstance(value, list):
                    continue
                value = [
                    item
                    for item in value
                    if item in allowed_choices[ui_field]
                ]

            elif ui_field in allowed_choices:
                if value not in allowed_choices[ui_field]:
                    continue

            elif ui_field in numeric_keys:
                try:
                    value = float(value)
                except (TypeError, ValueError):
                    continue

                if value < 0:
                    continue

            elif ui_field in ("transcript", "nationality"):
                value = str(value).strip().upper()
                if value not in WORLD_NAMES:
                    continue

            state[ui_field] = value

        language = state.get("ui_language", "en")
        outside = unsupported_countries(context.get("preferredCountries"))
        notices = [unsupported_message([country_name(c) for c in outside], language)] if outside else []

        if result.get("stage") == "recommendation":
            # Same calculation as the Results tab, so the chat and the cards always agree (D2).
            submit_search()
            if state.get("input_errors"):
                lines = notices + [t(error) for error in state["input_errors"]]
            else:
                outcome, web_notice = compute_recommendations(state["search"])
                lines = notices + [build_summary(
                    outcome["results"], bool(outcome["shortfallReason"]), language, web_notice,
                )]
            assistant_text = "\n".join(lines)

        else:
            follow_ups = result.get("followUps") or []
            questions = []

            for item in follow_ups:
                if isinstance(item, dict):
                    field = item.get("field")
                    question = (
                        t(FOLLOW_UP_QUESTIONS[field])
                        if field in FOLLOW_UP_QUESTIONS
                        else item.get("question")
                    )
                    if question:
                        questions.append(question)
                elif isinstance(item, str):
                    questions.append(item)

            # AC29: say why the request stopped when it is outside the service scope
            scope_notices = [n for n in result.get("scopeNotices") or [] if n]
            questions = notices + scope_notices + questions
            if questions:
                assistant_text = "\n".join(questions)
            else:
                assistant_text = t("More information is needed. Please check the conditions on the right.")

        history.append({
            "role": "assistant",
            "text": assistant_text,
        })

    except requests.HTTPError as error:
        # 422: the server rejected the request; name the fields so the user (and the trace) can tell why
        fields = []
        try:
            fields = [".".join(str(p) for p in item.get("loc", [])[1:]) for item in error.response.json().get("detail", [])]
        except Exception:
            pass
        history.append({
            "role": "assistant",
            "text": f"{t('The server could not read this request')} (HTTP {error.response.status_code})"
                    + (f": {', '.join(f for f in fields if f)}" if fields else ""),
        })
    except requests.RequestException as error:
        history.append({
            "role": "assistant",
            "text": f"{t('Could not reach the server')}: {error}",
        })

    except (ValueError, TypeError, KeyError) as error:
        history.append({
            "role": "assistant",
            "text": f"{t('Could not read the assistant response')}: {error}",
        })

    state["chat_draft"] = ""


def show_conversation() -> None:
    """Show conversation history above a message composer."""
    st.subheader(t("Tell us about your plans"))
    st.caption(t("Describe what you want to study and where."))

    history = st.session_state.setdefault("chat_history", [])

    with st.container(height=470, border=False):
        if not history:
            st.markdown(
                f"""
<div class="chat-empty">
<div class="chat-empty-icon">✦</div>
<h3>{label("Start by telling us about your study plans.")}</h3>
<p>{label("Your messages will appear here.")}</p>
</div>
""",
                unsafe_allow_html=True,
            )

        for message in history:
            is_user = message["role"] == "user"
            speaker = t("You") if is_user else "Global Admission AI"
            bubble_class = (
                "user-bubble" if is_user else "assistant-bubble"
            )
            text = (
                t(message["text"])
                if message.get("translate")
                else message["text"]
            )

            st.markdown(
                f"""
<div class="chat-speaker">{safe(speaker)}</div>
<div class="chat-bubble {bubble_class}">{safe(text)}</div>
""",
                unsafe_allow_html=True,
            )

    with st.form("message_composer", border=True):
        message_column, send_column = st.columns(
            [5, 1],
            vertical_alignment="bottom",
        )

        with message_column:
            st.text_input(
                t("Your message"),
                placeholder=t("Add information or corrections…"),
                label_visibility="collapsed",
                key="chat_draft",
            )

        with send_column:
            st.form_submit_button(
                t("Send"),
                type="primary",
                use_container_width=True,
                on_click=send_message,
            )

    show_request_id(st.session_state.get("last_chat_request_id"))
    st.caption(
        "Intake Agent가 대화에서 조건을 추출하고 "
        "오른쪽 입력 폼에 자동 반영합니다."
        if st.session_state.get("ui_language") == "ko"
        else (
            "The Intake Agent extracts information from your "
            "messages and updates the form automatically."
        )
    )


def show_input(programs) -> None:
    """Render inputs with stable keys so language switches preserve values."""
    left, right = st.columns([0.9, 1.25], gap="large")

    with left:
        show_conversation()

    with right:
        st.subheader(t("Your conditions"))
        st.caption(
            t("Complete the form to explore the sample catalogue.")
        )

        with st.container(border=True, key="card-conditions"):
            a, b = st.columns(2)

            with a:
                choice("Degree", DEGREES, "degree", "master")

                st.selectbox(
                    t("Country that issued your transcript"),
                    list(WORLD_NAMES),
                    index=None,
                    placeholder=t("Type or choose a country"),
                    format_func=country_name,
                    key="transcript",
                )

                st.number_input(
                    t("Academic score"),
                    min_value=0.0,
                    value=None,
                    step=0.1,
                    key="score",
                )

            with b:
                choice(
                    "Current / highest education",
                    EDUCATION,
                    "education",
                    "bachelor",
                )

                choice(
                    "Grading system",
                    GRADING,
                    "grading",
                    "gpa",
                )

                st.number_input(
                    t("Maximum score, if applicable"),
                    min_value=0.0,
                    value=None,
                    step=0.1,
                    key="maximum",
                )

            if "fields" not in st.session_state:
                st.session_state["fields"] = []

            if "countries" not in st.session_state:
                st.session_state["countries"] = []

            st.multiselect(
                t("Engineering fields"),
                list(FIELDS),
                format_func=lambda value: t(FIELDS[value]),
                key="fields",
                placeholder=t("Leave empty to search all engineering fields."),
            )

            st.caption(
                t("All engineering fields in Korea, the US, the UK, the Netherlands and Ireland.")
            )

            st.multiselect(
                t("Preferred countries"),
                list(COUNTRIES),
                format_func=lambda value: t(COUNTRIES[value]),
                key="countries",
                placeholder=t("Leave empty to search all five countries."),
            )

            a, b = st.columns(2)

            with a:
                st.number_input(
                    t("Maximum tuition — optional"),
                    min_value=0.0,
                    value=None,
                    step=1000.0,
                    key="budget",
                )

                st.selectbox(
                    t("Tuition currency"),
                    ["KRW", "USD", "GBP", "EUR"],
                    key="currency",
                )

                st.selectbox(
                    t("Nationality — optional"),
                    list(WORLD_NAMES),
                    index=None,
                    placeholder=t("Type or choose a country"),
                    format_func=country_name,
                    key="nationality",
                )

            with b:
                choice(
                    "Tuition period",
                    PERIODS,
                    "period",
                    "year",
                )

                tests = {
                    "none": "Not provided",
                    "IELTS": "IELTS",
                    "TOEFL_iBT": "TOEFL_iBT",
                    "Duolingo": "Duolingo",
                    "TOPIK": "TOPIK",
                    "other": "Other",
                }

                choice(
                    "Language test — optional",
                    tests,
                    "test",
                    "none",
                )

                st.number_input(
                    t("Language score — optional"),
                    min_value=0.0,
                    value=None,
                    step=0.5,
                    key="test_score",
                )

            st.checkbox(
                t("I need a scholarship"),
                key="scholarship",
            )

            st.caption(
                t("Advisor matching: use Find professors on a master's or PhD result card.")
            )

            st.button(
                t("Find sample programmes →"),
                type="primary",
                use_container_width=True,
                on_click=submit_search,
                key="find_programmes",
            )

        for error in st.session_state.get("input_errors", []):
            st.error(t(error))

        if st.session_state.get("saved_notice"):
            st.success(
                t("Conditions saved. Open the Results tab above.")
            )




SOURCE_LABELS = {
    "team_verified": "Official admission guide (team checked)",
    "official_dataset": "Government open data",
    "web_verified": "Found by web search",
}
TIER_LABELS = {
    "reach": "Reach",
    "match": "Match",
    "safety": "Safety",
    "unknown": "Difficulty not available",
}
def program_domains(program: dict) -> tuple[str, ...]:
    found = official_domains(program.get("universityNameEnglish") or program["universityName"], program.get("country"))
    domains = [d for d in [program.get("officialDomain"), *found] if d]
    return tuple(dict.fromkeys(d.lower().removeprefix("www.") for d in domains))


def official_link_ok(url: str, domains: tuple[str, ...]) -> str | None:
    """Real official page for this link (redirects followed), or None if it is off-site or does not open."""
    from admission.requirement_finder import _on_domain, fetch_page_text, resolve_url

    url = resolve_url(url.rstrip(".,);"))
    if not _on_domain(url, domains, check_alias=True):
        return None
    status, _ = fetch_page_text(url)
    return url if status == 200 else None


def official_link_noting_blocked(url: str, domains: tuple[str, ...], blocked: list[str],
                                 unanswered: set | None = None) -> str | None:
    """official_link_ok, and an official page that refuses automatic reading (403) is noted in `blocked`.

    A blocked page is never used to confirm a fact; it is only offered as a link for the user to open.
    """
    from admission.requirement_finder import _on_domain, fetch_page_text, resolve_url

    url = resolve_url(url.rstrip(".,);"))
    if not _on_domain(url, domains, check_alias=True):
        return None
    status, _ = fetch_page_text(url)
    if status == 403 and url not in blocked:
        blocked.append(url)
    if status is None and unanswered is not None:
        unanswered.add(url)  # no answer at all (time-out or refused connection)
    return url if status == 200 else None


def clean_report_links(text: str, domains: tuple[str, ...], blocked: list[str] | None = None,
                       unanswered: set | None = None) -> str:
    """Keep each fact only with an official link whose page actually states it."""
    from admission.requirement_finder import fetch_page_text, keep_supported_facts
    blocked = [] if blocked is None else blocked
    return keep_supported_facts(text, lambda u: official_link_noting_blocked(u, domains, blocked, unanswered),
                                lambda url: fetch_page_text(url)[1],
                                lambda url: page_link(url).removeprefix(" · "))


OFFICIAL_SEARCH_TIMEOUT_MS = 120_000  # the card gives up after this (feedback 1-3)
OFFICIAL_SEARCH_GEMINI_MS = 90_000


def research_official_site(program: dict, english: bool, unknown_site: str) -> dict:
    """Gemini researches the programme on the official site; every link and fact is then checked.

    Runs in a background thread (see show_official_search), so it must not use st.* or t():
    messages it may need are passed in. Returns the result stored for the card.
    """
    import os

    from dotenv import load_dotenv
    from google import genai
    from google.genai import types

    from admission.requirement_finder import grounding_urls

    load_dotenv(ROOT / ".env")
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
    if not api_key:
        raise ValueError("GEMINI_API_KEY is missing.")

    domains = program_domains(program)
    if not domains:
        raise ValueError(unknown_site)
    university = program.get("universityNameEnglish") or program.get("universityName", "")
    degree = {"undergraduate": "undergraduate (bachelor's)", "master": "master's", "phd": "PhD"}.get(
        program.get("degreeLevel"), program.get("degreeLevel", ""))
    start = program.get("programPageUrl") or f"https://{domains[0]}"
    language = "English" if english else "Korean"

    prompt = f"""You are an international university admissions research assistant.
Research this programme for an INTERNATIONAL applicant, using ONLY the university's official website
({", ".join(domains)} and their subdomains), including its admission guide (prospectus / 모집요강) PDFs.

University: {university}
Programme: {program.get("programName")}
Degree: {degree}
Start from: {start}

Write these sections:

## Academic requirements
Required qualification, minimum GPA if published, country-specific rules for international applicants.

## English / language requirements
IELTS, TOEFL iBT, TOPIK, Duolingo or other tests with minimum scores, and which admission year it applies to.

## Tuition fees
Amount, currency, per year or semester, international student tuition.

## Scholarships
Each scholarship for international students: name, what it gives, conditions.

## Application deadlines
Intake and exact dates if published.

## Official sources
The official pages you used.

Rules:
- After each fact, put the URL of the official page where that exact fact is written, in full
  (https://...). For a scholarship, use the page of that scholarship; for tuition, the fees page.
  A fact without such a link will be removed.
- Only official university pages. No blogs, agents, rankings or document-sharing sites.
- Do not invent anything. If a section is not on the official site, leave that section out.
  Do not write "NOT VERIFIED" or "not found".
- Do not convert grades or predict admission.
- Write a minimum GPA as minimum/scale exactly as the page gives it (e.g. 3.0/4.0), and each test with its
  overall minimum score (e.g. IELTS 6.5, TOEFL iBT 90), one fact per line.
- Write in {language}."""

    # the model gets 90 s; the rest of OFFICIAL_SEARCH_TIMEOUT_MS is for checking the links it gave
    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=OFFICIAL_SEARCH_GEMINI_MS))
    response = client.models.generate_content(
        model=model, contents=prompt,
        config=types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())], temperature=0),
    )
    blocked: list[str] = []
    unanswered: set = set()
    text = clean_report_links(response.text or "", domains, blocked, unanswered)
    citations = []
    for url in dict.fromkeys(grounding_urls(response)):
        good = official_link_noting_blocked(url, domains, blocked, unanswered)
        if good and good not in citations:
            citations.append(good)
    return {"text": text, "sources": citations, "model": model, "blocked": blocked[:6], "unanswered": len(unanswered)}


@st.cache_resource
def search_pool():
    """Threads for the official searches, shared by all sessions of this app."""
    from concurrent.futures import ThreadPoolExecutor

    return ThreadPoolExecutor(max_workers=4, thread_name_prefix="official-search")


def log_official_search(program: dict, english: bool, started: float, done: dict, outcome: str | None = None) -> str:
    facts = [line for line in (done.get("text") or "").splitlines() if line.strip() and not line.lstrip().startswith("#")]
    return trace.log_request(
        "requirements", started=started, user=trace_user(),
        input={"programId": program.get("programId"), "university": program.get("universityName"),
               "programme": program.get("programName"), "language": "en" if english else "ko"},
        results={"facts": len(facts), "sources": done.get("sources") or [], "blocked": done.get("blocked") or [],
                 "unanswered": done.get("unanswered") or 0},
        outcome=outcome or ("error" if done.get("error") else
                            ("facts_shown" if facts or done.get("sources") else "no_fact_confirmed")),
        error=done.get("errorType"), prompt_version=OFFICIAL_SEARCH_PROMPT_VERSION)


@st.fragment(run_every=2)
def official_search_progress(program: dict, uid: str, english: bool) -> None:
    """While a search runs: elapsed time and a Cancel button; the rest of the page stays usable.

    Polls every 2 seconds. A finished search is stored and the page redrawn; after
    OFFICIAL_SEARCH_TIMEOUT_MS the search is given up with a message (feedback 1-3: time-out and cancel).
    """
    import time

    job_key, state_key = "official_job_" + uid, "official_search_" + uid
    job = st.session_state.get(job_key)
    if not job:
        return
    future, elapsed = job["future"], time.perf_counter() - job["started"]
    if future.done() or elapsed * 1000 > OFFICIAL_SEARCH_TIMEOUT_MS:
        if future.done():
            try:
                done = future.result()
            except Exception as error:
                known = error_message(error)
                done = {"error": t(known) if known else str(error), "errorType": type(error).__name__}
        else:  # the request may still be running; its late answer is ignored
            done = {"error": t("The official site search took too long and was stopped. Please press the button again."),
                    "errorType": "TimeoutError"}
        done["requestId"] = log_official_search(program, english, job["started"], done)
        st.session_state[state_key] = done
        del st.session_state[job_key]
        st.rerun()
    left, right = st.columns([4, 1])
    left.info(f"⏳ {t('Searching official university admission requirements...')} ({elapsed:.0f}s)")
    if right.button(t("Cancel"), key="official_cancel_" + uid):
        future.cancel()  # stops it if it has not started; a running request finishes and is ignored
        log_official_search(program, english, job["started"], {}, outcome="cancelled")
        del st.session_state[job_key]
        st.rerun()


def show_official_search(program: dict) -> None:
    """Button on each card: Gemini researches the official site and writes a report (demo flow).

    Every link in the report and every citation is checked: it must open (HTTP 200) on the
    university's official domain. Links that fail are removed, never shown as "not found".
    The search runs in the background with a Cancel button and a time limit.
    """
    import hashlib
    import time

    uid = hashlib.sha256(str(program.get("programId", program)).encode()).hexdigest()[:16]
    state_key, job_key = "official_search_" + uid, "official_job_" + uid
    english = st.session_state.get("ui_language") != "ko"

    if st.session_state.get(job_key):
        official_search_progress(program, uid, english)
        return

    if st.button("🔎 " + t("Search official admission requirements"), key="official_btn_" + uid,
                 help=t("Takes up to 2 minutes. You can cancel while it runs.")):
        st.session_state.pop(state_key, None)
        future = search_pool().submit(research_official_site, program, english,
                                      t("Official university website is not known for this result."))
        st.session_state[job_key] = {"future": future, "started": time.perf_counter()}
        st.rerun()

    result = st.session_state.get(state_key)
    if not result:
        return
    show_request_id(result.get("requestId"))
    if result.get("error"):
        st.error(result["error"])
        return
    st.markdown("### " + t("AI Admission Requirements Research"))
    st.caption("Gemini · " + result.get("model", "") + " · " + t("Each fact is shown only with the official page that states it."))
    if not (result.get("text") or "").strip() and not result.get("sources"):
        # every fact was removed: no official page could be opened to confirm it
        if result.get("blocked"):
            # the pages exist (403) but refuse automatic reading: offer them, show no unconfirmed fact
            st.info(t("This university's website does not allow automatic checking, so no fact is shown. "
                      "Please open the official pages below."))
            for url in result["blocked"]:
                st.markdown("- 🏛 " + page_link(url).removeprefix(" · "))
        elif result.get("unanswered"):
            st.info(t("The university's website did not answer our server (some sites limit access from abroad), "
                      "so no fact is shown. Please use the University website link above."))
        else:
            st.info(t("No fact could be confirmed on an official page. The university's website may block "
                      "automatic checking. Please use the University website link above."))
        return
    show_comparison(result.get("text", ""))
    with st.expander(t("Full research notes"), expanded=False):
        st.markdown(result.get("text", ""))
    if result.get("sources"):
        st.markdown("**" + t("Official pages used") + "**")
        for url in result["sources"]:
            st.markdown("- " + page_link(url).removeprefix(" · "))


def v2_context(context: dict) -> dict:
    """Search context for recommend_v2: a grade tier only when the score has a numeric scale."""
    ctx = dict(context)
    grading = context.get("gradingSystem")
    if grading == "percentage":
        ctx["maximumScore"] = 100
    elif grading not in ("gpa", "total_score"):
        ctx["academicScore"] = None
    return ctx


def page_link(url: str | None) -> str:
    """The page address itself as a clickable link, e.g. grad.uw.edu/admission/apply."""
    if not url:
        return ""
    from urllib.parse import urlparse
    parts = urlparse(url)
    text = (parts.hostname or "").removeprefix("www.") + parts.path.rstrip("/")
    if len(text) > 60:
        text = text[:57] + "..."
    return f" · 🔗 [{text}]({url})"


def show_requirement_summary(program: dict) -> None:
    """Short summary of what the applicant needs; each line has its official link. Empty items are hidden."""
    sources = program.get("requirementSources") or {}
    team_link = program.get("sourceUrl") if program.get("academicRequirementText") else None

    def link(field):
        return page_link(sources.get(field) or team_link)

    lines = []
    if program.get("summary"):
        lines.append(f"{safe(program['summary'])}{link('summary')}")
    academic = program.get("academicRequirement") or program.get("academicRequirementText")
    if academic:
        lines.append(f"🎓 **{t('Education')}**: {safe(academic)}{link('academicRequirement')}")
    if program.get("minimumGpa") is not None:
        scale = program.get("minimumGpaScale")
        gpa = f"{program['minimumGpa']:g}" + (f" / {scale:g}" if scale else "")
        lines.append(f"📈 **{t('Minimum GPA')}**: {gpa}{link('minimumGpa')}")
    languages = [f"{x.get('testType')} {x.get('minimumScore'):g}" for x in program.get("languageRequirements") or []
                 if isinstance(x.get("minimumScore"), (int, float))]
    if languages:
        lines.append(f"🗣 **{t('Language')}**: {', '.join(languages)}{link('languageRequirements')}")
    tuition = program.get("tuition") or {}
    if isinstance(tuition.get("amount"), (int, float)):
        tuition_link = link("tuition") if sources.get("tuition") else page_link(program.get("sourceUrl"))
        lines.append(f"💰 **{t('Tuition')}**: {tuition['amount']:,.0f} {tuition.get('currency', '')} / "
                     f"{t(tuition.get('period') or 'year')}{tuition_link}")
    if program.get("applicationDeadline"):
        lines.append(f"📅 **{t('Deadline')}**: {safe(program['applicationDeadline'])}{link('applicationDeadline')}")
    documents = program.get("requiredDocuments") or []
    if documents:
        lines.append(f"📎 **{t('Documents')}**: {safe(', '.join(documents))}{link('requiredDocuments')}")
    if program.get("intake"):
        lines.append(f"🗓 **{t('Intake')}**: {safe(program['intake'])}{link('intake')}")
    if program.get("scholarshipPageUrl"):
        lines.append(f"🏅 **{t('University scholarships')}**{page_link(program['scholarshipPageUrl'])}")
    for line in lines:
        st.markdown(line)


COMPARE_NAMES = {"academic": "Grade", "language": "Language", "deadline": "Deadline"}


def score_text(value: float) -> str:
    """3.0, 4.5, 7.0 (one decimal below 10) and 90, 100 (whole numbers above)."""
    return f"{value:.1f}" if value < 10 else f"{value:g}"


def chip(text: str, kind: str = "ok") -> str:
    return f'<span class="chip-{kind}">{safe(text)}</span>'


def show_matched_conditions(program: dict) -> None:
    """Green badges for the conditions this result was filtered on, and one grey line for the rest.

    The catalogue has no minimum grade, language score or deadline for any programme, so these are
    named as "not in this data" rather than shown as "needs checking" one by one (feedback 1-3).
    """
    context = v2_context(st.session_state.get("search") or {})
    matched = matched_conditions(program, context)
    chips = []
    if matched["country"]:
        chips.append(chip("✅ " + t(COUNTRIES.get(matched["country"], matched["country"]))))
    if matched["degree"]:
        chips.append(chip("✅ " + t({"undergraduate": "Undergraduate", "master": "Master", "phd": "PhD"}
                                    .get(matched["degree"], matched["degree"]))))
    for field in matched["fields"]:
        chips.append(chip("✅ " + t(FIELDS.get(field, field))))
    tuition = program.get("tuition") or {}
    if matched["budget"]:
        amount = (f" · {tuition['amount']:,.0f} {tuition.get('currency', '')}/{t(tuition.get('period') or 'year')}"
                  if isinstance(tuition.get("amount"), (int, float)) else "")
        chips.append(chip("✅ " + t("Within your budget") + amount))
    if chips:
        st.markdown('<div class="chips">' + "".join(chips) + "</div>", unsafe_allow_html=True)

    if matched["grade_used"]:
        grade = t("Grade: used only for the difficulty tier") + f" ({t(TIER_LABELS[program['admissionTier']])})"
    elif context.get("academicScore") is None:
        grade = t("Grade: not entered, not used")
    else:
        grade = t("Grade: this university has no difficulty indicator, not used")
    import hashlib
    uid = hashlib.sha256(str(program.get("programId", program)).encode()).hexdigest()[:16]
    if st.session_state.get("official_search_" + uid):  # already searched: the comparison below says the rest
        st.caption(grade)
        return
    st.caption(grade + " · " + t("Language and deadline: not in this data, not used for ranking. "
                                 "Press 🔎 below to find them on the official pages and compare."))


def show_comparison(report: str) -> None:
    """Applicant vs. requirements found in the checked report (each value with its official link)."""
    context = v2_context(st.session_state.get("search") or {})
    rows, missing = compare(read_minimums(report), context)
    if not rows and not missing:
        return
    st.markdown("**" + t("Your conditions vs. official requirements") + "**")
    for row in rows:
        link = page_link(row["url"])
        if row["item"] == "academic":
            value = f"{t('Minimum GPA')} {score_text(row['minimum'])} / {score_text(row['scale'])}"
            mine = f" · {t('yours')} {score_text(float(row['yours']))}" if row["yours"] is not None else ""
        elif row["item"] == "language":
            value = f"{row['test']} {score_text(row['minimum'])} {t('or higher')}"
            mine = f" · {t('yours')} {score_text(float(row['yours']))}" if row["yours"] is not None else ""
        else:
            value, mine = row["text"], ""
        if row["status"] == "value":
            label = "📅 " if row["item"] == "deadline" else ""
            head = f"{label}**{t(COMPARE_NAMES[row['item']])}**"
        else:
            kind = "ok" if row["status"] == "met" else "no"
            head = chip(("✅ " if kind == "ok" else "❌ ") + t(COMPARE_NAMES[row["item"]]), kind)
        st.markdown(f"{head} {safe(value)}{safe(mine)}{link}", unsafe_allow_html=True)
    if missing:
        st.caption(t("Not found on the official pages") + ": " + ", ".join(t(COMPARE_NAMES[m]) for m in missing)
                   + " → " + t("check on the university website"))
    st.caption(t("Shown only when the official page actually states the value. "
                 "Different grade scales or another test are shown without a verdict."))


def show_recommendation_card(program: dict) -> None:
    """Result card: what the applicant needs, with official links (SPEC F02, F08, AC24, AC25, AC27)."""
    english = st.session_state.get("ui_language") != "ko"
    university = (program.get("universityNameEnglish") if english else None) or program.get("universityName")
    with st.container(border=True, key=card_key("prog", program.get("programId"))):
        st.markdown(f"### {safe(university)}")
        country = t(COUNTRIES.get(program.get("country"), program.get("country") or ""))
        degree = t({"undergraduate": "Undergraduate", "master": "Master", "phd": "PhD"}.get(program.get("degreeLevel"), ""))
        badges = []
        if program.get("admissionTier"):
            badges.append(t(TIER_LABELS[program["admissionTier"]]))
        st.markdown(
            f"**{safe(program.get('programName'))}** · {country} · {degree}"
            + ("  " + " ".join(f"`{b}`" for b in badges) if badges else "")
        )

        show_matched_conditions(program)
        show_requirement_summary(program)

        sources = program.get("requirementSources") or {}
        program_page = program.get("programPageUrl") or next(iter(sources.values()), None)
        if not program_page and (program.get("source") in ("team_verified", "web_verified")
                                 or program.get("academicRequirementText")):
            program_page = program.get("sourceUrl")
        st.caption(t("Summary from the official site. Each link opens the page where it is written."))
        links = []
        if program_page:
            links.append(f"📄 **{t('Official programme page')}**{page_link(program_page)}")
        elif program.get("officialDomain"):
            links.append(f"[🏛 {t('University website')}](https://{program['officialDomain']})")
        if program.get("sourceUrl") and program.get("sourceUrl") != program_page:
            links.append(f"[📊 {t(SOURCE_LABELS.get(program.get('source'), 'Data source'))}]({program['sourceUrl']})")
        st.markdown(" · ".join(links))
        if program.get("difficultyPercentile") is not None:
            st.caption(f"{t('Difficulty index')} {program['difficultyPercentile']:.0f}/100 · {t(program.get('difficultyBasis') or '')}")
        show_official_search(program)
        show_professor_search(program)


def show_professor_search(program: dict) -> None:
    """Button on master's and PhD cards: professors from the department's official faculty page (F05, AC8, AC18).

    Found on demand for this programme only, so it works for any university in the results.
    Only people whose names are written on the official page are shown, each with that page.
    """
    import hashlib
    import os

    from dotenv import load_dotenv

    from admission.faculty import (
        AdvisorNotAllowed, candidate_pages, check_faculty_page, department_page, find_professors, gemini_extract_people, gemini_faculty_pages,
        readable_page_text, remember_pages,
    )
    from admission.openalex import research_for
    from admission.requirement_finder import _download

    if program.get("degreeLevel") not in ("master", "phd"):
        return  # AC8: no advisor matching for undergraduate programmes
    uid = hashlib.sha256(str(program.get("programId", program)).encode()).hexdigest()[:16]
    state_key = "professor_search_" + uid

    if st.button("👩‍🏫 " + t("Find professors for this programme"), key="professor_btn_" + uid):
        import time as _time
        started = _time.perf_counter()
        try:
            load_dotenv(ROOT / ".env")
            from google import genai

            api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
            model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
            if not api_key:
                raise ValueError("GEMINI_API_KEY is missing.")
            domains = program_domains(program)
            if not domains:
                raise ValueError(t("Official university website is not known for this result."))
            from google.genai import types as genai_types

            client = genai.Client(api_key=api_key, http_options=genai_types.HttpOptions(timeout=60_000))
            # finding the right page with Google Search takes longer than copying names from it
            search_client = genai.Client(api_key=api_key, http_options=genai_types.HttpOptions(timeout=120_000))
            search_errors: list = []
            with st.spinner(t("Looking for the department's official faculty page...")):
                result = find_professors(
                    program, st.session_state.get("search"),
                    find_pages=lambda p: candidate_pages(
                        p, lambda q: gemini_faculty_pages(search_client, model, q, domains), on_error=search_errors.append,
                        links_of=lambda url: list(_download(url)[2])),
                    check=lambda url: check_faculty_page(url, domains),
                    fetch=readable_page_text,
                    extract=lambda text, p: gemini_extract_people(client, model, text, p),
                    research=research_for,
                )
            remember_pages(program, result["facultyPages"])
            result["homePage"] = f"https://{domains[0]}"
            unanswered = [a for a in result.get("tried") or [] if a["result"] == "page did not answer"]
            if not result["found"] and result.get("tried") and len(unanswered) < len(result["tried"]) \
                    and not result.get("blockedPages") and not result.get("openedPages"):
                result["departmentPage"] = department_page(result["tried"], lambda u: check_faculty_page(u, domains))
            if search_errors:
                last = str(search_errors[-1])
                print(f"[professor search] web search: {last}", flush=True)
                if any(code in last for code in ("402", "429", "RESOURCE_EXHAUSTED")):
                    result["searchQuota"] = True  # out of Gemini credit or quota, not slow
                else:
                    result["searchSlow"] = True
            st.session_state[state_key] = result
        except AdvisorNotAllowed:
            st.session_state[state_key] = {"error": t("Advisor matching is only for master's and PhD applicants.")}
        except Exception as error:
            message = str(error)
            print(f"[professor search] {type(error).__name__}: {message}", flush=True)
            if "429" in message or "402" in message or "RESOURCE_EXHAUSTED" in message:
                message = t("Gemini API quota exceeded. Please try again later.")
            elif isinstance(error, ExplorationTimeout) or "504" in message or "DEADLINE_EXCEEDED" in message:
                message = t("Web search is taking too long right now. Please try again in a moment.")
            st.session_state[state_key] = {"error": message, "errorType": type(error).__name__}
        from admission.faculty import PROMPT_VERSION as FACULTY_PROMPT_VERSION
        done = st.session_state[state_key]
        done["requestId"] = trace.log_request(
            "professors", started=started, user=trace_user(),
            input={"programId": program.get("programId"), "university": program.get("universityName"),
                   "programme": program.get("programName"),
                   "interests": (st.session_state.get("search") or {}).get("interests")},
            results={"professors": [p["name"] for p in done.get("professors") or []],
                     "facultyPages": done.get("facultyPages") or [], "blockedPages": done.get("blockedPages") or [],
                     "tried": [a.get("result") for a in done.get("tried") or []]},
            outcome="error" if done.get("error") else ("found" if done.get("found") else "not_found"),
            error=done.get("errorType"), prompt_version=FACULTY_PROMPT_VERSION)

    result = st.session_state.get(state_key)
    if not result:
        return
    show_request_id(result.get("requestId"))
    if result.get("error"):
        st.error(result["error"])
        return
    st.markdown("### " + t("Professors in this programme's department"))
    if not result.get("found"):
        # Every case ends with somewhere real to go: an official page that exists, or the university website.
        tried = result.get("tried") or []
        unanswered = tried and all(a["result"] == "page did not answer" for a in tried)
        if result.get("blockedPages"):
            st.info(t("This department's official faculty page does not allow automatic reading. "
                      "Please open it to see the professors."))
            for url in result["blockedPages"][:3]:
                st.markdown(f"🏛 {t('Official faculty page')}{page_link(url)}")
        elif result.get("openedPages"):
            st.info(t("Found the department's official page, but its professor list could not be read "
                      "automatically. Please open it to see the professors."))
            for url in result["openedPages"][:3]:
                st.markdown(f"🏛 {t('Official page')}{page_link(url)}")
        elif result.get("searchQuota"):
            st.warning(t("Gemini API quota exceeded. Please try again later."))
        elif result.get("searchSlow"):
            st.info(t("Web search is taking too long right now. Please try again in a moment."))
        elif unanswered:
            st.info(t("The university's website did not answer our server (some sites limit access from abroad). "
                      "Please check the university website."))
        else:
            st.info(t("Could not confirm professors on an official faculty page for this programme. "
                      "Please check the department's website."))
        if result.get("departmentPage"):
            st.markdown(f"🏛 {t('Official department page')}{page_link(result['departmentPage'])}")
        elif not (result.get("blockedPages") or result.get("openedPages")) and result.get("homePage"):
            st.markdown(f"🏛 {t('University website')}{page_link(result['homePage'])}")
        if result.get("tried"):
            with st.expander(t("Pages checked")):
                for attempt in result["tried"]:
                    st.caption(f"{safe(attempt['url'])} — {safe(attempt['result'])}")
        return
    st.caption(t("Names come from the department's official faculty page. Research topics and papers are "
                 "from OpenAlex and may be incomplete. Check each professor's own page before contacting them."))
    for professor in result["professors"]:
        st.markdown(f"**{safe(professor['name'])}** · {safe(professor.get('title') or '')}")
        if professor.get("field"):
            st.caption(t("Field (official page)") + ": " + safe(professor["field"]))
        if professor.get("researchTopics"):
            st.caption(t("Research topics") + ": " + ", ".join(safe(x) for x in professor["researchTopics"]))
        for work in professor.get("recentWorks") or []:
            year = f" ({work['year']})" if work.get("year") else ""
            title = safe(work.get("title") or "")
            st.markdown(f"- [{title}]({work['url']}){year}" if work.get("url") else f"- {title}{year}")
        st.markdown(f"🏛 {t('Listed on the official faculty page')}{page_link(professor['programRelationSource'])}")


@st.cache_data(show_spinner=False)
def gemini_fill(context_json: str, exclude: tuple) -> list[dict]:
    """Ask Gemini for more programmes, then keep only links that open on the university's domain."""
    context = json.loads(context_json)
    raw = explore_programmes(context, set(exclude))
    return web_results_from_gemini(raw, context)


def show_scholarships(context: dict, results: list[dict]) -> None:
    """Government scholarships for the chosen countries; university scholarships link out (F09, AC26)."""
    info = scholarships_for(context)
    st.subheader(t("International scholarships"))
    st.caption(t("Shown with their conditions. Being listed here does not mean you are eligible."))

    if not info["national"]:
        st.info(t("No government scholarship in our data for this country and degree."))
    for item in info["national"]:
        with st.container(border=True, key=card_key("sch", item.get("scholarshipId"))):
            st.markdown(f"**{safe(item['name'])}** · {t(COUNTRIES.get(item['country'], item['country']))}")
            if item.get("provider"):
                st.caption(item["provider"])
            for line in item["conditions"][:4]:
                st.write("• " + line)
            if item["benefits"]:
                st.write(t("Benefits") + ": " + "; ".join(item["benefits"][:3]))
            note = item.get("nationalityNote")
            if note == "listed_for_myanmar":
                st.success(t("Myanmar is listed for this scholarship. Check the current call before applying."))
            elif note == "check_country_list":
                st.warning(t("Check whether your country is on this scholarship's country list."))
            if item.get("sourceUrl"):
                st.markdown(f"[📄 {t('Official scholarship page')}]({item['sourceUrl']})")
            if item.get("verificationStatus") != "verified":
                st.caption(t("Collected from the official page; team review pending."))

    st.markdown("**" + t("University scholarships") + "**")
    st.caption(t("University scholarships depend on your grades and change every intake. Press 'Search official admission requirements' on a card to see that university's scholarships with official links."))
    seen = set()
    for program in results:
        name = program.get("universityNameEnglish") or program.get("universityName")
        if name in seen:
            continue
        seen.add(name)
        url = program.get("scholarshipPageUrl")
        if url:
            st.markdown(f"🏅 **{safe(name)}**{page_link(url)}")


def compute_recommendations(context: dict) -> tuple[dict, str | None]:
    """recommend_v2 on the unified catalogue, topped up by web search when fewer than five match.

    Used by both the Results tab and the chat summary. Returns (outcome, notice); notice is a
    user-facing sentence when web search failed, otherwise None.
    """
    ctx = v2_context(context)
    catalogue = load_unified_catalogue()
    outcome = recommend_v2(ctx, catalogue)
    notice = None

    if outcome["shortfallReason"]:
        exclude = tuple(sorted(str(p.get("universityName", "")).lower() for p in outcome["results"]))
        try:
            web = gemini_fill(json.dumps(context, sort_keys=True, default=str), exclude)
            outcome = recommend_v2(ctx, catalogue, web_results=web)
        except Exception as error:  # web search is optional; dataset results still stand
            message = str(error)
            if "429" in message or "402" in message or "RESOURCE_EXHAUSTED" in message:
                notice = t("Gemini API quota exceeded. Please try again later.")
            elif isinstance(error, ExplorationTimeout) or "504" in message or "DEADLINE_EXCEEDED" in message:
                notice = t("Web search is taking too long right now. Please try again in a moment.")
            else:
                notice = t("Web search is not available right now. Please try again later.")
            print(f"[web search] {type(error).__name__}: {message}", flush=True)  # details stay in the server log
    return outcome, notice


def show_results(programs: list[dict] | None = None) -> None:
    """Five distinct universities ranked by grade tier and budget (SPEC F06, F08)."""
    context = st.session_state.get("search")
    if not context:
        st.info(t("Enter your conditions and search first."))
        return

    import hashlib
    import time as _time

    started = _time.perf_counter()
    with st.spinner(t("Searching official university websites for more programmes...")):
        outcome, notice = compute_recommendations(context)
    # one trace record per submitted search (Streamlit reruns this function on every click)
    search_key = hashlib.sha256(json.dumps(context, sort_keys=True, default=str).encode()).hexdigest()[:16]
    if st.session_state.get("traced_search", {}).get("key") != search_key:
        from admission.ai_exploration import PROMPT_VERSION as EXPLORE_PROMPT_VERSION
        request_id = trace.log_request(
            "recommend", started=started, user=trace_user(), input=context,
            parsed=v2_context(context),
            results=[{"programId": p.get("programId"), "university": p.get("universityName"),
                      "tier": p.get("admissionTier"), "source": p.get("source")} for p in outcome["results"]],
            outcome=("shortfall" if outcome["shortfallReason"] else "recommended") if outcome["results"] else "no_result",
            error="web_search_unavailable" if notice else None,
            prompt_version=EXPLORE_PROMPT_VERSION if outcome["shortfallReason"] else None)
        st.session_state["traced_search"] = {"key": search_key, "id": request_id}
    if notice:
        st.caption(f"{t('Web search unavailable')}: {notice}")

    # Requirements are researched only when the user presses the button on a card
    # (show_official_search); looking them up for all five cards up front took ~2 minutes.
    results = outcome["results"]
    st.subheader(f"{t('Recommended universities')} · {len(results)}")
    st.caption(
        t("Ranked by your grade and budget using public indicators. "
          "Tiers are estimates, not admission predictions. Check requirements on each official source.")
    )
    if outcome["shortfallReason"]:
        st.info(t("Fewer than five universities meet every condition. Conditions were not relaxed."))

    for program in results:
        show_recommendation_card(program)

    show_scholarships(context, results)
    show_request_id(st.session_state.get("traced_search", {}).get("id"))



def enter_guest_mode() -> None:
    """Open the sample app without authenticating an account."""
    st.session_state["guest_access"] = True


def return_to_login():
    language = st.session_state.get("ui_language", "en")
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.session_state["ui_language"] = language




def login_user(email, password):
    import requests

    try:
        response = requests.post(
            f"{API_BASE_URL}/auth/login",
            json={
                "email": email.strip(),
                "password": password,
            },
            timeout=60,
        )

        if response.status_code != 200:
            message = t(account_error(response.status_code, action="sign-in"))
            if message in (t("Sign-in failed"),):
                message += f": HTTP {response.status_code}"
            return {"error": message}

        data = response.json()

        if not data.get("access_token"):
            return {
                "error": t("The server did not return a sign-in token.")
            }

        return data

    except requests.RequestException as error:
        return {"error": t(account_error(error=error, action="sign-in"))}




def show_login():
    left, right = st.columns([1.2, 1], gap="large")

    with left:
        features = [
            ("Compare programmes", "Engineering programmes across Korea, the US, the UK, the Netherlands and Ireland."),
            ("Check official sources", "Requirements, tuition and scholarships with links to the university's own pages."),
            ("Know what to prepare", "Five universities matched to your grades and budget."),
        ]
        st.markdown(
            '<div class="hero"><div class="eyebrow">' + safe(t("Global Admission AI")) + '</div>'
            "<h1>" + safe(t("Find your next engineering programme.")) + "</h1>"
            "<p>" + safe(t("Official data and official university pages, in one place.")) + "</p></div>"
            + "".join(
                f'<div class="feature"><div class="num">0{i}</div><div><div class="title">{safe(t(title))}</div>'
                f'<div class="text">{safe(t(text))}</div></div></div>'
                for i, (title, text) in enumerate(features, 1)
            ),
            unsafe_allow_html=True,
        )

    with right:
        with st.container(border=True, key="card-login"):
            st.markdown("### " + t("Welcome"))
            mode = st.radio(
                t("Account"),
                ["Sign in", "Create account"],
                format_func=t,
                horizontal=True,
                label_visibility="collapsed",
            )

            with st.form("authentication_form"):
                email = st.text_input(t("Email address"))
                password = st.text_input(t("Password"), type="password")
                submitted = st.form_submit_button(
                    t("Sign in") if mode == "Sign in" else t("Create account"),
                    type="primary",
                    use_container_width=True,
                )

            if submitted:
                if not email.strip() or not password:
                    st.error(t("Please enter your email and password."))
                elif mode == "Create account":
                    with st.spinner(t("Creating your account... The first request can take up to a minute.")):
                        result = register_user(email, password)
                    if result.get("error"):
                        st.error(result["error"])
                    else:
                        st.success(t("Account created. Choose Sign in to log in."))
                else:
                    with st.spinner(t("Signing in... The first request can take up to a minute.")):
                        result = login_user(email, password)
                    if result.get("error"):
                        st.error(result["error"])
                    else:
                        token = result["access_token"]
                        user = get_current_user(token)
                        if user.get("error"):
                            st.error(user["error"])
                        else:
                            st.session_state["auth_token"] = token
                            st.session_state["auth_user"] = user
                            st.session_state["guest_access"] = False
                            st.rerun()




def main() -> None:
    """Render the bilingual application."""
    st.set_page_config(
        page_title="Global Admission AI",
        page_icon="🎓",
        layout="wide",
    )

    st.markdown(CSS, unsafe_allow_html=True)
    _CARD_KEYS.clear()

    brand, language = st.columns([4, 1])

    with brand:
        st.markdown(
            '<div class="topbar"><div class="mark">G</div>'
            '<div class="name">Global Admission AI</div>'
            '<div class="tag">Engineering · 2027</div></div>',
            unsafe_allow_html=True,
        )

    with language:
        st.selectbox(
            "Language / 언어",
            ["en", "ko"],
            format_func=lambda value: {
                "en": "English",
                "ko": "한국어",
            }[value],
            key="ui_language",
        )


    is_guest = False
    is_logged_in = bool(st.session_state.get("auth_token"))

    if not is_guest and not is_logged_in:
        show_login()
        return

    st.button(
        t("Log out"),
        on_click=return_to_login,
        key="back_to_login",
    )

    try:
        programs = load_programs()

    except (FileNotFoundError, sqlite3.Error, ValueError) as error:
        st.error(
            t("Unable to load the sample database.")
        )
        st.code(str(error))
        st.stop()

    st.caption(
        "2027 모집 여부와 상세 요건이 아직 확인되지 않은 "
        "과정도 포함됩니다. 각 과정의 출처와 확인 필요 항목을 확인하세요."
        if st.session_state.get("ui_language") == "ko"
        else (
            "Some catalogue entries do not yet have confirmed "
            "2027 intake requirements. Check each programme's "
            "sources and unresolved items."
        )
    )

    with st.expander(t("Catalogue coverage")):
        st.write(
            f'{len({p["universityName"] for p in programs})} '
            + t("universities")
            + f' · {len(programs)} '
            + t("programmes")
        )

        st.caption(
            t(
                "Every listed university has undergraduate, "
                "master and doctoral entries. "
                "Detailed admissions remain subject to checking."
            )
        )

        for code, country in COUNTRIES.items():
            schools = sorted({
                p["universityName"]
                for p in programs
                if p["country"] == code
            })

            st.write(
                "**"
                + t(country)
                + "** · "
                + " / ".join(schools)
            )

    input_tab, results_tab = st.tabs(
        [
            "① " + t("Enter conditions"),
            "② " + t("Results"),
        ]
    )

    with input_tab:
        show_input(programs)

    with results_tab:
        show_results(programs)




def register_user(email, password):
    import requests

    try:
        response = requests.post(
            f"{API_BASE_URL}/auth/register",
            json={
                "email": email.strip(),
                "password": password,
            },
            timeout=60,  # the API server can take close to a minute to wake up after a quiet period
        )

        if response.status_code == 201:
            return response.json()

        message = t(account_error(response.status_code))
        if message == t("Sign-up failed"):
            message += ": HTTP " + str(response.status_code)
        return {"error": message}

    except requests.RequestException as error:
        return {"error": t(account_error(error=error))}


def get_current_user(token):
    import requests

    try:
        response = requests.get(
            f"{API_BASE_URL}/auth/me",
            headers={
                "Authorization": "Bearer " + token
            },
            timeout=15,
        )

        if response.status_code == 200:
            return response.json()

        return {
            "error": t("Your session has expired. Please sign in again.")
        }

    except requests.RequestException as error:
        return {
            "error": t(account_error(error=error, action="sign-in"))
        }


if __name__ == "__main__":
    main()
