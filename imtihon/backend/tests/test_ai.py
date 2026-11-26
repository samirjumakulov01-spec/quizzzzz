import pytest

from apps.ai_assistant import providers

pytestmark = pytest.mark.django_db

TEXT = (
    "Photosynthesis converts sunlight into chemical energy inside chloroplasts. "
    "Mitochondria release energy through cellular respiration in animal cells. "
    "Chlorophyll absorbs mostly blue and red wavelengths of visible light. "
    "Glucose molecules store energy produced during photosynthesis reactions. "
    "Stomata regulate carbon dioxide exchange between leaves and atmosphere. "
    "Ribosomes assemble proteins according to instructions carried by messenger RNA."
)


def test_status_reports_missing_configuration(api, creator, settings):
    settings.AI_PROVIDER, settings.AI_API_KEY = "", ""
    data = api(creator).get("/api/ai/status/").data
    assert data["configured"] is False and "AI_PROVIDER" in data["message"]
    settings.AI_PROVIDER = "anthropic"
    assert "AI_API_KEY" in api(creator).get("/api/ai/status/").data["message"]


def test_fallback_generates_from_text(api, creator, settings):
    settings.AI_PROVIDER = ""
    resp = api(creator).post("/api/ai/generate/", {"text": TEXT, "count": 4}, format="json")
    assert resp.status_code == 200
    assert resp.data["provider"] == "heuristic" and resp.data["configured"] is False
    assert 1 <= len(resp.data["items"]) <= 4
    for item in resp.data["items"]:
        assert not item["errors"], item
        assert item["question"]["time_limit"] >= 10


def test_fallback_topic_only_returns_templates(api, creator, settings):
    settings.AI_PROVIDER = ""
    resp = api(creator).post("/api/ai/generate/", {"topic": "Algebra", "count": 2}, format="json")
    assert len(resp.data["items"]) == 2 and resp.data["notice"]


def test_count_limit_and_permissions(api, creator, student, settings):
    settings.AI_PROVIDER = ""
    assert api(creator).post("/api/ai/generate/", {"topic": "x", "count": 21}, format="json").status_code == 400
    assert api(student).post("/api/ai/generate/", {"topic": "x"}, format="json").status_code == 403


def test_suggest_and_review_fallback(api, creator, settings):
    settings.AI_PROVIDER = ""
    s = api(creator).post("/api/ai/suggest/", {"question": {
        "text": "Why do leaves look green under normal daylight conditions?",
        "options": [{"text": "Chlorophyll", "is_correct": True}, {"text": "Water", "is_correct": False}]}},
        format="json")
    assert s.status_code == 200 and s.data["question"]["difficulty"] in ("easy", "medium", "hard")
    r = api(creator).post("/api/ai/review/", {"questions": [{
        "text": "Which is not never wrong?", "question_type": "single",
        "options": [{"text": "All of the above", "is_correct": True}, {"text": "all of the above", "is_correct": True}]}]},
        format="json")
    notes = r.data["items"][0]["review_notes"]
    assert len(notes) >= 3


def test_provider_selection(settings):
    settings.AI_PROVIDER, settings.AI_API_KEY, settings.AI_MODEL = "anthropic", "test-key", ""
    p = providers.get_provider()
    assert isinstance(p, providers.AnthropicProvider) and p.model == "claude-opus-5-5"
    settings.AI_PROVIDER, settings.AI_MODEL = "openai", "some-model"
    assert isinstance(providers.get_provider(), providers.OpenAICompatibleProvider)


def test_openai_compatible_provider_parses_response(settings, monkeypatch):
    settings.AI_PROVIDER, settings.AI_API_KEY, settings.AI_MODEL = "openai", "k", "m"
    import httpx

    payload = '{"questions":[{"text":"Q?","question_type":"single","options":[{"text":"a","is_correct":true},' \
              '{"text":"b","is_correct":false}],"explanation":"e","difficulty":"easy","time_limit":20,"topic":"t","review_notes":[]}]}'

    def fake_post(url, json=None, timeout=None, headers=None):
        assert headers["Authorization"] == "Bearer k" and url.endswith("/chat/completions")
        return httpx.Response(200, json={"choices": [{"message": {"content": payload}}]})

    monkeypatch.setattr(httpx, "post", fake_post)
    from apps.ai_assistant import services

    out = services.generate(topic="t", count=1)
    assert out["provider"] == "openai" and out["items"][0]["question"]["text"] == "Q?"
