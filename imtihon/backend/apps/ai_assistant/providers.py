"""Provider-independent AI layer.

``get_provider()`` returns an object implementing ``AIProvider``:

* ``AnthropicProvider`` - Claude via the official ``anthropic`` SDK (AI_PROVIDER=anthropic)
* ``OpenAICompatibleProvider`` - any OpenAI-compatible /chat/completions endpoint (AI_PROVIDER=openai)
* ``HeuristicProvider`` - offline, rule-based fallback used when nothing is configured

API keys are read from the environment only and never sent to the frontend.
"""
import json
import logging
import re

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)

QUESTION_SCHEMA = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "question_type": {"type": "string", "enum": ["single", "multiple", "true_false"]},
                    "options": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"text": {"type": "string"}, "is_correct": {"type": "boolean"}},
                            "required": ["text", "is_correct"],
                            "additionalProperties": False,
                        },
                    },
                    "explanation": {"type": "string"},
                    "difficulty": {"type": "string", "enum": ["easy", "medium", "hard"]},
                    "time_limit": {"type": "integer"},
                    "topic": {"type": "string"},
                    "review_notes": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["text", "question_type", "options", "explanation", "difficulty", "time_limit", "topic",
                             "review_notes"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["questions"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "You are an assessment designer for the IMTIHON quiz platform. You write clear, unambiguous multiple-choice "
    "questions with exactly the requested structure. Each question must have one defensible correct answer "
    "(or, for 'multiple', a clearly correct set), plausible distractors, a short explanation of why the answer "
    "is correct, a difficulty (easy/medium/hard) and a realistic time limit in seconds (10-120) based on reading "
    "and thinking time. Use 'review_notes' to list any ambiguity, factual uncertainty or wording problems; leave it "
    "empty when there are none. Write in the language requested. Return only data matching the JSON schema."
)


class AIProviderError(Exception):
    pass


class AIProvider:
    name = "base"
    is_fallback = False

    def complete_questions(self, instruction: str) -> list[dict]:
        raise NotImplementedError


class AnthropicProvider(AIProvider):
    name = "anthropic"

    def __init__(self):
        self.model = settings.AI_MODEL or "claude-opus-5-5"

    def complete_questions(self, instruction):
        try:
            import anthropic  # imported lazily: optional dependency
        except Exception as exc:  # ImportError, or a blocked native module
            raise AIProviderError(f"The 'anthropic' package could not be loaded: {exc}")
        client = anthropic.Anthropic(api_key=settings.AI_API_KEY, timeout=settings.AI_TIMEOUT_SECONDS,
                                     **({"base_url": settings.AI_BASE_URL} if settings.AI_BASE_URL else {}))
        try:
            response = client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": instruction}],
                output_config={"effort": "medium", "format": {"type": "json_schema", "schema": QUESTION_SCHEMA}},
                # Server-side refusal fallback: if the model declines, the API retries on a fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.AuthenticationError:
            raise AIProviderError("AI provider rejected the API key (check AI_API_KEY).")
        except anthropic.RateLimitError:
            raise AIProviderError("AI provider rate limit reached, try again shortly.")
        except anthropic.APIStatusError as exc:
            raise AIProviderError(f"AI provider error ({exc.status_code}).")
        except anthropic.APIConnectionError:
            raise AIProviderError("Could not reach the AI provider.")
        if response.stop_reason == "refusal":
            raise AIProviderError("The AI model declined this request. Try rephrasing the topic or text.")
        text = "".join(b.text for b in response.content if b.type == "text")
        return _parse_questions(text)


class OpenAICompatibleProvider(AIProvider):
    name = "openai"

    def __init__(self):
        self.model = settings.AI_MODEL
        self.base_url = (settings.AI_BASE_URL or "https://api.openai.com/v1").rstrip("/")
        if not self.model:
            raise AIProviderError("AI_MODEL must be set for the OpenAI-compatible provider.")

    def complete_questions(self, instruction):
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT + "\nJSON schema:\n" + json.dumps(QUESTION_SCHEMA)},
                {"role": "user", "content": instruction},
            ],
            "response_format": {"type": "json_object"},
        }
        try:
            resp = httpx.post(
                f"{self.base_url}/chat/completions", json=body, timeout=settings.AI_TIMEOUT_SECONDS,
                headers={"Authorization": f"Bearer {settings.AI_API_KEY}"},
            )
        except httpx.HTTPError:
            raise AIProviderError("Could not reach the AI provider.")
        if resp.status_code >= 400:
            raise AIProviderError(f"AI provider error ({resp.status_code}).")
        try:
            text = resp.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, ValueError):
            raise AIProviderError("Unexpected AI provider response.")
        return _parse_questions(text)


def _parse_questions(text):
    text = (text or "").strip()
    match = re.search(r"\{.*\}", text, re.S)
    try:
        data = json.loads(match.group(0) if match else text)
    except (json.JSONDecodeError, AttributeError):
        raise AIProviderError("The AI response was not valid JSON.")
    questions = data.get("questions") if isinstance(data, dict) else data
    if not isinstance(questions, list):
        raise AIProviderError("The AI response did not contain a question list.")
    return questions


class HeuristicProvider(AIProvider):
    """Offline fallback. Builds cloze (fill-in-the-blank) and true/false
    questions from supplied text; never invents facts about a bare topic."""

    name = "heuristic"
    is_fallback = True


def configuration_status():
    provider = (settings.AI_PROVIDER or "").lower()
    if not provider:
        return {"configured": False, "provider": None,
                "message": "No AI provider configured. Set AI_PROVIDER (anthropic or openai) and AI_API_KEY in "
                           "backend/.env. The offline fallback generator is being used."}
    if not settings.AI_API_KEY:
        return {"configured": False, "provider": provider,
                "message": "AI_PROVIDER is set but AI_API_KEY is empty. The offline fallback generator is being used."}
    if provider not in ("anthropic", "openai"):
        return {"configured": False, "provider": provider, "message": f"Unknown AI_PROVIDER '{provider}'."}
    model = settings.AI_MODEL or ("claude-opus-5-5" if provider == "anthropic" else "")
    return {"configured": True, "provider": provider, "model": model, "message": "AI provider configured."}


def get_provider():
    status = configuration_status()
    if not status["configured"]:
        return HeuristicProvider()
    if status["provider"] == "anthropic":
        return AnthropicProvider()
    return OpenAICompatibleProvider()
