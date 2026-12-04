"""Official requirement search for one programme card (F02, AC28): Gemini + Google Search writes a report,
then every link and every fact is checked against the university's official pages before it is shown.

Kept outside frontend/app.py so it runs in a background thread (no Streamlit calls here). Each result
carries step timings so a slow search can be traced to the model call or to the link checks (trace kind
"requirements").

Speed (2026-12-02/04, traces q-8eba21d9, q-02a1c454, q-94cb9770, q-e488109a: the single model call writing
all five sections stopped at its 90-second limit every time; successful searches had taken 102-170 s):
- the same five sections are asked in two smaller calls that run at the same time (admission requirements;
  tuition and scholarships), so the wait is the slower of two short calls, not one long one;
- low thinking for the model calls (as in AI exploration, where it cut 34-89 s to 7-19 s);
- citations checked in parallel instead of one by one;
- a complete result is kept for a day, so the same programme opens at once for the next user.
If one call does not finish in time, the other's sections are still shown and the card says which part is
missing (it is not cached, so pressing the button again asks again).
"""

from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from pathlib import Path
from urllib.parse import urlparse

from admission.recommend_v2 import official_domains
from admission.requirement_finder import (
    _on_domain,
    fetch_page_text,
    grounding_chunk_urls,
    keep_supported_facts,
    resolve_url,
)

ROOT = Path(__file__).resolve().parents[2]
PROMPT_VERSION = "official_search v4"  # v4: URL on the same line as its fact; v3: two parallel calls, low thinking
TIMEOUT_MS = 150_000       # the card gives up after this (feedback 1-3)
GEMINI_MS = 110_000        # each of the two calls; the rest is for checking the links (8 at a time, 6 s a page)
CACHE_SECONDS = 24 * 3600  # official pages change rarely; a day-old result is still checked content
CHECK_WORKERS = 8
_cache: dict[tuple, tuple[float, dict]] = {}
_cache_lock = Lock()


def page_link(url: str | None) -> str:
    """The page address itself as a clickable link, e.g. grad.uw.edu/admission/apply."""
    if not url:
        return ""
    parts = urlparse(url)
    text = (parts.hostname or "").removeprefix("www.") + parts.path.rstrip("/")
    if len(text) > 60:
        text = text[:57] + "..."
    return f" · 🔗 [{text}]({url})"


def program_domains(program: dict) -> tuple[str, ...]:
    found = official_domains(program.get("universityNameEnglish") or program["universityName"], program.get("country"))
    domains = [d for d in [program.get("officialDomain"), *found] if d]
    return tuple(dict.fromkeys(d.lower().removeprefix("www.") for d in domains))


def official_link_noting_blocked(url: str, domains: tuple[str, ...], blocked: list[str],
                                 unanswered: set | None = None) -> str | None:
    """The real official page for this link (redirects followed), or None if it is off-site or does not open.

    An official page that refuses automatic reading (403) is noted in `blocked`: it is never used to
    confirm a fact, only offered as a link for the user to open.
    """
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
    blocked = [] if blocked is None else blocked
    return keep_supported_facts(text, lambda u: official_link_noting_blocked(u, domains, blocked, unanswered),
                                lambda url: fetch_page_text(url)[1],
                                lambda url: page_link(url).removeprefix(" · "))


# The five sections of the report, asked in two calls at the same time. Order = order on the card.
GROUPS = {
    "requirements": """
## Academic requirements
Required qualification, minimum GPA if published, country-specific rules for international applicants.

## English / language requirements
IELTS, TOEFL iBT, TOPIK, Duolingo or other tests with minimum scores, and which admission year it applies to.

## Application deadlines
Intake and exact dates if published.
""",
    "costs": """
## Tuition fees
Amount, currency, per year or semester, international student tuition.

## Scholarships
Each scholarship for international students: name, what it gives, conditions.
""",
}


def build_prompt(program: dict, domains: tuple[str, ...], english: bool, group: str = "requirements") -> str:
    university = program.get("universityNameEnglish") or program.get("universityName", "")
    degree = {"undergraduate": "undergraduate (bachelor's)", "master": "master's", "phd": "PhD"}.get(
        program.get("degreeLevel"), program.get("degreeLevel", ""))
    start = program.get("programPageUrl") or f"https://{domains[0]}"
    language = "English" if english else "Korean"
    sections = GROUPS[group]
    return f"""You are an international university admissions research assistant.
Research this programme for an INTERNATIONAL applicant, using ONLY the university's official website
({", ".join(domains)} and their subdomains), including its admission guide (prospectus / 모집요강) PDFs.

University: {university}
Programme: {program.get("programName")}
Degree: {degree}
Start from: {start}

Write these sections:
{sections}
Rules:
- After each fact, ON THE SAME LINE, put the URL of the official page where that exact fact is written,
  in full (https://...). Never put a URL on a line of its own. For a scholarship, use the page of that scholarship; for tuition, the fees page.
  A fact without such a link will be removed.
- Only official university pages. No blogs, agents, rankings or document-sharing sites.
- Do not invent anything. If a section is not on the official site, leave that section out.
  Do not write "NOT VERIFIED" or "not found".
- Do not convert grades or predict admission.
- Write a minimum GPA as minimum/scale exactly as the page gives it (e.g. 3.0/4.0), and each test with its
  overall minimum score (e.g. IELTS 6.5, TOEFL iBT 90), one fact per line.
- Write in {language}."""


def research(program: dict, english: bool, unknown_site: str = "Official university website is not known.",
             client=None, low_thinking: bool = True) -> dict:
    """Run the search for one programme. Returns the card result with step timings in ms.

    A result with facts or sources is kept for CACHE_SECONDS per programme and language.
    """
    key = (program.get("programId") or program.get("programName"), english)
    with _cache_lock:
        hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return {**hit[1], "timings": {"cache_hit": 1}}
    result = _research(program, english, unknown_site, client, low_thinking)
    if not result.get("missing") and ((result.get("text") or "").strip() or result.get("sources")):
        with _cache_lock:
            _cache[key] = (time.time(), result)
    return result


def _research(program: dict, english: bool, unknown_site: str, client, low_thinking: bool) -> dict:
    from google import genai
    from google.genai import types

    timings: dict[str, int] = {}
    started = time.perf_counter()

    def lap(name: str) -> None:
        nonlocal started
        now = time.perf_counter()
        timings[name] = round((now - started) * 1000)
        started = now

    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
    given = client
    api_key = None
    if given is None:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY is missing.")

    # One client for the whole search, kept in this variable until both calls end. A client made inside an
    # expression is closed by the SDK as soon as nothing refers to it, which broke the call in flight
    # ("Cannot send a request, as the client has been closed", 2026-12-04, q-bc85de79).
    client = given or genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=GEMINI_MS))

    domains = program_domains(program)
    if not domains:
        raise ValueError(unknown_site)
    base = {"tools": [types.Tool(google_search=types.GoogleSearch())], "temperature": 0}
    config = None
    if low_thinking:
        try:
            config = types.GenerateContentConfig(**base, thinking_config=types.ThinkingConfig(thinking_level="low"))
        except Exception:  # older SDK without thinking_level
            config = None

    def ask(prompt: str):
        nonlocal config
        try:
            return client.models.generate_content(
                model=model, contents=prompt, config=config or types.GenerateContentConfig(**base))
        except Exception as error:
            if config is None or not ("400" in str(error) or "INVALID_ARGUMENT" in str(error)):
                raise
            config = None  # the model does not accept thinking_level: once more with the default
            return client.models.generate_content(
                model=model, contents=prompt, config=types.GenerateContentConfig(**base))

    def run_group(group: str) -> dict:
        """One call and its link checks; a failure is returned, not raised, so the other group still shows."""
        started_group = time.perf_counter()
        try:
            response = ask(build_prompt(program, domains, english, group))
        except Exception as error:
            return {"group": group, "error": error, "gemini_ms": round((time.perf_counter() - started_group) * 1000)}
        gemini_ms = round((time.perf_counter() - started_group) * 1000)
        text = clean_report_links(response.text or "", domains, blocked, unanswered)
        with ThreadPoolExecutor(max_workers=CHECK_WORKERS) as pool:
            resolved = list(pool.map(resolve_url, grounding_chunk_urls(response)))
            checked = list(pool.map(lambda u: official_link_noting_blocked(u, domains, blocked, unanswered),
                                    dict.fromkeys(resolved)))
        return {"group": group, "text": text, "citations": [u for u in checked if u], "gemini_ms": gemini_ms,
                "check_ms": round((time.perf_counter() - started_group) * 1000) - gemini_ms}

    blocked: list[str] = []
    unanswered: set = set()
    with ThreadPoolExecutor(max_workers=len(GROUPS)) as pool:
        parts = list(pool.map(run_group, GROUPS))
    lap("total_ms")
    for part in parts:
        timings[f"{part['group']}_gemini_ms"] = part["gemini_ms"]
        if "check_ms" in part:
            timings[f"{part['group']}_check_ms"] = part["check_ms"]

    failed = [part for part in parts if "error" in part]
    if len(failed) == len(parts):
        raise failed[0]["error"]
    text = "\n\n".join(part["text"] for part in parts if (part.get("text") or "").strip())
    citations = list(dict.fromkeys(u for part in parts for u in part.get("citations", [])))
    return {"text": text, "sources": citations, "model": model, "blocked": blocked[:6],
            "unanswered": len(unanswered), "timings": timings,
            "missing": [part["group"] for part in failed]}
