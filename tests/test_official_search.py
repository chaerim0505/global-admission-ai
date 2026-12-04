"""Official requirement search (card 🔎): links checked in parallel, step timings recorded (feedback 1-3).

The model and the web are replaced by fakes; the university and pages are examples, not real data.
"""

import sys
import time
from types import ModuleType, SimpleNamespace

from admission import official_search as osr

PAGES = {
    "https://grad.example.edu/english": (200, "ielts 6.5 overall is required for international applicants."),
    "https://grad.example.edu/fees": (403, ""),
    "https://grad.example.edu/slow": (200, "a slow page"),
}
REPORT = ("## English / language requirements\n"
          "- IELTS 6.5 overall (https://grad.example.edu/english)\n"
          "- IELTS 5.0 overall (https://agent.example.com/ielts)\n")


class FakeModels:
    def generate_content(self, model, contents, config):
        chunks = [SimpleNamespace(web=SimpleNamespace(uri=u)) for u in
                  ["https://redirect.example/1", "https://redirect.example/2", "https://redirect.example/3"]]
        return SimpleNamespace(text=REPORT, candidates=[SimpleNamespace(
            grounding_metadata=SimpleNamespace(grounding_chunks=chunks))])


def test_research_checks_links_in_parallel_and_records_timings(monkeypatch):
    targets = {"https://redirect.example/1": "https://grad.example.edu/english",
               "https://redirect.example/2": "https://grad.example.edu/fees",
               "https://redirect.example/3": "https://grad.example.edu/slow"}

    def resolve(url):
        time.sleep(0.3)  # each redirect takes time; one by one this would be 0.9 s
        return targets.get(url, url)

    # stand-in for google.genai so the test needs no API key or SDK version
    kwargs = lambda **k: SimpleNamespace(**k)  # noqa: E731
    genai = ModuleType("google.genai")
    genai.types = SimpleNamespace(Tool=kwargs, GoogleSearch=kwargs, GenerateContentConfig=kwargs,
                                  ThinkingConfig=kwargs, HttpOptions=kwargs)
    google = ModuleType("google")
    google.genai = genai
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.genai", genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", genai.types)

    monkeypatch.setattr(osr, "resolve_url", resolve)
    monkeypatch.setattr(osr, "fetch_page_text", lambda url: PAGES.get(url, (404, "")))
    monkeypatch.setattr(osr, "_on_domain", lambda url, domains, check_alias=False: "example.edu" in url)
    monkeypatch.setattr(osr, "official_domains", lambda name, country: ("example.edu",))

    started = time.perf_counter()
    out = osr.research({"universityName": "Example University", "programName": "MS Computer Science",
                        "degreeLevel": "master", "country": "US"}, english=True,
                       client=SimpleNamespace(models=FakeModels()))
    took = time.perf_counter() - started

    assert "IELTS 6.5" in out["text"] and "5.0" not in out["text"]          # off-site fact removed
    assert out["sources"] == ["https://grad.example.edu/english", "https://grad.example.edu/slow"]
    assert out["blocked"] == ["https://grad.example.edu/fees"]              # 403: offered, never used as proof
    assert set(out["timings"]) == {"total_ms", "requirements_gemini_ms", "requirements_check_ms",
                                   "costs_gemini_ms", "costs_check_ms"}
    assert took < 1.2, "citations should be resolved in parallel"


def test_a_finished_result_is_reused_and_low_thinking_is_asked_for(monkeypatch):
    calls = []

    class CountingModels(FakeModels):
        def generate_content(self, model, contents, config):
            calls.append(config)
            return super().generate_content(model, contents, config)

    kwargs = lambda **k: SimpleNamespace(**k)  # noqa: E731
    genai = ModuleType("google.genai")
    genai.types = SimpleNamespace(Tool=kwargs, GoogleSearch=kwargs, GenerateContentConfig=kwargs,
                                  ThinkingConfig=kwargs, HttpOptions=kwargs)
    google = ModuleType("google")
    google.genai = genai
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.genai", genai)
    monkeypatch.setattr(osr, "_cache", {})
    monkeypatch.setattr(osr, "resolve_url", lambda u: "https://grad.example.edu/english")
    monkeypatch.setattr(osr, "fetch_page_text", lambda url: PAGES.get(url, (404, "")))
    monkeypatch.setattr(osr, "_on_domain", lambda url, domains, check_alias=False: "example.edu" in url)
    monkeypatch.setattr(osr, "official_domains", lambda name, country: ("example.edu",))
    program = {"programId": "p-cache", "universityName": "Example University", "programName": "MS CS",
               "degreeLevel": "master", "country": "US"}
    client = SimpleNamespace(models=CountingModels())

    first = osr.research(program, english=True, client=client)
    second = osr.research(program, english=True, client=client)

    assert len(calls) == 2                                   # two parts once; the second user gets it without a call
    assert calls[0].thinking_config.thinking_level == "low"
    assert second["text"] == first["text"] and second["timings"] == {"cache_hit": 1}


def test_both_parts_are_asked_at_once_and_a_slow_part_does_not_hide_the_other(monkeypatch):
    prompts = []

    class CostsTimeOut(FakeModels):
        def generate_content(self, model, contents, config):
            prompts.append(contents)
            if "## Tuition fees" in contents:
                raise TimeoutError("The read operation timed out")
            return super().generate_content(model, contents, config)

    kwargs = lambda **k: SimpleNamespace(**k)  # noqa: E731
    genai = ModuleType("google.genai")
    genai.types = SimpleNamespace(Tool=kwargs, GoogleSearch=kwargs, GenerateContentConfig=kwargs,
                                  ThinkingConfig=kwargs, HttpOptions=kwargs)
    google = ModuleType("google")
    google.genai = genai
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.genai", genai)
    monkeypatch.setattr(osr, "_cache", {})
    monkeypatch.setattr(osr, "resolve_url", lambda u: "https://grad.example.edu/english")
    monkeypatch.setattr(osr, "fetch_page_text", lambda url: PAGES.get(url, (404, "")))
    monkeypatch.setattr(osr, "_on_domain", lambda url, domains, check_alias=False: "example.edu" in url)
    monkeypatch.setattr(osr, "official_domains", lambda name, country: ("example.edu",))
    program = {"programId": "p-slow", "universityName": "Example University", "programName": "MS CS",
               "degreeLevel": "master", "country": "US"}

    out = osr.research(program, english=True, client=SimpleNamespace(models=CostsTimeOut()))

    assert len(prompts) == 2                                     # all five sections are asked, in two parts
    assert any("## Academic requirements" in p and "## Tuition fees" not in p for p in prompts)
    assert "IELTS 6.5" in out["text"] and out["missing"] == ["costs"]
    assert osr._cache == {}                                      # an incomplete result is asked again next time


def test_the_sdk_client_stays_open_during_the_calls(monkeypatch):
    """Regression for q-bc85de79: 'Cannot send a request, as the client has been closed'."""
    import weakref

    class Models(FakeModels):
        def __init__(self, owner):
            self.owner = weakref.ref(owner)

        def generate_content(self, model, contents, config):
            if self.owner() is None:   # the SDK closes a client once nothing refers to it
                raise RuntimeError("Cannot send a request, as the client has been closed.")
            return super().generate_content(model, contents, config)

    class Client:
        def __init__(self, **kwargs):
            self.models = Models(self)

    kwargs = lambda **k: SimpleNamespace(**k)  # noqa: E731
    genai = ModuleType("google.genai")
    genai.Client = Client
    genai.types = SimpleNamespace(Tool=kwargs, GoogleSearch=kwargs, GenerateContentConfig=kwargs,
                                  ThinkingConfig=kwargs, HttpOptions=kwargs)
    google = ModuleType("google")
    google.genai = genai
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.genai", genai)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(osr, "_cache", {})
    monkeypatch.setattr(osr, "resolve_url", lambda u: "https://grad.example.edu/english")
    monkeypatch.setattr(osr, "fetch_page_text", lambda url: PAGES.get(url, (404, "")))
    monkeypatch.setattr(osr, "_on_domain", lambda url, domains, check_alias=False: "example.edu" in url)
    monkeypatch.setattr(osr, "official_domains", lambda name, country: ("example.edu",))

    out = osr.research({"programId": "p-open", "universityName": "Example University", "programName": "MS CS",
                        "degreeLevel": "master", "country": "US"}, english=True)
    assert "IELTS 6.5" in out["text"] and out["missing"] == []
